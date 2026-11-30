from django.utils import timezone

from apps.common.exceptions import ValidationDomainError
from apps.roles.models import Role


def signup_role(value):
    if value not in ("CUSTOMER", "WORKER"):
        raise ValidationDomainError("Choose Customer or Worker to create an account.")
    try:
        return Role.objects.get(role_key=value, is_active=True)
    except Role.DoesNotExist:
        raise ValidationDomainError("That account type is currently unavailable.")


class RoleService:
    def __init__(self, user):
        self.user = user

    def set_user_role(self, role):
        # Only one simultaneous onboarding request may claim an unset role.
        updated = type(self.user).objects.filter(pk=self.user.pk, role__isnull=True).update(
            role=role, updated_at=timezone.now()
        )
        self.user.refresh_from_db()
        if not updated:
            raise ValidationDomainError(f"Role is already set to '{self.user.role.role_key}'.")
        return self.user
