from django.db import transaction
from apps.profiles.models import WorkerProfile


class WorkerProfileService:
    def __init__(self, user):
        self.user = user

    def _fill_name_defaults(self, data):
        data = data.copy()
        data.setdefault("first_name", self.user.first_name)
        data.setdefault("last_name", self.user.last_name)
        return data

    @transaction.atomic
    def complete_worker_profile(self, data):
        if not self.user.role or self.user.role.role_key != "WORKER":
            raise ValueError("User's role is not 'WORKER'.")

        data = self._fill_name_defaults(data)
        categories = data.pop("categories", [])

        profile, _ = WorkerProfile.objects.update_or_create(user=self.user, defaults=data)
        profile.categories.set(categories)
        return profile

    @staticmethod
    def get_worker_profile_by_id(profile_id):
        return WorkerProfile.objects.select_related("user").prefetch_related("categories").get(id=profile_id)

    @transaction.atomic
    def update_worker_profile_by_id(self, profile_id, data):
        profile = WorkerProfile.objects.get(id=profile_id)
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to modify this profile.")

        data = data.copy()
        categories = data.pop("categories", None)
        for field, value in data.items():
            setattr(profile, field, value)
        profile.save()
        if categories is not None:
            profile.categories.set(categories)
        return profile

    def delete_worker_profile_by_id(self, profile_id):
        profile = WorkerProfile.objects.get(id=profile_id)
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to delete this profile.")
        profile.delete()

    # ADMIN
    @staticmethod
    def list_all_worker_profiles(city=None, category=None, is_verified=None):
        queryset = WorkerProfile.objects.select_related("user").prefetch_related("categories")
        if city:
            queryset = queryset.filter(city__iexact=city)
        if category:
            queryset = queryset.filter(categories__service_key=category)
        if is_verified is not None:
            queryset = queryset.filter(is_verified_worker=is_verified)
        return queryset.order_by("-created_at")
    
    @staticmethod
    def admin_update_worker_verification_by_id(profile_id,is_verified):
        profile = WorkerProfile.objects.get(id=profile_id)
        profile.is_verified_worker = is_verified
        profile.save(update_fields=["is_verified_worker","updated_at"])
        return profile
    
    @staticmethod
    def admin_delete_worker_profile_by_id(profile_id):
        WorkerProfile.objects.get(id=profile_id).delete()