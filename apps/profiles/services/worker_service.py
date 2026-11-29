from django.db import transaction
from django.db.models import Q
from apps.common.constants import RoleEnum
from apps.common.exceptions import ForbiddenDomainError, NotFoundDomainError, ValidationDomainError
from apps.common.utils.geo import haversine_distance
from apps.profiles.models import WorkerProfile
from apps.profiles.services.catalog_service import seed_services_from_profile


class WorkerProfileService:
    def __init__(self, user):
        self.user = user

    def _fill_name_defaults(self, data):
        data = data.copy()
        first_name = data.get("first_name") or getattr(self.user, "first_name", None)
        last_name = data.get("last_name") or getattr(self.user, "last_name", None)

        errors = {}
        if not first_name or not str(first_name).strip():
            errors["first_name"] = ["First name is required."]
        if not last_name or not str(last_name).strip():
            errors["last_name"] = ["Last name is required."]

        if errors:
            raise ValidationDomainError("First name and last name are required.", errors=errors)

        data["first_name"] = str(first_name).strip()
        data["last_name"] = str(last_name).strip()
        return data

    @transaction.atomic
    def complete_worker_profile(self, data):
        if not self.user.role or self.user.role.role_key != RoleEnum.WORKER:
            raise ValidationDomainError("User's role is not 'WORKER'.")

        data = self._fill_name_defaults(data)
        categories = data.pop("categories", None)

        profile, _ = WorkerProfile.objects.update_or_create(user=self.user, defaults=data)
        if categories is not None:
            profile.categories.set(categories)
        seed_services_from_profile(profile)
        return profile

    def get_worker_profile(self, profile_id, lock=False):
        try:
            queryset = WorkerProfile.objects.select_for_update() if lock else WorkerProfile.objects
            profile = (
                queryset.select_related("user")
                .prefetch_related("categories")
                .get(id=profile_id)
            )
        except WorkerProfile.DoesNotExist:
            raise NotFoundDomainError("Worker profile not found.")

        is_admin = bool(
            self.user
            and self.user.is_authenticated
            and self.user.role
            and self.user.role.role_key == RoleEnum.ADMIN
        )
        is_owner = bool(
            self.user
            and self.user.is_authenticated
            and profile.user_id == self.user.id
        )

        if not (is_admin or is_owner):
            # A non-owner, non-admin gets 404, so existence is not revealed
            raise NotFoundDomainError("Worker profile not found.")
        return profile

    @staticmethod
    def get_worker_profile_by_id(profile_id):
        try:
            return (
                WorkerProfile.objects.select_related("user")
                .prefetch_related("categories")
                .get(id=profile_id)
            )
        except WorkerProfile.DoesNotExist:
            raise NotFoundDomainError("Worker profile not found.")

    @staticmethod
    def get_public_or_full_worker_profile(caller_user, profile_id):
        try:
            profile = (
                WorkerProfile.objects.select_related("user")
                .prefetch_related("categories")
                .get(id=profile_id)
            )
        except WorkerProfile.DoesNotExist:
            raise NotFoundDomainError("Worker profile not found.")

        is_admin = bool(
            caller_user
            and caller_user.is_authenticated
            and caller_user.role
            and caller_user.role.role_key == RoleEnum.ADMIN
        )
        is_owner = bool(
            caller_user
            and caller_user.is_authenticated
            and profile.user_id == caller_user.id
        )

        if is_admin or is_owner:
            return profile, True  # Full view

        if not profile.is_verified_worker:
            raise NotFoundDomainError("Worker profile not found.")
        return profile, False  # Public view

    @transaction.atomic
    def update_worker_profile_by_id(self, profile_id, data):
        profile = self.get_worker_profile(profile_id, lock=True)

        data = data.copy()
        categories = data.pop("categories", None)
        if "is_verified_worker" in data:
            data["verification_declined"] = not data["is_verified_worker"]
        for field, value in data.items():
            setattr(profile, field, value)
        profile.save()
        if categories is not None:
            profile.categories.set(categories)
        if data.get("is_verified_worker"):
            seed_services_from_profile(profile)
        return profile

    def delete_worker_profile_by_id(self, profile_id):
        profile = self.get_worker_profile(profile_id)
        profile.delete()

    # ADMIN
    @staticmethod
    def list_all_worker_profiles(service_category=None, is_verified=None):
        queryset = WorkerProfile.objects.select_related("user").prefetch_related("categories")
        if service_category:
            service_category = str(service_category).strip().upper()
            queryset = queryset.filter(categories__service_key=service_category)
        if is_verified is not None:
            queryset = queryset.filter(is_verified_worker=is_verified)
        return queryset.order_by("-created_at")

    @staticmethod
    @transaction.atomic
    def admin_update_worker_verification_by_id(profile_id, is_verified):
        try:
            profile = WorkerProfile.objects.select_for_update().get(id=profile_id)
        except WorkerProfile.DoesNotExist:
            raise NotFoundDomainError("Worker profile not found.")
        profile.is_verified_worker = is_verified
        profile.verification_declined = not is_verified
        profile.save(update_fields=["is_verified_worker", "verification_declined", "updated_at"])
        if is_verified:
            seed_services_from_profile(profile)
        return profile

    @staticmethod
    def admin_delete_worker_profile_by_id(profile_id):
        try:
            WorkerProfile.objects.get(id=profile_id).delete()
        except WorkerProfile.DoesNotExist:
            raise NotFoundDomainError("Worker profile not found.")

    # NEARBY WORKERS SEARCH
    @staticmethod
    def find_nearby_workers(latitude, longitude, category=None, radius_km=5.0):
        queryset = (
            WorkerProfile.objects.filter(
                is_verified_worker=True,
                latitude__isnull=False,
                longitude__isnull=False,
            )
            .select_related("user")
            .prefetch_related("categories")
            .distinct()
        )

        if category:
            cat_str = str(category).strip()
            if cat_str.isdigit():
                queryset = queryset.filter(
                    Q(categories__id=int(cat_str)) | Q(categories__service_key=cat_str.upper())
                )
            else:
                queryset = queryset.filter(categories__service_key=cat_str.upper())

        workers = list(queryset)
        nearby = []
        for worker in workers:
            dist = haversine_distance(latitude, longitude, worker.latitude, worker.longitude)
            if dist is not None and dist <= radius_km:
                worker.distance_km = round(dist, 2)
                nearby.append(worker)

        nearby.sort(key=lambda w: w.distance_km)
        return nearby
