from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from apps.bookings.models import Booking
from apps.common import testing
from apps.job_listings.models import JobListing
from apps.job_listings.test_marketplace import post_job
from . import threads
from .models import Conversation, Report

THREADS = "/api/v1/chat/threads/"


class ThreadTests(TestCase):
    def setUp(self):
        self.plumbing = testing.category("Plumbing")
        self.customer = testing.customer()
        self.worker = testing.worker()
        self.service = testing.offer(self.worker, self.plumbing, price=1800)
        self.job = post_job(self.customer, self.plumbing, "Fix kitchen leak", budget=3000)
        self.client = APIClient()

    def post(self, user, path, body=None):
        self.client.force_authenticate(user)
        return self.client.post(path, body or {}, format="json")

    def from_profile(self, **extra):
        body = {"worker_profile_id": self.worker.worker_profile.pk, **extra}
        return self.post(self.customer, THREADS, body)

    def from_job(self, user=None):
        return self.post(user or self.worker, THREADS, {"job_listing_id": self.job.pk})

    def inbox(self, user):
        self.client.force_authenticate(user)
        return self.client.get("/api/v1/chat/bootstrap/").json()["data"]["conversations"]

    def test_customer_starts_chat_from_worker_profile(self):
        response = self.from_profile(service_id=self.service.pk)
        self.assertEqual(response.status_code, 200, response.content)
        record = response.json()["data"]
        self.assertEqual((record["kind"], record["name"], record["canSend"]), ("direct", "Bilal Worker", True))
        self.assertEqual(record["context"]["type"], "service")
        self.assertEqual(record["path"], f"threads/{record['threadId']}")
        self.assertEqual(self.inbox(self.customer), [record])
        self.assertEqual(self.inbox(self.worker), [])

    def test_one_thread_per_pair_whichever_side_starts(self):
        first = self.from_profile().json()["data"]["threadId"]
        second = self.from_job().json()["data"]
        self.assertEqual(second["threadId"], first)
        self.assertEqual(second["context"], {"type": "job", "id": self.job.pk, "title": "Fix kitchen leak",
                                             "service": "Plumbing", "categoryId": self.plumbing.pk, "price": "3000.00"})
        self.assertEqual(self.client.get(f"{THREADS}{first}/").json()["data"], second)
        self.assertEqual(self.inbox(self.worker), [])
        self.assertEqual(Conversation.objects.count(), 1)

    def test_only_verified_workers_may_message_job_posters(self):
        newcomer = testing.worker("Newcomer", verified=False)
        self.assertEqual(self.from_job(newcomer).status_code, 403)
        JobListing.objects.filter(pk=self.job.pk).update(status="CLOSED")
        self.assertEqual(self.from_job().status_code, 404)

    def test_invalid_bodies_and_roles(self):
        self.assertEqual(self.post(self.customer, THREADS, {"job_listing_id": self.job.pk}).status_code, 400)
        self.assertEqual(self.post(self.worker, THREADS, {"worker_profile_id": 1}).status_code, 400)
        self.assertEqual(self.post(self.customer, THREADS, {"worker_profile_id": "1"}).status_code, 400)
        self.assertEqual(self.post(self.customer, THREADS, {"worker_profile_id": 999999}).status_code, 404)

    def test_daily_limit_on_new_threads(self):
        with patch.dict(threads.DAILY_NEW_THREADS, {"CUSTOMER": 1}):
            self.assertEqual(self.from_profile().status_code, 200)
            self.assertEqual(self.from_profile().status_code, 200)
            other = testing.worker("Second")
            response = self.post(self.customer, THREADS, {"worker_profile_id": other.worker_profile.pk})
            self.assertEqual(response.status_code, 429)

    def test_outsiders_cannot_use_a_thread(self):
        thread_id = self.from_profile().json()["data"]["threadId"]
        outsider = testing.customer("Outsider")
        self.assertEqual(self.post(outsider, f"{THREADS}{thread_id}/authorize/", {}).status_code, 404)
        self.assertEqual(self.post(outsider, f"{THREADS}{thread_id}/block/", {"blocked": True}).status_code, 404)
        self.assertEqual(self.client.get(f"{THREADS}{thread_id}/").status_code, 404)
        self.assertEqual(self.inbox(outsider), [])

    def test_block_stops_messages_and_only_blocker_unblocks(self):
        thread_id = self.from_profile().json()["data"]["threadId"]
        block = f"{THREADS}{thread_id}/block/"
        blocked = self.post(self.customer, block, {"blocked": True}).json()["data"]
        self.assertEqual((blocked["canSend"], blocked["blockedByMe"]), (False, True))
        self.assertEqual(self.post(self.worker, f"{THREADS}{thread_id}/authorize/", {}).status_code, 403)
        self.assertEqual(self.post(self.worker, block, {"blocked": False}).status_code, 403)
        self.assertEqual(self.from_job().status_code, 403)
        self.assertTrue(self.post(self.customer, block, {"blocked": False}).json()["data"]["canSend"])

    def test_report_blocks_and_is_stored_once(self):
        thread_id = self.from_job().json()["data"]["threadId"]
        url = f"{THREADS}{thread_id}/report/"
        self.assertEqual(self.post(self.customer, url, {"reason": "NONSENSE"}).status_code, 400)
        reported = self.post(self.customer, url, {"reason": "SPAM", "details": "Keeps sending offers"})
        self.assertFalse(reported.json()["data"]["canSend"])
        self.assertEqual(self.post(self.customer, url, {"reason": "SPAM"}).status_code, 409)
        report = Report.objects.get()
        self.assertEqual((report.reporter, report.reported), (self.customer, self.worker))


class HireTests(ThreadTests):
    def hire(self, thread_id, user=None, **body):
        return self.post(user or self.customer, f"{THREADS}{thread_id}/hire/", {"price": "2500", **body})

    def test_hire_from_job_thread_assigns_the_job(self):
        thread_id = self.from_job().json()["data"]["threadId"]
        response = self.hire(thread_id)
        self.assertEqual(response.status_code, 200, response.content)
        booking = Booking.objects.get()
        self.assertEqual((booking.job_listing, booking.status, booking.price_snapshot), (self.job, "PENDING_CONFIRMATION", 2500))
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, "ASSIGNED")
        record = self.inbox(self.worker)[0]
        self.assertEqual(record["hire"], {"id": booking.pk, "status": "PENDING_CONFIRMATION", "price": "2500.00",
                                          "title": "Fix kitchen leak", "active": True})
        self.assertEqual(record["bookingIds"], [booking.pk])
        self.assertEqual(self.inbox(self.customer), [])

    def test_hire_from_service_thread_creates_private_listing(self):
        thread_id = self.from_profile(service_id=self.service.pk).json()["data"]["threadId"]
        self.assertEqual(self.hire(thread_id).status_code, 200)
        listing = Booking.objects.get().job_listing
        self.assertTrue(listing.is_direct)
        self.assertEqual((listing.status, listing.service_category), ("ASSIGNED", self.plumbing))
        self.client.force_authenticate(self.customer)
        mine = self.client.get("/api/v1/customer/job-listings/").json()["data"]
        self.assertEqual([item["id"] for item in mine], [self.job.pk])

    def test_hire_rules(self):
        thread_id = self.from_profile().json()["data"]["threadId"]
        self.assertEqual(self.hire(thread_id).status_code, 400)
        self.assertEqual(self.hire(thread_id, user=self.worker, category=self.plumbing.pk).status_code, 403)
        for price in ("0", "-5", "abc", "10.999", None):
            self.assertEqual(self.hire(thread_id, price=price, category=self.plumbing.pk).status_code, 400, price)
        self.assertEqual(self.hire(thread_id, category=self.plumbing.pk).status_code, 200)
        self.assertEqual(self.hire(thread_id, category=self.plumbing.pk).status_code, 409)

    def test_worker_accepts_and_completes_a_chat_hire(self):
        thread_id = self.from_job().json()["data"]["threadId"]
        booking_id = self.hire(thread_id).json()["data"]["id"]
        self.assertEqual(self.post(self.worker, f"/api/v1/bookings/{booking_id}/accept/").status_code, 200)
        self.assertEqual(self.post(self.customer, f"/api/v1/bookings/{booking_id}/complete/").status_code, 200)
        self.worker.worker_profile.refresh_from_db()
        self.assertEqual(self.worker.worker_profile.jobs_completed, 1)
        self.assertFalse(self.inbox(self.worker)[0]["hire"]["active"])
        self.assertEqual(self.inbox(self.customer)[0]["bookingId"], booking_id)
