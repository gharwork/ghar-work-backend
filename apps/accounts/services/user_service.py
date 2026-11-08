from django.contrib.auth import get_user_model
from django.db.models import Q
from django.db import transaction
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

User = get_user_model()

class UserService:
    def __init__(self, user):
        self.user = user

    @staticmethod
    def list_all_users(role_key=None, is_active=None, search=None):
        queryset = User.objects.select_related("role", "customer_profile", "worker_profile")

        if role_key:
            role_key = str(role_key).strip().upper()
            queryset = queryset.filter(role__role_key=role_key)
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)
        if search:
            queryset = queryset.filter(
                Q(email__icontains=search)
                | Q(phone__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )

        return queryset.order_by("-created_at")

    @transaction.atomic
    def update_user_active_status_by_id(self, user_id, is_active):
        if user_id == self.user.id and not is_active:
            raise PermissionError("You cannot deactivate your own account.")

        user = User.objects.get(id=user_id)
        user.is_active = is_active
        user.save(update_fields=["is_active", "updated_at"])

        if not is_active:
            for token in OutstandingToken.objects.filter(user=user):
                BlacklistedToken.objects.get_or_create(token=token)

        return user
