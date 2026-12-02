import base64
from datetime import timedelta
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings.models import Booking
from apps.common import testing
from apps.job_listings.models import JobAlert, JobListing, JobPushDelivery, PushDevice
from apps.job_listings.services.push import dispatch


class JobAlertTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer = testing.customer()
        self.admin = testing.User.objects.create_user(email="admin@example.invalid", role=testing.role("ADMIN"))
        self.electric = testing.category("Electrical")
        self.a, self.b = testing.worker(), testing.worker("Near", location=(31.52, 74.35))
        self.far, self.other = testing.worker("Far", location=testing.KARACHI), testing.worker("Plumber")
        for user in (self.a, self.b, self.far):
            testing.offer(user, self.electric)
        testing.offer(self.other, testing.category("Plumbing"))
        self.jobs = "/api/v1/customer/job-listings/"
        self.bell = "/api/v1/worker/job-alerts/"
        self.access = f"/api/v1/admin/users/{self.customer.pk}/job-posting/"

    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client

    def create_job(self):
        return self.as_user(self.customer).post(self.jobs, {"service_category": self.electric.pk, "title": "Repair switch"})

    def allow(self, enabled=True):
        return self.as_user(self.admin).put(self.access, {"can_post_jobs": enabled}, format="json")

    def publish(self):
        self.allow()
        job = self.create_job().data["data"]
        self.assertFalse(JobAlert.objects.exists())
        with patch("apps.job_listings.services.push.dispatch"), self.captureOnCommitCallbacks(execute=True):
            result = self.as_user(self.admin).post(f"/api/v1/admin/job-listings/{job['id']}/review/",
                                                {"decision": "APPROVE", "updated_at": job["updated_at"]})
        self.assertEqual(result.status_code, 200, result.data)
        return job["id"]

    def test_permission_remains_admin_only_and_revocation_stops_writes(self):
        self.assertEqual(self.create_job().status_code, 403)
        self.assertEqual(self.as_user(self.customer).put(self.access, {"can_post_jobs": True}, format="json").status_code, 403)
        job = self.publish()
        self.allow(False)
        self.assertEqual(self.create_job().status_code, 403)
        self.assertEqual(self.as_user(self.customer).patch(f"{self.jobs}{job}/", {"title": "change"}).status_code, 403)
        self.assertEqual(self.client.get(f"{self.jobs}{job}/").status_code, 200)

    def test_home_only_surfaces_reviewed_jobs_and_admin_awards(self):
        job = self.publish()
        self.create_job()
        award = f"/api/v1/admin/workers/{self.a.worker_profile.pk}/award/"
        self.assertEqual(self.as_user(self.a).put(award, {"awarded": True}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.admin).put(award, {"awarded": True}, format="json").status_code, 200)
        home = "/api/v1/directory/home/"
        feed = self.as_user(None).get(home).data
        self.assertEqual([item["id"] for item in feed["data"]], [job])
        self.assertFalse(feed["data"][0]["can_open"])
        self.assertNotIn("formatted_address", feed["data"][0])
        self.assertEqual(feed["best_workers"][0]["id"], self.a.worker_profile.pk)
        self.assertTrue(self.as_user(self.a).get(home).data["data"][0]["can_open"])
        self.as_user(self.admin).put(award, {"awarded": False}, format="json")
        self.assertEqual(self.as_user(None).get(home).data["best_workers"], [])

    def test_all_matching_workers_get_one_private_alert(self):
        job = self.publish()
        self.assertEqual(JobAlert.objects.count(), 2)
        for user, expected in ((self.a, 1), (self.b, 1), (self.far, 0), (self.other, 0)):
            result = self.as_user(user).get(self.bell)
            self.assertEqual(result.data["unread"], expected)
        alert = JobAlert.objects.get(worker=self.a.worker_profile)
        read_url = f"{self.bell}{alert.pk}/read/"
        self.assertEqual(self.as_user(self.b).post(read_url).status_code, 404)
        self.assertEqual(self.as_user(self.a).post(read_url).status_code, 200)
        self.assertEqual(self.client.get(self.bell).data["unread"], 0)
        JobListing.objects.filter(pk=job).update(status="ASSIGNED")
        self.assertEqual(self.as_user(self.b).get(self.bell).data["data"], [])

    def test_matching_reaches_all_workers_up_to_twenty_kilometres_in_order(self):
        workers = []
        for index, offset in enumerate((0.055, 0.105, 0.155, 0.195)):
            worker = testing.worker(f"Worker {index}", location=(testing.LAHORE[0] + offset, testing.LAHORE[1]))
            testing.offer(worker, self.electric)
            workers.append(worker.worker_profile.pk)
        job = self.publish()
        alerted = list(JobAlert.objects.filter(job_id=job).order_by("id").values_list("worker_id", flat=True))
        self.assertEqual(alerted[-3:], workers[:3])
        self.assertNotIn(workers[3], alerted)

    def test_new_service_alerts_the_worker_and_only_the_matching_job_owner(self):
        job = self.publish()
        newcomer = testing.worker("New professional")
        offer = self.as_user(newcomer).post("/api/v1/profiles/worker-services/",
                                          {"category": self.electric.pk, "price": 1800}, format="json")
        self.assertEqual(offer.status_code, 201, offer.data)
        service = offer.data["data"]
        self.assertEqual(self.client.get(self.bell).data["unread"], 0)
        with self.captureOnCommitCallbacks(execute=True):
            reviewed = self.as_user(self.admin).post(f"/api/v1/admin/worker-services/{service['id']}/review/",
                                                    {"decision": "APPROVE", "updated_at": service["updated_at"]})
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.assertEqual(self.as_user(newcomer).get(self.bell).data["data"][0]["job"], job)
        customer_bell = "/api/v1/customer/job-alerts/"
        item = self.as_user(self.customer).get(customer_bell).data["data"][0]
        self.assertEqual((item["job"], item["worker_profile"]), (job, newcomer.worker_profile.pk))
        read = f"{customer_bell}{item['id']}/read/"
        outsider = testing.customer("Unrelated")
        self.assertEqual(self.as_user(outsider).post(read).status_code, 404)
        self.assertEqual(self.as_user(self.customer).post(read).status_code, 200)

    @override_settings(WEB_PUSH_PUBLIC_KEY="public", WEB_PUSH_PRIVATE_KEY="private", WEB_PUSH_SUBJECT="mailto:ops@example.invalid")
    def test_device_registration_delivery_and_retry(self):
        wire = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        encode = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
        body = {"endpoint": "https://fcm.googleapis.com/fcm/send/fixture", "auth": encode(b"a" * 16), "p256dh": encode(wire)}
        endpoint = "/api/v1/worker/push-device/"
        self.assertEqual(self.as_user(self.a).put(endpoint, body, format="json").status_code, 200)
        self.assertEqual(self.as_user(self.b).put(endpoint, body, format="json").status_code, 409)
        self.assertEqual(self.client.put(endpoint, {**body, "endpoint": "https://localhost/private"}, format="json").status_code, 400)
        self.publish()
        self.assertEqual(JobPushDelivery.objects.count(), 1)
        with patch("apps.job_listings.services.push.webpush") as send:
            send.return_value.status_code = 503
            self.assertEqual(dispatch(), 0)
            self.assertTrue(JobPushDelivery.objects.exists())
            JobPushDelivery.objects.update(next_attempt=timezone.now())
            send.return_value.status_code = 201
            self.assertEqual(dispatch(), 1)
            self.assertFalse(JobPushDelivery.objects.exists())
        self.assertTrue(PushDevice.objects.exists())

    def test_booking_location_requires_participants_and_an_active_share(self):
        job = self.publish()
        booking = Booking.objects.create(job_listing_id=job, customer_profile=self.customer.customer_profile,
            worker_profile=self.a.worker_profile, price_snapshot=100, formatted_address="Lahore",
            latitude=31.5, longitude=74.35, status="IN_PROGRESS")
        url = f"/api/v1/bookings/{booking.pk}/live-location/"
        self.assertEqual(self.as_user(self.b).get(url).status_code, 404)
        self.assertEqual(self.as_user(self.customer).post(url).status_code, 404)
        session = self.as_user(self.a).post(url).data["data"]["session"]
        body = {"session": session, "latitude": 31.52, "longitude": 74.35, "accuracy": 12, "observed_at": timezone.now().isoformat()}
        self.assertEqual(self.client.put(url, body, format="json").status_code, 200)
        self.assertGreater(self.as_user(self.customer).get(url).data["data"]["distance_km"], 0)
        self.assertEqual(self.as_user(self.a).put(url, {**body, "observed_at": (timezone.now() - timedelta(hours=1)).isoformat()}, format="json").status_code, 400)
        self.as_user(self.a).delete(url, {"session": session}, format="json")
        self.assertEqual(self.client.put(url, body, format="json").status_code, 409)
        self.assertIsNone(self.as_user(self.customer).get(url).data["data"])
