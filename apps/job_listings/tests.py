from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from apps.categories.models import ServiceCategory
from apps.roles.models import Role
from apps.common.constants import BookingStatus, JobListingStatus, JobSubmissionStatus, RoleEnum
from apps.profiles.models import CustomerProfile, WorkerProfile
from apps.job_listings.models import JobListing, JobSubmission
from apps.bookings.models import Booking

User = get_user_model()


class JobListingsAndSubmissionsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer_role = Role.objects.create(role_key=RoleEnum.CUSTOMER, role_display_name="Customer")
        self.worker_role = Role.objects.create(role_key=RoleEnum.WORKER, role_display_name="Worker")
        self.admin_role = Role.objects.create(role_key=RoleEnum.ADMIN, role_display_name="Admin")

        self.cat_plumbing = ServiceCategory.objects.create(service_name="Plumbing", service_key="plumbing")
        self.cat_electric = ServiceCategory.objects.create(service_name="Electrical", service_key="electrical")

        # Customer setup
        self.customer_user = User.objects.create_user(phone="+923001111111", first_name="Ali", last_name="Customer", role=self.customer_role, can_post_jobs=True)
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

        # Worker setup (offers plumbing only)
        self.worker_user = User.objects.create_user(phone="+923002222222", first_name="Usman", last_name="Worker", role=self.worker_role)
        self.worker_profile = WorkerProfile.objects.create(
            user=self.worker_user,
            is_verified_worker=True, first_name="Usman",
            last_name="Worker",
            cnic_number="35201-1111111-1",
            formatted_address="Model Town, Lahore",
            latitude=31.4800,
            longitude=74.3200,
        )
        self.worker_profile.categories.add(self.cat_plumbing)

        # Admin setup
        self.admin_user = User.objects.create_user(email="admin@gharwork.com", role=self.admin_role)

    def test_service_category_key_uppercased_on_save(self):
        cat = ServiceCategory.objects.create(service_name="Carpentry", service_key="carpenter")
        self.assertEqual(cat.service_key, "CARPENTER")

    def test_customer_creates_listing_increments_jobs_posted(self):
        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            "/api/v1/customer/job-listings/",
            {
                "service_category": self.cat_plumbing.id,
                "title": "Fix leaking bathroom tap",
                "description": "Pipe leaking under sink",
                "budget": "2000.00",
                "formatted_address": "Gulberg III, Lahore",
                "latitude": 31.5204,
                "longitude": 74.3587,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])

        self.customer_profile.refresh_from_db()
        self.assertEqual(self.customer_profile.jobs_posted, 1)

        listing = JobListing.objects.get(id=response.data["data"]["id"])
        self.assertEqual(listing.status, JobListingStatus.PENDING_REVIEW)

    def test_customer_creates_listing_inheriting_profile_location(self):
        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            "/api/v1/customer/job-listings/",
            {
                "service_category": self.cat_plumbing.id,
                "title": "Fix pipe without sending address",
                "budget": "2000.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        listing = JobListing.objects.get(id=response.data["data"]["id"])
        self.assertEqual(listing.formatted_address, "Gulberg, Lahore")
        self.assertEqual(listing.latitude, 31.5204)
        self.assertEqual(listing.longitude, 74.3587)

    def test_job_location_accepts_an_address_or_a_complete_pin(self):
        self.client.force_authenticate(user=self.customer_user)
        url = "/api/v1/customer/job-listings/"
        base = {"service_category": self.cat_plumbing.id, "title": "Repair a pipe"}
        for location in (
            {"formatted_address": "DHA, Karachi", "latitude": None, "longitude": None},
            {"formatted_address": "", "latitude": 24.86, "longitude": 67.00},
        ):
            response = self.client.post(url, {**base, **location}, format="json")
            self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
            listing = JobListing.objects.get(pk=response.data["data"]["id"])
            for field, value in location.items():
                self.assertEqual(getattr(listing, field), value)
        detail = f"{url}{listing.pk}/"
        response = self.client.patch(detail, {"formatted_address": "Gulshan, Karachi"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        listing.refresh_from_db()
        self.assertIsNone(listing.latitude)
        self.assertIsNone(listing.longitude)
        for invalid in ({"latitude": 24.86}, {"latitude": None, "longitude": None}):
            response = self.client.post(url, {**base, **invalid}, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)

    def test_customer_requesting_another_customer_listing_gets_404(self):
        listing = JobListing.objects.create(
            customer_profile=self.other_customer_profile,
            service_category=self.cat_plumbing,
            title="Other customer job",
            formatted_address="Lahore",
            status=JobListingStatus.OPEN,
        )
        self.client.force_authenticate(user=self.customer_user)
        response = self.client.get(f"/api/v1/customer/job-listings/{listing.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_customer_edits_listing_only_while_open(self):
        listing = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_plumbing,
            title="Original title", latitude=31.52, longitude=74.35,
            formatted_address="Gulberg, Lahore",
            status=JobListingStatus.OPEN,
        )
        self.client.force_authenticate(user=self.customer_user)

        # Successful edit while OPEN
        response = self.client.patch(
            f"/api/v1/customer/job-listings/{listing.id}/",
            {"title": "Updated title"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        listing.refresh_from_db()
        self.assertEqual(listing.title, "Updated title")

        # Edit fails with 409 when not OPEN
        listing.status = JobListingStatus.ASSIGNED
        listing.save()
        response2 = self.client.patch(
            f"/api/v1/customer/job-listings/{listing.id}/",
            {"title": "Cannot edit this"},
            format="json",
        )
        self.assertEqual(response2.status_code, status.HTTP_409_CONFLICT)
        self.assertFalse(response2.data["success"])

    def test_worker_submit_proposal_valid_and_category_restriction(self):
        listing_plumbing = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_plumbing,
            title="Plumbing work",
            formatted_address="Gulberg, Lahore",
            status=JobListingStatus.OPEN,
        )
        listing_electric = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_electric,
            title="Electric work",
            formatted_address="Gulberg, Lahore",
            status=JobListingStatus.OPEN,
        )
        self.client.force_authenticate(user=self.worker_user)

        # Worker does not offer electrical -> 403
        response_electric = self.client.post(
            f"/api/v1/worker/job-listings/{listing_electric.id}/proposals/",
            {"quoted_price": "2500.00", "message": "I can do this"},
            format="json",
        )
        self.assertEqual(response_electric.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(response_electric.data["success"])

        # Worker offers plumbing -> 201
        response_plumbing = self.client.post(
            f"/api/v1/worker/job-listings/{listing_plumbing.id}/proposals/",
            {"quoted_price": "1800.00", "message": "I am a skilled plumber"},
            format="json",
        )
        self.assertEqual(response_plumbing.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response_plumbing.data["success"])

        # Duplicate proposal on same listing -> 409
        response_duplicate = self.client.post(
            f"/api/v1/worker/job-listings/{listing_plumbing.id}/proposals/",
            {"quoted_price": "1700.00"},
            format="json",
        )
        self.assertEqual(response_duplicate.status_code, status.HTTP_409_CONFLICT)

    def test_worker_withdraws_pending_proposal_while_open(self):
        listing = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_plumbing,
            title="Plumbing work",
            formatted_address="Gulberg, Lahore",
            status=JobListingStatus.OPEN,
        )
        submission = JobSubmission.objects.create(
            job_listing=listing,
            worker_profile=self.worker_profile,
            quoted_price="1500.00",
            status=JobSubmissionStatus.PENDING,
        )
        self.client.force_authenticate(user=self.worker_user)
        response = self.client.post(f"/api/v1/worker/proposals/{submission.id}/withdraw/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        submission.refresh_from_db()
        self.assertEqual(submission.status, JobSubmissionStatus.WITHDRAWN)

    def test_listing_cancellation_with_all_active_statuses(self):
        from apps.job_listings.services.listing_service import JobListingService

        # Case 1: Cancel listing with no active booking
        listing1 = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_plumbing,
            title="Job 1",
            formatted_address="Lahore",
            status=JobListingStatus.OPEN,
        )
        JobListingService.cancel_listing(self.customer_user, listing1.id)
        listing1.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.assertEqual(listing1.status, JobListingStatus.CANCELLED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 1)

        # Case 2: Cancel listing with booking in PENDING_CONFIRMATION
        listing2 = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_plumbing,
            title="Job 2",
            formatted_address="Lahore",
            status=JobListingStatus.ASSIGNED,
        )
        booking2 = Booking.objects.create(
            job_listing=listing2,
            customer_profile=self.customer_profile,
            worker_profile=self.worker_profile,
            price_snapshot=1500,
            formatted_address="Lahore",
            status=BookingStatus.PENDING_CONFIRMATION,
        )
        JobListingService.cancel_listing(self.customer_user, listing2.id)
        listing2.refresh_from_db()
        booking2.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.assertEqual(listing2.status, JobListingStatus.CANCELLED)
        self.assertEqual(booking2.status, BookingStatus.CANCELLED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 2)

        # Case 3: Cancel listing with booking in IN_PROGRESS
        listing3 = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_plumbing,
            title="Job 3",
            formatted_address="Lahore",
            status=JobListingStatus.ASSIGNED,
        )
        booking3 = Booking.objects.create(
            job_listing=listing3,
            customer_profile=self.customer_profile,
            worker_profile=self.worker_profile,
            price_snapshot=1500,
            formatted_address="Lahore",
            status=BookingStatus.IN_PROGRESS,
        )
        JobListingService.cancel_listing(self.customer_user, listing3.id)
        listing3.refresh_from_db()
        booking3.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.assertEqual(listing3.status, JobListingStatus.CANCELLED)
        self.assertEqual(booking3.status, BookingStatus.CANCELLED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 3)

        # Case 4: Cancel listing with booking in CANCEL_REQUESTED (Step 7 bug fix)
        listing4 = JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.cat_plumbing,
            title="Job 4",
            formatted_address="Lahore",
            status=JobListingStatus.ASSIGNED,
        )
        booking4 = Booking.objects.create(
            job_listing=listing4,
            customer_profile=self.customer_profile,
            worker_profile=self.worker_profile,
            price_snapshot=1500,
            formatted_address="Lahore",
            status=BookingStatus.CANCEL_REQUESTED,
        )
        JobListingService.cancel_listing(self.customer_user, listing4.id)
        listing4.refresh_from_db()
        booking4.refresh_from_db()
        self.customer_profile.refresh_from_db()
        self.worker_profile.refresh_from_db()
        self.assertEqual(listing4.status, JobListingStatus.CANCELLED)
        self.assertEqual(booking4.status, BookingStatus.CANCELLED)
        self.assertEqual(self.customer_profile.jobs_cancelled, 4)
        self.assertEqual(self.worker_profile.jobs_cancelled, 1)  # worker requested cancel
