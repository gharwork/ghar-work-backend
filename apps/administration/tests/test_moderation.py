from apps.administration.models import AuditAction, AuditLog
from apps.common.constants import BookingStatus, JobListingStatus, JobSubmissionStatus
from apps.job_listings.models import JobSubmission
from .base import BASE, AdminTestCase


class BookingModerationTests(AdminTestCase):
    def test_list_filters_by_status_and_search(self):
        booking = self.make_booking()
        self.make_booking(BookingStatus.IN_PROGRESS)
        url = BASE + "bookings/"
        self.assertEqual(self.client.get(url).data["pagination"]["count"], 2)
        requested = self.client.get(url, {"status": "cancel_requested"}).data["data"]
        self.assertEqual([row["id"] for row in requested], [booking.pk])
        by_id = self.client.get(url, {"search": f"#{booking.pk}"}).data["data"]
        self.assertEqual([row["id"] for row in by_id], [booking.pk])
        self.assertEqual(self.client.get(url, {"search": "usman"}).data["pagination"]["count"], 2)
        self.assertEqual(self.client.get(url, {"search": "nobody"}).data["pagination"]["count"], 0)
        self.assertEqual(self.client.get(url, {"status": "bogus"}).status_code, 400)

    def test_approve_cancel_request_cancels_and_audits(self):
        booking = self.make_booking()
        response = self.client.post(
            f"{BASE}bookings/{booking.pk}/resolve-cancel/",
            {"decision": "approve", "note": "Worker unreachable"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        log = AuditLog.objects.get()
        self.assertEqual(log.action, AuditAction.CANCEL_REQUEST_APPROVED)
        self.assertEqual((log.target_id, log.note), (booking.pk, "Worker unreachable"))

    def test_reject_cancel_request_resumes_booking(self):
        booking = self.make_booking()
        response = self.client.post(
            f"{BASE}bookings/{booking.pk}/resolve-cancel/", {"decision": "REJECT"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.IN_PROGRESS)
        self.assertEqual(AuditLog.objects.get().action, AuditAction.CANCEL_REQUEST_REJECTED)

    def test_resolve_rejects_wrong_state_and_bad_input(self):
        booking = self.make_booking(BookingStatus.IN_PROGRESS)
        url = f"{BASE}bookings/{booking.pk}/resolve-cancel/"
        self.assertEqual(self.client.post(url, {"decision": "APPROVE"}, format="json").status_code, 409)
        self.assertEqual(self.client.post(url, {"decision": "MAYBE"}, format="json").status_code, 400)
        missing = self.client.post(f"{BASE}bookings/999999/resolve-cancel/", {"decision": "APPROVE"}, format="json")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(AuditLog.objects.count(), 0)


class ListingModerationTests(AdminTestCase):
    def test_list_supports_filters(self):
        self.make_listing("Paint the gate", JobListingStatus.CANCELLED)
        url = BASE + "job-listings/"
        self.assertEqual(self.client.get(url).data["pagination"]["count"], 2)
        open_rows = self.client.get(url, {"status": "OPEN"}).data["data"]
        self.assertEqual([row["title"] for row in open_rows], ["Fix kitchen tap"])
        self.assertEqual(self.client.get(url, {"search": "gate"}).data["pagination"]["count"], 1)
        self.assertEqual(self.client.get(url, {"category": "plumbing"}).data["pagination"]["count"], 2)

    def test_cancel_open_listing_rejects_pending_proposals(self):
        proposal = JobSubmission.objects.create(
            job_listing=self.listing, worker_profile=self.worker_profile, quoted_price=1200
        )
        response = self.client.post(
            f"{BASE}job-listings/{self.listing.pk}/cancel/", {"reason": "Duplicate posting"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.listing.refresh_from_db()
        proposal.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.assertEqual(self.listing.status, JobListingStatus.CANCELLED)
        self.assertEqual(proposal.status, JobSubmissionStatus.REJECTED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        log = AuditLog.objects.get()
        self.assertEqual((log.action, log.note), (AuditAction.JOB_CANCELLED, "Duplicate posting"))

    def test_cancel_requires_reason_and_open_status(self):
        url = f"{BASE}job-listings/{self.listing.pk}/cancel/"
        for body in ({}, {"reason": "bad"}, {"reason": "    "}):
            self.assertEqual(self.client.post(url, body, format="json").status_code, 400, body)
        assigned = self.make_listing("Assigned job", JobListingStatus.ASSIGNED)
        conflict = self.client.post(
            f"{BASE}job-listings/{assigned.pk}/cancel/", {"reason": "Policy violation"}, format="json"
        )
        self.assertEqual(conflict.status_code, 409)
        missing = self.client.post(f"{BASE}job-listings/999999/cancel/", {"reason": "Policy violation"}, format="json")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(AuditLog.objects.count(), 0)


class WorkerVerificationTests(AdminTestCase):
    def url(self, profile_id=None):
        return f"{BASE}workers/{profile_id or self.worker_profile.pk}/verification/"

    def test_verify_then_unverify_with_note(self):
        self.assertEqual(self.client.post(self.url(), {"is_verified": True}, format="json").status_code, 200)
        self.worker_profile.refresh_from_db()
        self.assertTrue(self.worker_profile.is_verified_worker)
        without_note = self.client.post(self.url(), {"is_verified": False}, format="json")
        self.assertEqual(without_note.status_code, 400)
        removed = self.client.post(
            self.url(), {"is_verified": False, "note": "CNIC does not match"}, format="json"
        )
        self.assertEqual(removed.status_code, 200)
        self.worker_profile.refresh_from_db()
        self.assertFalse(self.worker_profile.is_verified_worker)
        actions = list(AuditLog.objects.order_by("id").values_list("action", flat=True))
        self.assertEqual(actions, [AuditAction.WORKER_VERIFIED, AuditAction.WORKER_UNVERIFIED])

    def test_unknown_worker_returns_not_found(self):
        self.assertEqual(self.client.post(self.url(999999), {"is_verified": True}, format="json").status_code, 404)
