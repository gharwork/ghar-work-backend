from django.db import IntegrityError, transaction
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from apps.categories.models import ServiceCategory
from apps.roles.models import Role
from apps.common.constants import (
    BookingStatus,
    JobListingStatus,
    JobSubmissionStatus,
    RoleEnum,
)
from apps.profiles.models import CustomerProfile, WorkerProfile
from apps.job_listings.models import JobListing, JobSubmission
from apps.bookings.models import Booking
from apps.bookings.services.booking_service import BookingService
from apps.common.exceptions import ConflictDomainError, InvalidStateTransitionError

User = get_user_model()


class BookingStateMachineAndTransitionsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer_role = Role.objects.create(role_key=RoleEnum.CUSTOMER, role_display_name="Customer")
        self.worker_role = Role.objects.create(role_key=RoleEnum.WORKER, role_display_name="Worker")
        self.admin_role = Role.objects.create(role_key=RoleEnum.ADMIN, role_display_name="Admin")

        self.category = ServiceCategory.objects.create(service_name="Plumbing", service_key="plumbing")

        # Users
        self.customer_user = User.objects.create_user(phone="+923001111111", first_name="Ali", last_name="Customer", role=self.customer_role)
        self.customer_profile = CustomerProfile.objects.create(
            user=self.customer_user,
            first_name="Ali",
            last_name="Customer",
            formatted_address="Gulberg, Lahore",
            latitude=31.5204,
            longitude=74.3587,
        )

        self.other_customer_user = User.objects.create_user(phone="+923009999999", first_name="Other", last_name="Customer", role=self.customer_role)
        self.other_customer_profile = CustomerProfile.objects.create(
            user=self.other_customer_user,
            first_name="Other",
            last_name="Customer",
        )

        self.worker_user = User.objects.create_user(phone="+923002222222", first_name="Usman", last_name="Worker", role=self.worker_role)
        self.worker_profile = WorkerProfile.objects.create(
            user=self.worker_user,
            is_verified_worker=True, first_name="Usman",
            last_name="Worker",
            cnic_number="35201-2222222-1",
            formatted_address="Model Town, Lahore",
        )
        self.worker_profile.categories.add(self.category)

        self.admin_user = User.objects.create_user(email="admin@gharwork.com", role=self.admin_role)
        self.staff_non_admin_user = User.objects.create_user(email="staff@gharwork.com", is_staff=True, role=self.customer_role)

    def _create_open_listing_and_submission(self):
        listing = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.category,
            title="Fix pipes",
            budget="2000.00",
            formatted_address="Gulberg, Lahore",
            status=JobListingStatus.OPEN,
        )
        submission = JobSubmission.objects.create(
            job_listing=listing,
            worker_profile=self.worker_profile,
            quoted_price="1800.00",
            message="Ready to work",
            status=JobSubmissionStatus.PENDING,
        )
        return listing, submission

    # --- 1. PENDING_CONFIRMATION -> IN_PROGRESS (worker confirms via /accept/) ---
    def test_transition_worker_confirms(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)

        self.assertEqual(booking.status, BookingStatus.PENDING_CONFIRMATION)
        listing.refresh_from_db()
        self.assertEqual(listing.status, JobListingStatus.ASSIGNED)

        # Worker confirms via API endpoint
        self.client.force_authenticate(user=self.worker_user)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/accept/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.IN_PROGRESS)
        self.assertIsNotNone(booking.confirmed_at)
        self.assertEqual(listing.status, JobListingStatus.ASSIGNED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 2. PENDING_CONFIRMATION -> CANCELLED (worker declines via /decline/) ---
    def test_transition_worker_declines(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)

        self.client.force_authenticate(user=self.worker_user)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/decline/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(listing.status, JobListingStatus.OPEN)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 3. PENDING_CONFIRMATION -> CANCELLED (customer drops worker: reopen_listing=True) ---
    def test_transition_customer_drops_worker_pending_confirmation(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)

        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel/",
            {"reopen_listing": True, "reason": "Dropping worker"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(listing.status, JobListingStatus.OPEN)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 4. PENDING_CONFIRMATION -> CANCELLED (customer cancels job: reopen_listing=False) ---
    def test_transition_customer_cancels_job_pending_confirmation(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)

        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel/",
            {"reopen_listing": False, "reason": "No longer needed"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(listing.status, JobListingStatus.CANCELLED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 1)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 5. IN_PROGRESS -> CANCELLED (customer cancels job: reopen_listing=False) ---
    def test_transition_customer_cancels_job_in_progress(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)

        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel/",
            {"reopen_listing": False, "reason": "Cancelled mid-way"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(listing.status, JobListingStatus.CANCELLED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 1)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 6. IN_PROGRESS -> CANCELLED (customer drops worker: reopen_listing=True) ---
    def test_transition_customer_drops_worker_in_progress(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)

        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel/",
            {"reopen_listing": True, "reason": "Worker didn't show up"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(listing.status, JobListingStatus.OPEN)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 7. IN_PROGRESS -> CANCEL_REQUESTED (worker requests cancel) ---
    def test_transition_worker_requests_cancel_in_progress(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)

        self.client.force_authenticate(user=self.worker_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel/",
            {"reason": "Emergency occurred"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCEL_REQUESTED)
        self.assertIsNotNone(booking.cancel_requested_at)
        self.assertEqual(listing.status, JobListingStatus.ASSIGNED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 8. CANCEL_REQUESTED -> CANCELLED (customer confirms cancel) ---
    def test_transition_customer_confirms_cancel_request(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)
        BookingService.cancel_booking_by_worker(self.worker_user, booking.id, "Emergency")

        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel-request/resolve/",
            {"decision": "APPROVE"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(listing.status, JobListingStatus.OPEN)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 1)

    # --- 9. CANCEL_REQUESTED -> IN_PROGRESS (customer rejects cancel request) ---
    def test_transition_customer_rejects_cancel_request(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)
        BookingService.cancel_booking_by_worker(self.worker_user, booking.id, "Emergency")

        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel-request/resolve/",
            {"decision": "REJECT"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.IN_PROGRESS)
        self.assertIsNone(booking.cancel_requested_at)
        self.assertEqual(listing.status, JobListingStatus.ASSIGNED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 10. CANCEL_REQUESTED -> CANCELLED (admin confirms cancel request) ---
    def test_transition_admin_confirms_cancel_request(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)
        BookingService.cancel_booking_by_worker(self.worker_user, booking.id, "Emergency")

        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel-request/resolve/",
            {"decision": "APPROVE"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(listing.status, JobListingStatus.OPEN)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 1)

    # --- 11. CANCEL_REQUESTED -> IN_PROGRESS (admin rejects cancel request) ---
    def test_transition_admin_rejects_cancel_request(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)
        BookingService.cancel_booking_by_worker(self.worker_user, booking.id, "Emergency")

        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post(
            f"/api/v1/bookings/{booking.id}/cancel-request/resolve/",
            {"decision": "REJECT"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.IN_PROGRESS)
        self.assertIsNone(booking.cancel_requested_at)
        self.assertEqual(listing.status, JobListingStatus.ASSIGNED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 0)
        self.assertEqual(self.worker_profile.jobs_cancelled, 0)

    # --- 12 & 13. IN_PROGRESS / CANCEL_REQUESTED -> DONE (mark_done via /complete/) ---
    def test_transition_mark_done(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)

        # Attempting complete on PENDING_CONFIRMATION returns 409
        self.client.force_authenticate(user=self.customer_user)
        res_pending = self.client.post(f"/api/v1/bookings/{booking.id}/complete/")
        self.assertEqual(res_pending.status_code, status.HTTP_409_CONFLICT)

        BookingService.accept_booking(self.worker_user, booking.id)

        # Customer or worker can mark done
        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/complete/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        booking.refresh_from_db()
        listing.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()

        self.assertEqual(booking.status, BookingStatus.DONE)
        self.assertEqual(booking.completed_by, RoleEnum.CUSTOMER)
        self.assertEqual(listing.status, JobListingStatus.CLOSED)
        self.assertEqual(self.customer_profile.jobs_completed, 1)
        self.assertEqual(self.worker_profile.jobs_completed, 1)

    # --- INVALID TRANSITIONS RETURN 409 ---
    def test_invalid_transitions_return_409(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)
        BookingService.complete_booking(self.customer_user, booking.id)

        # Booking is now DONE. Attempting to accept or complete again fails with 409
        self.client.force_authenticate(user=self.worker_user)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/accept/")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertFalse(response.data["success"])

        # Customer attempting to accept returns 403 (wrong role) or 409
        listing2, submission2 = self._create_open_listing_and_submission()
        booking2 = BookingService.create_booking_from_approval(self.customer_user, submission2.id)
        self.client.force_authenticate(user=self.customer_user)
        response2 = self.client.post(f"/api/v1/bookings/{booking2.id}/accept/")
        self.assertEqual(response2.status_code, status.HTTP_403_FORBIDDEN)

    # --- PARTIAL UNIQUE CONSTRAINT TEST ---
    def test_partial_unique_constraint_two_active_bookings_fails(self):
        listing, submission = self._create_open_listing_and_submission()
        BookingService.create_booking_from_approval(self.customer_user, submission.id)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Booking.objects.create(
                    job_listing=listing,
                    customer_profile=self.customer_profile,
                    worker_profile=self.worker_profile,
                    price_snapshot=1500,
                    formatted_address="Test address",
                    status=BookingStatus.IN_PROGRESS,
                )

    # --- CONCURRENT APPROVAL TEST ---
    def test_concurrent_approval_of_two_submissions_only_one_wins(self):
        listing, submission1 = self._create_open_listing_and_submission()

        worker_user_2 = User.objects.create_user(phone="+923003333333", first_name="Bilal", last_name="Worker", role=self.worker_role)
        worker_profile_2 = WorkerProfile.objects.create(
            user=worker_user_2,
            first_name="Bilal",
            last_name="Worker",
            cnic_number="35201-3333333-1",
        )
        worker_profile_2.categories.add(self.category)

        submission2 = JobSubmission.objects.create(
            job_listing=listing,
            worker_profile=worker_profile_2,
            quoted_price="1700.00",
            status=JobSubmissionStatus.PENDING,
        )

        booking1 = BookingService.create_booking_from_approval(self.customer_user, submission1.id)
        self.assertIsNotNone(booking1)
        listing.refresh_from_db()
        self.assertEqual(listing.status, JobListingStatus.ASSIGNED)

        with self.assertRaises(ConflictDomainError):
            BookingService.create_booking_from_approval(self.customer_user, submission2.id)

    # --- ADMIN SEES ALL BOOKINGS & WAITING_HOURS ---
    def test_admin_sees_all_bookings_and_waiting_hours(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)
        BookingService.accept_booking(self.worker_user, booking.id)
        BookingService.cancel_booking_by_worker(self.worker_user, booking.id, "Emergency")

        self.client.force_authenticate(user=self.admin_user)
        response = self.client.get("/api/v1/bookings/?status=CANCEL_REQUESTED")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertIn("pagination", response.data)
        self.assertEqual(len(response.data["data"]), 1)
        self.assertIsNotNone(response.data["data"][0]["waiting_hours"])

    # --- CUSTOMER REQUESTING ANOTHER CUSTOMER'S BOOKING GETS 404 ---
    def test_customer_requesting_another_customer_booking_gets_404(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)

        self.client.force_authenticate(user=self.other_customer_user)
        response = self.client.get(f"/api/v1/bookings/{booking.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # --- STAFF NON-ADMIN IS DENIED ADMIN ENDPOINTS (403) ---
    def test_staff_non_admin_is_denied_admin_endpoints(self):
        self.client.force_authenticate(user=self.staff_non_admin_user)
        # GET /api/v1/users/
        response_users = self.client.get("/api/v1/users/")
        self.assertEqual(response_users.status_code, status.HTTP_403_FORBIDDEN)

        # GET /api/v1/profiles/customers/
        response_profiles = self.client.get("/api/v1/profiles/customers/")
        self.assertEqual(response_profiles.status_code, status.HTTP_403_FORBIDDEN)

        # GET /api/v1/job-listings/
        response_listings = self.client.get("/api/v1/job-listings/")
        self.assertEqual(response_listings.status_code, status.HTTP_403_FORBIDDEN)

    # --- REMOVED ROUTES RETURN 404 ---
    def test_removed_routes_return_404(self):
        self.client.force_authenticate(user=self.admin_user)
        # /api/v1/auth/admin/user/
        r1 = self.client.get("/api/v1/auth/admin/user/")
        self.assertEqual(r1.status_code, status.HTTP_404_NOT_FOUND)

        # /api/v1/profiles/admin/
        r2 = self.client.get("/api/v1/profiles/admin/worker/")
        self.assertEqual(r2.status_code, status.HTTP_404_NOT_FOUND)

        # /api/v1/bookings/admin/
        r3 = self.client.get("/api/v1/bookings/admin/")
        self.assertEqual(r3.status_code, status.HTTP_404_NOT_FOUND)

        # /api/v1/listings/
        r4 = self.client.get("/api/v1/listings/")
        self.assertEqual(r4.status_code, status.HTTP_404_NOT_FOUND)

        # /api/v1/bookings/<id>/action/
        r5 = self.client.post("/api/v1/bookings/1/action/", {"action": "mark_done"})
        self.assertEqual(r5.status_code, status.HTTP_404_NOT_FOUND)

    # --- AVAILABLE ACTIONS ENDPOINT ---
    def test_available_actions_endpoint(self):
        listing, submission = self._create_open_listing_and_submission()
        booking = BookingService.create_booking_from_approval(self.customer_user, submission.id)

        # Worker sees accept, decline on PENDING_CONFIRMATION
        self.client.force_authenticate(user=self.worker_user)
        r_worker = self.client.get(f"/api/v1/bookings/{booking.id}/available-actions/")
        self.assertEqual(r_worker.status_code, status.HTTP_200_OK)
        self.assertEqual(r_worker.data["data"], ["accept", "decline"])

        # Customer sees cancel on PENDING_CONFIRMATION
        self.client.force_authenticate(user=self.customer_user)
        r_cust = self.client.get(f"/api/v1/bookings/{booking.id}/available-actions/")
        self.assertEqual(r_cust.status_code, status.HTTP_200_OK)
        self.assertEqual(r_cust.data["data"], ["cancel"])
