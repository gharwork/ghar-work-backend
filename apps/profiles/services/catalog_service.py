from django.db import IntegrityError, transaction
from django.db.models import Min

from apps.common.exceptions import (
    ConflictDomainError,
    ForbiddenDomainError,
    NotFoundDomainError,
    ValidationDomainError,
)
from apps.profiles.models import WorkerProfile, WorkerService

MAX_SERVICES_PER_WORKER = 12
EDITABLE_FIELDS = ("price", "description", "years_experience", "is_active")


class WorkerCatalogService:
    def __init__(self, user):
        self.user = user

    def _profile(self, lock=False):
        queryset = WorkerProfile.objects.all()
        if lock:
            queryset = queryset.select_for_update()
        profile = queryset.filter(user=self.user).first()
        if profile is None:
            raise ForbiddenDomainError("Complete your worker profile before adding services.")
        return profile

    def _service(self, profile, service_id):
        service = (
            WorkerService.objects.select_related("category")
            .filter(pk=service_id, worker_profile=profile)
            .first()
        )
        if service is None:
            raise NotFoundDomainError("Service not found.")
        return service

    def list_services(self):
        return WorkerService.objects.select_related("category").filter(
            worker_profile=self._profile()
        )

    @transaction.atomic
    def create_service(self, data):
        profile = self._profile(lock=True)
        if not profile.is_verified_worker:
            raise ForbiddenDomainError("Admin approval is required before posting services.")
        if profile.services.count() >= MAX_SERVICES_PER_WORKER:
            raise ValidationDomainError(
                f"You can offer at most {MAX_SERVICES_PER_WORKER} services."
            )
        if profile.services.filter(category=data["category"]).exists():
            raise ConflictDomainError("You already offer a service in this category.")
        try:
            with transaction.atomic():
                service = WorkerService.objects.create(worker_profile=profile, **data)
        except IntegrityError:
            raise ConflictDomainError("You already offer a service in this category.") from None
        sync_profile_summary(profile)
        return service

    @transaction.atomic
    def update_service(self, service_id, data):
        profile = self._profile(lock=True)
        service = self._service(profile, service_id)
        if not profile.is_verified_worker and data != {"is_active": False}:
            raise ForbiddenDomainError("Admin approval is required before editing or publishing services.")
        changed = [field for field in EDITABLE_FIELDS if field in data and getattr(service, field) != data[field]]
        for field in changed:
            setattr(service, field, data[field])
        if any(field != "is_active" for field in changed):
            service.review_status = WorkerService.Review.PENDING
            changed.append("review_status")
        if changed:
            service.save(update_fields=[*changed, "updated_at"])
            sync_profile_summary(profile)
            if changed == ["is_active"] and service.is_active and service.review_status == WorkerService.Review.APPROVED:
                from apps.job_listings.services.alerts import publish_service_alerts
                transaction.on_commit(lambda: publish_service_alerts(service.pk), robust=True)
        return service

    @transaction.atomic
    def delete_service(self, service_id):
        profile = self._profile(lock=True)
        self._service(profile, service_id).delete()
        sync_profile_summary(profile)


def sync_profile_summary(profile):
    active = profile.services.filter(is_active=True)
    profile.categories.set(active.values_list("category_id", flat=True))
    lowest = active.aggregate(lowest=Min("price"))["lowest"]
    if lowest is not None and profile.starting_price != lowest:
        profile.starting_price = lowest
        profile.save(update_fields=["starting_price", "updated_at"])


def seed_services_from_profile(profile):
    if not profile.is_verified_worker or profile.starting_price is None:
        return
    offered = set(profile.services.values_list("category_id", flat=True))
    missing = [
        WorkerService(
            worker_profile=profile,
            category_id=category_id,
            price=profile.starting_price,
            years_experience=profile.years_experience,
        )
        for category_id in profile.categories.values_list("id", flat=True)
        if category_id not in offered
    ]
    WorkerService.objects.bulk_create(missing[: MAX_SERVICES_PER_WORKER - len(offered)])
