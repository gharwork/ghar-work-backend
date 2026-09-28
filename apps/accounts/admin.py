from django.contrib import admin

from .models import (
    OTPVerification,
    User,
)


@admin.register(User)
class UserAdmin(
    admin.ModelAdmin
):

    list_display = (
        "id",
        "email",
        "phone",
        "google_id",
        "is_verified",
        "is_active",
        "created_at",
    )

    list_filter = (
        "is_verified",
        "is_active",
    )

    search_fields = (
        "email",
        "phone",
        "google_id",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )


@admin.register(OTPVerification)
class OTPVerificationAdmin(
    admin.ModelAdmin
):

    list_display = (
        "id",
        "phone",
        "purpose",
        "expires_at",
        "attempts",
        "verified_at",
        "created_at",
    )

    list_filter = (
        "purpose",
        "verified_at",
    )

    search_fields = (
        "phone",
    )

    readonly_fields = (
        "id",
        "code_hash",
        "created_at",
    )