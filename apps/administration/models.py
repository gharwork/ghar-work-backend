from django.conf import settings
from django.db import models


class AuditAction(models.TextChoices):
    POSTING_ACCESS_CHANGED = "POSTING_ACCESS_CHANGED", "Job posting permission changed"
    THEME_UPDATED = "THEME_UPDATED", "Site colors updated"
    USER_ACTIVATED = "USER_ACTIVATED", "User activated"
    USER_DEACTIVATED = "USER_DEACTIVATED", "User deactivated"
    WORKER_VERIFIED = "WORKER_VERIFIED", "Worker verified"
    WORKER_UNVERIFIED = "WORKER_UNVERIFIED", "Worker verification removed"
    PROFILE_UPDATED = "PROFILE_UPDATED", "Profile updated"
    PROFILE_DELETED = "PROFILE_DELETED", "Profile deleted"
    CATEGORY_CREATED = "CATEGORY_CREATED", "Category created"
    CATEGORY_UPDATED = "CATEGORY_UPDATED", "Category updated"
    LISTING_REVIEWED = "LISTING_REVIEWED", "Listing reviewed"
    JOB_CANCELLED = "JOB_CANCELLED", "Job listing cancelled"
    CANCEL_REQUEST_APPROVED = "CANCEL_REQUEST_APPROVED", "Cancel request approved"
    CANCEL_REQUEST_REJECTED = "CANCEL_REQUEST_REJECTED", "Cancel request rejected"


class AuditTarget(models.TextChoices):
    SITE_THEME = "SITE_THEME", "Site colors"
    USER = "USER", "User"
    WORKER_PROFILE = "WORKER_PROFILE", "Worker profile"
    CUSTOMER_PROFILE = "CUSTOMER_PROFILE", "Customer profile"
    CATEGORY = "CATEGORY", "Service category"
    WORKER_SERVICE = "WORKER_SERVICE", "Worker service"
    JOB_LISTING = "JOB_LISTING", "Job listing"
    BOOKING = "BOOKING", "Booking"


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="admin_audit_logs",
    )
    actor_label = models.CharField(max_length=255)
    action = models.CharField(max_length=40, choices=AuditAction.choices)
    target_type = models.CharField(max_length=40, choices=AuditTarget.choices)
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    target_label = models.CharField(max_length=255, blank=True)
    note = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "admin_audit_log"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["action", "created_at"]),
            models.Index(fields=["target_type", "target_id"]),
        ]

    def __str__(self):
        return f"{self.actor_label} {self.action} {self.target_type}#{self.target_id}"


class AdminCredential(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_credential",
    )
    username = models.CharField(max_length=150, unique=True)
    password = models.CharField(max_length=128)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "admin_credential"

    def __str__(self):
        return self.username


class SiteTheme(models.Model):
    appearance = models.JSONField(default=dict, blank=True)
    light_accent = models.CharField(max_length=7, default="#6821f7")
    dark_accent = models.CharField(max_length=7, default="#c6a5ff")
