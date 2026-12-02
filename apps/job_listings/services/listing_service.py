from django.db import transaction
from django.contrib.auth import get_user_model

from apps.common.constants import JobListingStatus, JobSubmissionStatus
from apps.common.exceptions import (
    ConflictDomainError,
    ForbiddenDomainError,
    NotFoundDomainError,
    ValidationDomainError,
)
from apps.common.utils.geo import haversine_distance
from apps.job_listings.models import JobListing, JobSubmission
from apps.profiles.models import CustomerProfile, WorkerProfile


def validate_location(address, latitude, longitude):
    if latitude is None and longitude is None:
        if not address.strip():
            raise ValidationDomainError("Enter the job address or choose a map location.",
                                        {"formatted_address": ["Enter an address or choose a map location."]})
        return
    if latitude is None or longitude is None or not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValidationDomainError("Choose a valid map location for this job.",
                                    {"latitude": ["Choose a valid map pin or use the address alone."]})


class JobListingService:
    @staticmethod
    def require_posting_access(user):
        allowed = get_user_model().objects.select_for_update().filter(
            pk=user.pk, role__role_key="CUSTOMER", can_post_jobs=True, is_active=True
        ).first()
        if not allowed:
            raise ForbiddenDomainError("An administrator must enable job posting for your account.")

    @classmethod
    @transaction.atomic
    def create_listing(cls, customer_user, data):
        """
        Creates a new JobListing for the authenticated customer.
        Increments customer's jobs_posted counter in the same transaction.
        """
        cls.require_posting_access(customer_user)
        try:
            customer_profile = CustomerProfile.objects.select_for_update().get(user=customer_user)
        except CustomerProfile.DoesNotExist:
            raise ForbiddenDomainError("Only users with a Customer Profile can create job listings.")

        data = data.copy()
        data["customer_profile"] = customer_profile
        data["status"] = JobListingStatus.PENDING_REVIEW

        address = data.get("formatted_address", "").strip()
        if not address and "latitude" not in data and "longitude" not in data:
            address = customer_profile.formatted_address or ", ".join(
                part for part in (customer_profile.address_line, customer_profile.city) if part
            )
            if customer_profile.latitude is not None and customer_profile.longitude is not None:
                data.update(latitude=customer_profile.latitude, longitude=customer_profile.longitude,
                            place_id=customer_profile.place_id)
        data["formatted_address"] = address
        validate_location(address, data.get("latitude"), data.get("longitude"))
        if data.get("latitude") is None:
            data["place_id"] = ""
        listing = JobListing.objects.create(**data)

        customer_profile.jobs_posted += 1
        customer_profile.save(update_fields=["jobs_posted", "updated_at"])

        return listing

    @staticmethod
    def list_customer_listings(customer_user, status=None):
        """
        List listings owned by customer_user, filterable by status.
        """
        try:
            customer_profile = CustomerProfile.objects.get(user=customer_user)
        except CustomerProfile.DoesNotExist:
            raise ForbiddenDomainError("Only users with a Customer Profile can view their listings.")

        queryset = (
            JobListing.objects.filter(customer_profile=customer_profile, is_direct=False)
            .select_related("service_category", "customer_profile")
            .order_by("-created_at")
        )

        if status:
            status_clean = str(status).strip().upper()
            queryset = queryset.filter(status=status_clean)

        return queryset

    @staticmethod
    def get_customer_listing(customer_user, listing_id, for_update=False):
        """
        Get listing owned by customer_user, otherwise 404.
        """
        try:
            qs = JobListing.objects.select_related("customer_profile", "service_category")
            if for_update:
                qs = qs.select_for_update()
            listing = qs.get(id=listing_id)
        except JobListing.DoesNotExist:
            raise NotFoundDomainError("Job listing not found.")

        if listing.customer_profile.user_id != customer_user.id:
            raise NotFoundDomainError("Job listing not found.")

        return listing

    @classmethod
    @transaction.atomic
    def edit_listing(cls, customer_user, listing_id, data):
        """
        Customer edits own listing. Can only be edited while OPEN.
        """
        cls.require_posting_access(customer_user)
        listing = cls.get_customer_listing(customer_user, listing_id, for_update=True)

        if listing.status not in (JobListingStatus.OPEN, JobListingStatus.PENDING_REVIEW, JobListingStatus.DECLINED):
            raise ConflictDomainError(
                f"Assigned and closed jobs cannot be edited. Current status: '{listing.status}'."
            )

        data = data.copy()
        address_changed = "formatted_address" in data and data["formatted_address"] != listing.formatted_address
        if address_changed and "latitude" not in data and "longitude" not in data:
            data.update(latitude=None, longitude=None, place_id="")
        if any(key in data and data[key] != getattr(listing, key) for key in ("service_category", "latitude", "longitude")):
            listing.alerts.all().delete()
        for field, value in data.items():
            if field not in ("id", "customer_profile", "status", "created_at", "updated_at"):
                setattr(listing, field, value)

        validate_location(listing.formatted_address, listing.latitude, listing.longitude)
        if listing.latitude is None:
            listing.place_id = ""
        listing.status = JobListingStatus.PENDING_REVIEW
        listing.save()
        return listing

    @classmethod
    @transaction.atomic
    def cancel_listing(cls, customer_user, listing_id):
        """
        Customer cancels own listing.
        If an active booking exists, follows Step 7 cancellation rules.
        If no active booking, sets status CANCELLED, rejects pending submissions,
        and increments customer jobs_cancelled.
        """
        listing = cls.get_customer_listing(customer_user, listing_id, for_update=True)

        if listing.status in (JobListingStatus.CANCELLED, JobListingStatus.CLOSED):
            raise ConflictDomainError(
                f"Cannot cancel a job listing that is already '{listing.status}'."
            )

        from apps.bookings.services.booking_service import BookingService

        active_booking_handled = BookingService.cancel_active_booking_for_listing(
            customer_user=customer_user,
            listing=listing,
            note="Customer cancelled job listing",
        )

        if not active_booking_handled:
            listing.status = JobListingStatus.CANCELLED
            listing.save(update_fields=["status", "updated_at"])

            customer_profile = CustomerProfile.objects.select_for_update().get(id=listing.customer_profile_id)
            customer_profile.jobs_cancelled += 1
            customer_profile.save(update_fields=["jobs_cancelled", "updated_at"])

            # Set remaining PENDING submissions to REJECTED
            JobSubmission.objects.filter(
                job_listing=listing, status=JobSubmissionStatus.PENDING
            ).update(status=JobSubmissionStatus.REJECTED)

        listing.refresh_from_db()
        return listing

    @staticmethod
    def list_worker_job_listings(worker_user, category=None, radius_km=10.0, latitude=None, longitude=None):
        """
        List OPEN listings in the worker's linked categories only.
        Each result includes distance_km.
        """
        try:
            worker_profile = WorkerProfile.objects.prefetch_related("categories").get(user=worker_user)
        except WorkerProfile.DoesNotExist:
            raise ForbiddenDomainError("Only users with a Worker Profile can view listings.")

        linked_categories = worker_profile.categories.all()
        linked_category_ids = list(linked_categories.values_list("id", flat=True))
        linked_category_keys = {c.service_key for c in linked_categories}

        queryset = (
            JobListing.objects.filter(
                status=JobListingStatus.OPEN,
                service_category_id__in=linked_category_ids,
                service_category__is_active=True, is_direct=False,
            )
            .select_related("customer_profile", "service_category")
            .order_by("-created_at")
        )

        if category:
            category_key = str(category).strip().upper()
            if category_key not in linked_category_keys:
                raise ForbiddenDomainError("You do not offer services in this category.")
            queryset = queryset.filter(service_category__service_key=category_key)

        worker_lat = latitude if latitude is not None else worker_profile.latitude
        worker_lon = longitude if longitude is not None else worker_profile.longitude

        listings = list(queryset)

        if worker_lat is not None and worker_lon is not None:
            filtered = []
            for item in listings:
                if item.latitude is not None and item.longitude is not None:
                    dist = haversine_distance(worker_lat, worker_lon, item.latitude, item.longitude)
                    if dist is not None and dist <= radius_km:
                        item.distance_km = round(dist, 2)
                        filtered.append(item)
            return sorted(filtered, key=lambda item: item.distance_km)

        return listings

    @staticmethod
    def list_admin_job_listings(status=None, category=None):
        """
        Admin lists all listings, filterable by status and category.
        """
        queryset = (
            JobListing.objects.select_related("customer_profile", "service_category")
            .order_by("-created_at")
        )

        if status:
            status_clean = str(status).strip().upper()
            queryset = queryset.filter(status=status_clean)

        if category:
            category_clean = str(category).strip().upper()
            queryset = queryset.filter(service_category__service_key=category_clean)

        return queryset
