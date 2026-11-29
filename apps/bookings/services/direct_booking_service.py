from django.db import transaction

from apps.bookings.models import Booking, BookingStatusEvent
from apps.common.constants import BookingStatus, JobListingStatus
from apps.common.exceptions import (
    ConflictDomainError,
    ForbiddenDomainError,
    ValidationDomainError,
)
from apps.job_listings.models import JobListing
from apps.profiles.models import CustomerProfile, WorkerProfile, WorkerService

ACTIVE_STATUSES = (
    BookingStatus.PENDING_CONFIRMATION,
    BookingStatus.IN_PROGRESS,
    BookingStatus.CANCEL_REQUESTED,
)
ADDRESS_FALLBACK = "Address shared in chat"


class DirectBookingService:
    @classmethod
    @transaction.atomic
    def hire(cls, customer_user, worker_user, price, category=None, listing=None, title=""):
        customer = CustomerProfile.objects.select_for_update().filter(user=customer_user).first()
        if customer is None:
            raise ForbiddenDomainError("Complete your profile before hiring a worker.")
        worker = WorkerProfile.objects.select_for_update().filter(user=worker_user, user__is_active=True, is_verified_worker=True).first()
        if worker is None:
            raise ValidationDomainError("This worker is no longer available.")
        if Booking.objects.filter(
            customer_profile=customer, worker_profile=worker, status__in=ACTIVE_STATUSES
        ).exists():
            raise ConflictDomainError("You already have an active hire with this worker.")

        if category is None or not category.is_active:
            raise ValidationDomainError("Choose an active category.")
        if listing is None and not worker.services.filter(category=category, is_active=True,
                                                         review_status=WorkerService.Review.APPROVED).exists():
            raise ConflictDomainError("This service is no longer published.")
        if listing and (listing.service_category_id != category.pk or not worker.categories.filter(pk=category.pk).exists()):
            raise ConflictDomainError("The job category is no longer available for this worker.")
        listing = cls._claim_listing(customer, listing) or cls._direct_listing(
            customer, worker, category, title
        )
        booking = Booking.objects.create(
            job_listing=listing,
            customer_profile=customer,
            worker_profile=worker,
            price_snapshot=price,
            formatted_address=listing.formatted_address,
            latitude=listing.latitude,
            longitude=listing.longitude,
            place_id=listing.place_id,
            status=BookingStatus.PENDING_CONFIRMATION,
        )
        BookingStatusEvent.objects.create(
            booking=booking,
            from_status=None,
            to_status=BookingStatus.PENDING_CONFIRMATION,
            user=customer_user,
            note="Hired from chat",
        )
        return booking

    @staticmethod
    def _claim_listing(customer, listing):
        if listing is None:
            return None
        claimed = (
            JobListing.objects.select_for_update()
            .filter(pk=listing.pk, customer_profile=customer, status=JobListingStatus.OPEN)
            .first()
        )
        if claimed is None:
            raise ConflictDomainError("This job is no longer open.")
        claimed.status = JobListingStatus.ASSIGNED
        claimed.save(update_fields=["status", "updated_at"])
        return claimed

    @staticmethod
    def _direct_listing(customer, worker, category, title):
        if category is None:
            raise ValidationDomainError("Choose the service you are hiring for.")
        address = (
            customer.formatted_address
            or ", ".join(part for part in (customer.address_line, customer.city) if part)
            or ADDRESS_FALLBACK
        )
        return JobListing.objects.create(
            customer_profile=customer,
            service_category=category,
            title=(title or f"{category.service_name} with {worker.first_name}")[:150],
            formatted_address=address[:500],
            latitude=customer.latitude,
            longitude=customer.longitude,
            place_id=customer.place_id,
            status=JobListingStatus.ASSIGNED,
            is_direct=True,
        )
