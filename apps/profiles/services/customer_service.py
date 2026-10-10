from django.db import transaction
from apps.profiles.models import CustomerProfile


class CustomerProfileService:
    def __init__(self, user):
        self.user = user

    def _fill_name_defaults(self, data):
        data = data.copy()
        data.setdefault("first_name", self.user.first_name)
        data.setdefault("last_name", self.user.last_name)
        return data

    @transaction.atomic
    def complete_customer_profile(self, data):
        if not self.user.role or self.user.role.role_key != "CUSTOMER":
            raise ValueError("User's role is not 'CUSTOMER'.")

        data = self._fill_name_defaults(data)
        profile, _ = CustomerProfile.objects.update_or_create(user=self.user, defaults=data)
        return profile

    @staticmethod
    def get_customer_profile_by_id(profile_id):
        return CustomerProfile.objects.select_related("user").get(id=profile_id)

    @transaction.atomic
    def update_customer_profile_by_id(self, profile_id, data):
        profile = CustomerProfile.objects.get(id=profile_id)
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to modify this profile.")
        for field, value in data.items():
            setattr(profile, field, value)
        profile.save()
        return profile

    def delete_customer_profile_by_id(self, profile_id):
        profile = CustomerProfile.objects.get(id=profile_id)
        if profile.user_id != self.user.id:
            raise PermissionError("You do not have permission to delete this profile.")
        profile.delete()

    @staticmethod
    def list_all_customer_profiles(city=None):
        queryset = CustomerProfile.objects.select_related("user")
        if city:
            queryset = queryset.filter(city__iexact=city)
        return queryset.order_by("-created_at")
    
    @staticmethod
    def admin_delete_customer_profile_by_id(profile_id):
        CustomerProfile.objects.get(id=profile_id).delete()