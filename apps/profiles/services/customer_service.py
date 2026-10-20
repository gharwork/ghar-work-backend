from django.db import transaction
from apps.common.constants import RoleEnum
from apps.common.exceptions import ForbiddenDomainError, NotFoundDomainError, ValidationDomainError
from apps.profiles.models import CustomerProfile


class CustomerProfileService:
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
    def complete_customer_profile(self, data):
        if not self.user.role or self.user.role.role_key != RoleEnum.CUSTOMER:
            raise ValidationDomainError("User's role is not 'CUSTOMER'.")

        data = self._fill_name_defaults(data)
        profile, _ = CustomerProfile.objects.update_or_create(user=self.user, defaults=data)
        return profile

    def get_customer_profile(self, profile_id):
        try:
            profile = CustomerProfile.objects.select_related("user").get(id=profile_id)
        except CustomerProfile.DoesNotExist:
            raise NotFoundDomainError("Customer profile not found.")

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
            raise NotFoundDomainError("Customer profile not found.")
        return profile

    @staticmethod
    def get_customer_profile_by_id(profile_id):
        try:
            return CustomerProfile.objects.select_related("user").get(id=profile_id)
        except CustomerProfile.DoesNotExist:
            raise NotFoundDomainError("Customer profile not found.")

    @transaction.atomic
    def update_customer_profile_by_id(self, profile_id, data):
        profile = self.get_customer_profile(profile_id)
        for field, value in data.items():
            setattr(profile, field, value)
        profile.save()
        return profile

    def delete_customer_profile_by_id(self, profile_id):
        profile = self.get_customer_profile(profile_id)
        profile.delete()

    @staticmethod
    def list_all_customer_profiles():
        return CustomerProfile.objects.select_related("user").order_by("-created_at")

    @staticmethod
    def admin_delete_customer_profile_by_id(profile_id):
        try:
            CustomerProfile.objects.get(id=profile_id).delete()
        except CustomerProfile.DoesNotExist:
            raise NotFoundDomainError("Customer profile not found.")