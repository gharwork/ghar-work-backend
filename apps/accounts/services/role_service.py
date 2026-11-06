from django.utils import timezone

from apps.common.exceptions import ValidationDomainError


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
