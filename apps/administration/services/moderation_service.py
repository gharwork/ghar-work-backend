from django.db import transaction
from django.db.models import Q

from apps.bookings.models import Booking
from apps.bookings.services.booking_service import BookingService
from apps.common.constants import BookingStatus, JobListingStatus, JobSubmissionStatus
from apps.common.exceptions import ConflictDomainError, NotFoundDomainError, ValidationDomainError
from apps.job_listings.models import JobListing, JobSubmission
from apps.profiles.services import WorkerProfileService

PERSON_FIELDS = ("first_name", "last_name")


def clean_choice(value, choices, label):
    if not value:
        return None
    cleaned = str(value).strip().upper()
    if cleaned not in choices.values:
        raise ValidationDomainError(
            f"Unknown {label}.", {label: [f"Use one of: {', '.join(choices.values)}."]}
        )
    return cleaned


def person_filter(prefix, term):
    query = Q()
    for field in PERSON_FIELDS:
        query |= Q(**{f"{prefix}__{field}__icontains": term})
    return query


def search_term(value):
    return str(value or "").strip().lstrip("#")


class ModerationService:
    @staticmethod
    def list_bookings(status=None, search=None):
        queryset = Booking.objects.select_related(
            "job_listing", "customer_profile", "worker_profile"
        ).prefetch_related("status_events", "worker_profile__categories")
        cleaned = clean_choice(status, BookingStatus, "status")
        if cleaned:
            queryset = queryset.filter(status=cleaned)
        term = search_term(search)
        if term.isdigit():
            queryset = queryset.filter(id=int(term))
        elif term:
            queryset = queryset.filter(
                person_filter("customer_profile", term)
                | person_filter("worker_profile", term)
                | Q(job_listing__title__icontains=term)
            )
        return queryset.order_by("-created_at")

    @staticmethod
    def list_listings(status=None, category=None, search=None):
        queryset = JobListing.objects.select_related("customer_profile", "service_category")
        cleaned = clean_choice(status, JobListingStatus, "status")
        if cleaned:
            queryset = queryset.filter(status=cleaned)
        if category:
            queryset = queryset.filter(service_category__service_key=str(category).strip().upper())
        term = search_term(search)
        if term.isdigit():
            queryset = queryset.filter(id=int(term))
        elif term:
            queryset = queryset.filter(Q(title__icontains=term) | person_filter("customer_profile", term))
        return queryset.order_by("-created_at")

    @staticmethod
    @transaction.atomic
    def cancel_listing(listing_id):
        try:
            listing = JobListing.objects.select_for_update().get(id=listing_id)
        except JobListing.DoesNotExist:
            raise NotFoundDomainError("Job listing not found.")
        if listing.status != JobListingStatus.OPEN:
            raise ConflictDomainError(
                f"Only open listings can be removed. This listing is '{listing.status}'; "
                "resolve its booking instead."
            )
        listing.status = JobListingStatus.CANCELLED
        listing.save(update_fields=["status", "updated_at"])
        JobSubmission.objects.filter(
            job_listing=listing, status=JobSubmissionStatus.PENDING
        ).update(status=JobSubmissionStatus.REJECTED)
        return listing

    @staticmethod
    def resolve_cancel_request(admin_user, booking_id, decision):
        BookingService.resolve_cancel_request(
            acting_user=admin_user, booking_id=booking_id, decision=decision
        )
        return BookingService.get_booking_by_id(booking_id)

    @staticmethod
    def set_worker_verification(profile_id, is_verified):
        return WorkerProfileService.admin_update_worker_verification_by_id(profile_id, is_verified)
