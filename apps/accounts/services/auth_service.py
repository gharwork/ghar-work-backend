from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import (
    RefreshToken,
)
from ..models import User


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
    def authenticate_phone(self, phone):
        user = User.objects.select_for_update().filter(phone=phone).first()

        # Existing account
        if user:
            if not user.is_active:
                raise ValueError("This account is inactive.")

            user.is_verified = True
            user.save(
                update_fields=[
                    "is_verified",
                    "updated_at",
                ]
            )
            return (
                user,
                False,
            )

        # New account
        user = User.objects.create(
            phone=phone,
            is_active=True,
            is_verified=True,
        )
        user.set_unusable_password()

        return (
            user,
            True,
        )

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
