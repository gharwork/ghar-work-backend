import uuid

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser

from django.db import models

from django.db.models import Q


class UserManager(BaseUserManager):
    """
    Custom manager for the GharWork User model.

    GharWork uses passwordless authentication,
    therefore normal users receive an unusable password.
    """

    def create_user(
        self,
        email=None,
        phone=None,
        **extra_fields,
    ):
        if not email and not phone:
            raise ValueError(
                "User must have either an email "
                "or phone number."
            )

        if email:
            email = self.normalize_email(
                email
            ).lower()

        user = self.model(
            email=email,
            phone=phone,
            **extra_fields,
        )

        # GharWork does not use passwords.
        user.set_unusable_password()

        user.save(
            using=self._db
        )

        return user

    def create_superuser(
        self,
        email,
        password=None,
        **extra_fields,
    ):
        """
        Superusers are mainly for Django admin.

        Normal GharWork users remain passwordless.
        """

        extra_fields.setdefault(
            "is_staff",
            True,
        )

        extra_fields.setdefault(
            "is_superuser",
            True,
        )

        extra_fields.setdefault(
            "is_active",
            True,
        )

        extra_fields.setdefault(
            "is_verified",
            True,
        )

        if extra_fields.get(
            "is_staff"
        ) is not True:
            raise ValueError(
                "Superuser must have "
                "is_staff=True."
            )

        if extra_fields.get(
            "is_superuser"
        ) is not True:
            raise ValueError(
                "Superuser must have "
                "is_superuser=True."
            )

        user = self.model(
            email=self.normalize_email(
                email
            ).lower(),
            **extra_fields,
        )

        if password:
            user.set_password(
                password
            )
        else:
            user.set_unusable_password()

        user.save(
            using=self._db
        )

        return user


class User(AbstractBaseUser):
    """
    The identity/account of a GharWork user.

    This model intentionally contains ONLY authentication
    and identity-related information.

    Profile information belongs to UserProfile later.
    Worker information belongs to WorkerProfile later.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    email = models.EmailField(
        unique=True,
        null=True,
        blank=True,
        db_index=True,
    )

    phone = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
    )

    google_id = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    is_verified = models.BooleanField(
        default=False,
    )

    is_staff = models.BooleanField(
        default=False,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    objects = UserManager()

    # Django requires a USERNAME_FIELD.
    #
    # GharWork itself does NOT authenticate using
    # email/password. Google and phone OTP are handled
    # explicitly by our authentication services.
    USERNAME_FIELD = "email"

    REQUIRED_FIELDS = []

    class Meta:
        db_table = "users"

        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(email__isnull=False)
                    | Q(phone__isnull=False)
                ),
                name=(
                    "user_must_have_email_or_phone"
                ),
            ),
        ]

    def __str__(self):
        return (
            self.email
            or self.phone
            or str(self.id)
        )


class OTPVerification(models.Model):
    """
    Temporary authentication verification record.

    This is NOT part of the User table.

    It exists to safely handle:
        - phone signup/login
        - phone linking
    """

    class Purpose(models.TextChoices):

        PHONE_AUTH = (
            "phone_auth",
            "Phone Authentication",
        )

        PHONE_LINK = (
            "phone_link",
            "Phone Linking",
        )

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    phone = models.CharField(
        max_length=20,
        db_index=True,
    )

    code_hash = models.CharField(
        max_length=128,
    )

    purpose = models.CharField(
        max_length=30,
        choices=Purpose.choices,
    )

    expires_at = models.DateTimeField()

    attempts = models.PositiveSmallIntegerField(
        default=0,
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        db_table = "otp_verifications"

        indexes = [
            models.Index(
                fields=[
                    "phone",
                    "purpose",
                    "created_at",
                ]
            ),
        ]

    def __str__(self):
        return (
            f"{self.phone} - "
            f"{self.purpose}"
        )