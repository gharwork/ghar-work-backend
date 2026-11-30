from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import (
    RefreshToken,
)
from ..models import User
from .role_service import signup_role


class AuthService:
    def __init__(self):
        pass

    # JWT
    def create_tokens_for_user(self, user):
        refresh = RefreshToken.for_user(user)
        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }

    # PHONE AUTHENTICATION
    @transaction.atomic
    def authenticate_phone(self, phone, role_key=None):
        user = User.objects.select_for_update().filter(phone=phone).first()
        if user is None:
            user, created = User.objects.get_or_create(
                phone=phone, defaults={"role": signup_role(role_key), "is_active": True, "is_verified": True},
            )
            if created:
                user.set_unusable_password()
                user.save(update_fields=["password"])
                return user, True

        # Existing account
        if not user.is_active:
            raise ValueError("This account is inactive.")
        user.is_verified = True
        user.save(update_fields=["is_verified", "updated_at"])
        return user, False

    # PHONE LINKING
    @transaction.atomic
    def link_phone(
        self,
        user,
        phone,
    ):
        existing_user = User.objects.select_for_update().filter(phone=phone).first()

        # Phone belongs to another user.
        if existing_user:
            if existing_user.id == user.id:
                raise ValueError(
                    "This phone number is already " "linked to your account."
                )
            raise ValueError(
                "This phone number is already " "associated with another account."
            )

        user.phone = phone
        user.is_verified = True

        user.save(
            update_fields=[
                "phone",
                "is_verified",
                "updated_at",
            ]
        )

        return user
