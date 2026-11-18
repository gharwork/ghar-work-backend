import re
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import (
    AuthenticationDomainError,
    ForbiddenDomainError,
    ValidationDomainError,
)
from ..models import AdminCredential
from .audit_service import is_admin

MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
PASSWORD_MIN_LENGTH = 8
USERNAME_PATTERN = re.compile(r"^[a-z0-9_.-]{3,150}$")
INVALID_CREDENTIALS = "Incorrect username or password."


def normalize_username(value):
    return str(value or "").strip().lower()


class AdminAuthService:
    @staticmethod
    def set_credentials(user, username, password):
        username = normalize_username(username)
        if not USERNAME_PATTERN.match(username):
            raise ValidationDomainError(
                "Username must be 3-150 characters: letters, numbers, dot, dash or underscore."
            )
        if len(password or "") < PASSWORD_MIN_LENGTH:
            raise ValidationDomainError(
                f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
            )
        if AdminCredential.objects.filter(username=username).exclude(user=user).exists():
            raise ValidationDomainError("This username is already in use.")
        credential, _ = AdminCredential.objects.update_or_create(
            user=user,
            defaults={
                "username": username,
                "password": make_password(password),
                "failed_attempts": 0,
                "locked_until": None,
            },
        )
        return credential

    @staticmethod
    @transaction.atomic
    def _attempt(username, password):
        credential = (
            AdminCredential.objects.select_for_update(of=("self",))
            .select_related("user__role")
            .filter(username=normalize_username(username))
            .first()
        )
        if credential is None:
            make_password(password)
            return None, AuthenticationDomainError(INVALID_CREDENTIALS)
        now = timezone.now()
        if credential.locked_until and credential.locked_until > now:
            minutes = max(1, round((credential.locked_until - now).total_seconds() / 60))
            return None, ForbiddenDomainError(
                f"Too many failed attempts. Try again in {minutes} minute(s)."
            )
        user = credential.user
        allowed = check_password(password, credential.password) and user.is_active and is_admin(user)
        if allowed:
            credential.failed_attempts, credential.locked_until = 0, None
            credential.last_login_at = now
            credential.save(update_fields=["failed_attempts", "locked_until", "last_login_at", "updated_at"])
            return user, None
        credential.failed_attempts += 1
        if credential.failed_attempts >= MAX_FAILED_ATTEMPTS:
            credential.failed_attempts = 0
            credential.locked_until = now + timedelta(minutes=LOCK_MINUTES)
        credential.save(update_fields=["failed_attempts", "locked_until", "updated_at"])
        return None, AuthenticationDomainError(INVALID_CREDENTIALS)

    @classmethod
    def authenticate(cls, username, password):
        user, error = cls._attempt(username, password)
        if error:
            raise error
        return user
