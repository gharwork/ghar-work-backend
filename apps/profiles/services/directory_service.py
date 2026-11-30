from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from apps.categories.models import ServiceCategory
from apps.common.exceptions import (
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
from apps.profiles.models import ContactReveal, WorkerProfile, WorkerService

SORTS = ("recommended", "nearest", "price_low", "price_high", "experience")
DAILY_CONTACT_REVEALS = 30


class DirectoryService:
    @staticmethod
    def categories():
        visible = Q(
            worker_services__is_active=True,
            worker_services__review_status=WorkerService.Review.APPROVED,
            worker_services__worker_profile__is_verified_worker=True,
            worker_services__worker_profile__user__is_active=True,
        )
        return ServiceCategory.objects.filter(is_active=True).annotate(
            worker_count=Count("worker_services", filter=visible, distinct=True)
        )

    @staticmethod
    def search(params):
        sort = params.get("sort") or "recommended"
        if sort not in SORTS:
            raise ValidationDomainError(f"sort must be one of: {', '.join(SORTS)}.")
        queryset = WorkerService.objects.select_related("category", "worker_profile").filter(
            is_active=True,
            category__is_active=True, review_status=WorkerService.Review.APPROVED,
            worker_profile__is_verified_worker=True,
            worker_profile__user__is_active=True,
        )
        if params.get("category"):
            queryset = queryset.filter(category_filter(params["category"]))
        if params.get("city"):
            queryset = queryset.filter(worker_profile__city__iexact=str(params["city"]).strip())
        if str(params.get("verified", "")).lower() == "true":
            queryset = queryset.filter(worker_profile__is_verified_worker=True)
        low = parse_decimal(params.get("min_price"), "min_price")
        high = parse_decimal(params.get("max_price"), "max_price")
        if low is not None and high is not None and low > high:
            raise ValidationDomainError("min_price cannot be more than max_price.")
        if low is not None:
            queryset = queryset.filter(price__gte=low)
        if high is not None:
            queryset = queryset.filter(price__lte=high)
        search = str(params.get("search") or "").strip()
        if search:
            queryset = queryset.filter(
                Q(worker_profile__first_name__icontains=search)
                | Q(worker_profile__last_name__icontains=search)
                | Q(description__icontains=search)
            )

        origin = parse_coordinates(params.get("latitude"), params.get("longitude"))
        radius = parse_radius(params.get("radius_km")) if origin else None
        services = []
        for service in queryset:
            worker = service.worker_profile
            distance = (
                haversine_distance(*origin, worker.latitude, worker.longitude) if origin else None
            )
            if radius is not None and (distance is None or distance > radius):
                continue
            service.distance_km = None if distance is None else round(distance, 1)
            services.append(service)
        return sorted(services, key=_ordering(sort))

    @staticmethod
    def public_profile(profile_id):
        profile = (
            WorkerProfile.objects.select_related("user")
            .filter(pk=profile_id, user__is_active=True, is_verified_worker=True)
            .first()
        )
        if profile is None:
            raise NotFoundDomainError("Worker profile not found.")
        profile.active_services = list(
            profile.services.select_related("category").filter(
                is_active=True, category__is_active=True, review_status=WorkerService.Review.APPROVED
            )
        )
        return profile

    @staticmethod
    def phone_available(profile):
        return bool(profile.show_phone and profile.user.phone)

    @classmethod
    def reveal_contact(cls, customer_user, profile_id):
        profile = cls.public_profile(profile_id)
        if not cls.phone_available(profile):
            raise NotFoundDomainError("This worker prefers to be contacted in chat.")
        since = timezone.now() - timedelta(days=1)
        recent = ContactReveal.objects.filter(customer=customer_user, created_at__gte=since)
        if not recent.filter(worker_profile=profile).exists():
            if recent.values("worker_profile").distinct().count() >= DAILY_CONTACT_REVEALS:
                raise ValidationDomainError(
                    "You have viewed many phone numbers today. Please use chat or try again tomorrow."
                )
            ContactReveal.objects.create(worker_profile=profile, customer=customer_user)
        return profile.user.phone


def _ordering(sort):
    far = float("inf")

    def distance(service):
        return far if service.distance_km is None else service.distance_km

    def worker(service):
        return service.worker_profile

    orderings = {
        "nearest": lambda s: (distance(s), -worker(s).jobs_completed),
        "price_low": lambda s: (s.price, distance(s)),
        "price_high": lambda s: (-s.price, distance(s)),
        "experience": lambda s: (-s.years_experience, distance(s)),
        "recommended": lambda s: (
            not worker(s).is_best_worker,
            not worker(s).is_verified_worker,
            distance(s),
            -worker(s).jobs_completed,
            s.price,
        ),
    }
    return orderings[sort]
