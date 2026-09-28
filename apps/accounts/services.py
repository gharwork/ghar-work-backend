import secrets

from datetime import timedelta

from django.contrib.auth.hashers import (
    check_password,
    make_password,
)

from django.db import transaction

from django.utils import timezone

from rest_framework_simplejwt.tokens import (
    RefreshToken,
)

from .models import (
    OTPVerification,
    User,
)


# OTP CONFIGURATION

OTP_LENGTH = 6

OTP_EXPIRY_MINUTES = 5

MAX_OTP_ATTEMPTS = 5


# JWT

def create_tokens_for_user(user):
    """
    Generate access and refresh JWT tokens.
    """

    refresh = RefreshToken.for_user(
        user
    )

    return {
        "access": str(
            refresh.access_token
        ),

        "refresh": str(
            refresh
        ),
    }


# OTP GENERATION

def generate_otp():
    """
    Generate a cryptographically secure
    six-digit OTP.
    """

    return "".join(
        str(
            secrets.randbelow(10)
        )
        for _ in range(OTP_LENGTH)
    )


# OTP CREATION

def invalidate_previous_otps(
    phone,
    purpose,
):
    """
    Expire all previous unused OTPs for the
    same phone and purpose.
    """

    OTPVerification.objects.filter(
        phone=phone,
        purpose=purpose,
        verified_at__isnull=True,
    ).update(
        expires_at=timezone.now()
    )


def create_otp(
    phone,
    purpose,
):
    """
    Create and securely hash an OTP.

    Returns:
        otp object
        plaintext code

    The plaintext code is ONLY intended for
    the delivery service.
    """

    invalidate_previous_otps(
        phone,
        purpose,
    )

    code = generate_otp()

    otp = OTPVerification.objects.create(
        phone=phone,

        code_hash=make_password(
            code
        ),

        purpose=purpose,

        expires_at=(
            timezone.now()
            + timedelta(
                minutes=OTP_EXPIRY_MINUTES
            )
        ),
    )

    return otp, code


# OTP VERIFICATION

def verify_otp(
    otp,
    code,
):
    """
    Verify an OTP.

    Returns:

        (True, None)

    or:

        (False, error_message)
    """

    if otp.verified_at:

        return (
            False,
            "OTP has already been used.",
        )

    if (
        otp.expires_at
        <= timezone.now()
    ):

        return (
            False,
            "OTP has expired.",
        )

    if (
        otp.attempts
        >= MAX_OTP_ATTEMPTS
    ):

        return (
            False,
            "Maximum OTP attempts exceeded.",
        )

    otp.attempts += 1

    valid = check_password(
        code,
        otp.code_hash,
    )

    if valid:

        otp.verified_at = (
            timezone.now()
        )

    otp.save(
        update_fields=[
            "attempts",
            "verified_at",
        ]
    )

    if not valid:

        return (
            False,
            "Invalid OTP.",
        )

    return (
        True,
        None,
    )


# PHONE AUTHENTICATION

@transaction.atomic
def authenticate_phone(phone):
    """
    Authenticate a phone number.

    Existing phone:
        Login existing User.

    New phone:
        Create a new User and login.

    Returns:
        user
        is_new_user
    """

    user = (
        User.objects
        .select_for_update()
        .filter(
            phone=phone
        )
        .first()
    )

    # Existing account

    if user:

        if not user.is_active:

            raise ValueError(
                "This account is inactive."
            )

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

    return (
        user,
        True,
    )


# PHONE LINKING

@transaction.atomic
def link_phone(
    user,
    phone,
):
    """
    Link a verified phone number to an existing User.

    A phone number can belong to only one User.

    The phone number is NEVER transferred from
    another account.
    """

    existing_user = (
        User.objects
        .select_for_update()
        .filter(
            phone=phone
        )
        .first()
    )

    # Phone belongs to another user.
    if existing_user:

        if (
            existing_user.id
            == user.id
        ):

            raise ValueError(
                "This phone number is already "
                "linked to your account."
            )

        raise ValueError(
            "This phone number is already "
            "associated with another account."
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