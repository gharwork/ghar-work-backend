from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings.models import Booking
from apps.categories.models import ServiceCategory
from apps.common.constants import BookingStatus, JobListingStatus, RoleEnum
from apps.job_listings.models import JobListing
from apps.profiles.models import CustomerProfile, WorkerProfile
from apps.roles.models import Role

User = get_user_model()
BASE = "/api/v1/admin/"


class AdminTestCase(TestCase):
    def setUp(self):
        roles = {
            key: Role.objects.create(role_key=key, role_display_name=key.label)
            for key in RoleEnum
        }
        self.admin = User.objects.create_user(
            phone="+923000000001", first_name="Ada", last_name="Admin", role=roles[RoleEnum.ADMIN]
        )
        self.customer = User.objects.create_user(
            phone="+923000000002", first_name="Ali", last_name="Customer", role=roles[RoleEnum.CUSTOMER]
        )
        self.worker = User.objects.create_user(
            phone="+923000000003", first_name="Usman", last_name="Worker", role=roles[RoleEnum.WORKER]
        )
        self.customer_profile = CustomerProfile.objects.create(
            user=self.customer, first_name="Ali", last_name="Customer"
        )
        self.worker_profile = WorkerProfile.objects.create(
            user=self.worker,
            first_name="Usman",
            last_name="Worker",
            cnic_number="35202-0000000-1",
            starting_price=1500,
        )
        self.category = ServiceCategory.objects.create(service_name="Plumbing", service_key="PLUMBING")
        self.worker_profile.categories.add(self.category)
        self.listing = self.make_listing("Fix kitchen tap")
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def make_listing(self, title, status=JobListingStatus.OPEN):
        return JobListing.objects.create(
            customer_profile=self.customer_profile,
            service_category=self.category,
            title=title,
            formatted_address="Gulberg, Lahore",
            status=status,
        )

    def make_booking(self, status=BookingStatus.CANCEL_REQUESTED):
        listing = self.make_listing("Repair geyser", JobListingStatus.ASSIGNED)
        requested = status == BookingStatus.CANCEL_REQUESTED
        return Booking.objects.create(
            job_listing=listing,
            customer_profile=self.customer_profile,
            worker_profile=self.worker_profile,
            price_snapshot=1500,
            formatted_address="Gulberg, Lahore",
            status=status,
            cancel_requested_at=timezone.now() if requested else None,
        )

    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client
