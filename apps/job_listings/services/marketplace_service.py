from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.common.constants import JobListingStatus
from apps.common.exceptions import (
    ConflictDomainError,
    ForbiddenDomainError,
    NotFoundDomainError,
    ValidationDomainError,
)
from apps.common.utils.filters import (
    category_filter,
    parse_coordinates,
    parse_decimal,
    parse_radius,
)
from apps.common.utils.geo import haversine_distance
from apps.job_listings.models import JobListing
from apps.job_listings.services.listing_service import JobListingService
from apps.profiles.models import WorkerProfile

JOB_LISTING_TTL_DAYS = 14
SORTS = ("newest", "nearest", "budget_high")


def expires_at(listing):
    return listing.updated_at + timedelta(days=JOB_LISTING_TTL_DAYS)


def is_expired(listing):
    return listing.status == JobListingStatus.OPEN and expires_at(listing) <= timezone.now()


def _farthest_last(listing):
    return float("inf") if listing.distance_km is None else listing.distance_km


class JobMarketService:
    @staticmethod
    def _worker(worker_user):
        profile = WorkerProfile.objects.filter(user=worker_user).first()
        if profile is None:
            raise ForbiddenDomainError("Complete your worker profile to browse customer jobs.")
        return profile

    @staticmethod
    def open_listings():
        fresh_since = timezone.now() - timedelta(days=JOB_LISTING_TTL_DAYS)
        return JobListing.objects.select_related("customer_profile", "service_category").filter(
            status=JobListingStatus.OPEN,
            is_direct=False, service_category__is_active=True,
            updated_at__gt=fresh_since,
            customer_profile__user__is_active=True,
        )

    @classmethod
    def _filtered(cls, worker, params):
        queryset = cls.open_listings().filter(service_category__in=worker.categories.all())
        if params.get("category"):
            queryset = queryset.filter(category_filter(params["category"], "service_category"))
        if str(params.get("mine", "")).lower() == "true":
            queryset = queryset.filter(service_category__in=worker.categories.all())
        city = str(params.get("city") or "").strip()
        if city:
            queryset = queryset.filter(
                Q(formatted_address__icontains=city) | Q(customer_profile__city__iexact=city)
            )
        low = parse_decimal(params.get("min_budget"), "min_budget")
        if low is not None:
            queryset = queryset.filter(budget__gte=low)
        search = str(params.get("search") or "").strip()
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )
        return queryset.order_by("-created_at")

    @classmethod
    def search(cls, worker_user, params):
        worker = cls._worker(worker_user)
        sort = params.get("sort") or "newest"
        if sort not in SORTS:
            raise ValidationDomainError(f"sort must be one of: {', '.join(SORTS)}.")
        origin = parse_coordinates(params.get("latitude"), params.get("longitude"))
        if origin is None and worker.latitude is not None and worker.longitude is not None:
            origin = (worker.latitude, worker.longitude)
        radius = parse_radius(params.get("radius_km")) if origin else None
        listings = []
        for listing in cls._filtered(worker, params):
            distance = (
                haversine_distance(*origin, listing.latitude, listing.longitude) if origin else None
            )
            if radius is not None and (distance is None or distance > radius):
                continue
            listing.distance_km = None if distance is None else round(distance, 1)
            listings.append(listing)
        if sort == "nearest":
            listings.sort(key=_farthest_last)
        elif sort == "budget_high":
            listings.sort(key=lambda item: -(item.budget or 0))
        return listings

    @classmethod
    def detail(cls, worker_user, listing_id):
        worker = cls._worker(worker_user)
        listing = cls.open_listings().filter(pk=listing_id, service_category__in=worker.categories.all()).first()
        if listing is None:
            raise NotFoundDomainError("This job is no longer open.")
        distance = haversine_distance(
            worker.latitude, worker.longitude, listing.latitude, listing.longitude
        )
        listing.distance_km = None if distance is None else round(distance, 1)
        return listing

    @classmethod
    def new_count(cls, worker_user, since):
        worker = cls._worker(worker_user)
        queryset = cls.open_listings().filter(service_category__in=worker.categories.all())
        if since:
            try:
                moment = parse_datetime(str(since))
            except ValueError:
                moment = None
            if moment is None:
                raise ValidationDomainError("since must be an ISO date and time.")
            if timezone.is_naive(moment):
                moment = timezone.make_aware(moment)
            queryset = queryset.filter(updated_at__gt=moment)
        return queryset.count()

    @staticmethod
    @transaction.atomic
    def renew(customer_user, listing_id):
        listing = (
            JobListing.objects.select_related("customer_profile", "service_category")
            .filter(pk=listing_id, customer_profile__user=customer_user)
            .first()
        )
        if listing is None:
            raise NotFoundDomainError("Job listing not found.")
        JobListingService.require_posting_access(customer_user)
        if listing.status != JobListingStatus.OPEN:
            raise ConflictDomainError("Only open jobs can be renewed.")
        listing.save(update_fields=["updated_at"])
        return listing
