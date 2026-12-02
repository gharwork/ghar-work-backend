from django.db import models
from django.conf import settings

from apps.categories.models import ServiceCategory
from apps.common.constants import JobListingStatus, JobSubmissionStatus
from apps.profiles.models import CustomerProfile, WorkerProfile


class JobListing(models.Model):
    customer_profile = models.ForeignKey(
        CustomerProfile,
        on_delete=models.PROTECT,
        related_name="job_listings",
    )
    service_category = models.ForeignKey(
        ServiceCategory,
        on_delete=models.PROTECT,
        related_name="job_listings",
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    budget = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    formatted_address = models.CharField(max_length=500)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    place_id = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(
        max_length=30,
        choices=JobListingStatus.choices,
        default=JobListingStatus.PENDING_REVIEW,
    )
    is_direct = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "job_listing"
        indexes = [
            models.Index(fields=["service_category", "status"]),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.status})"


class JobAlert(models.Model):
    job = models.ForeignKey(JobListing, on_delete=models.CASCADE, related_name="alerts")
    worker = models.ForeignKey(WorkerProfile, null=True, on_delete=models.CASCADE, related_name="job_alerts")
    service = models.ForeignKey("profiles.WorkerService", null=True, on_delete=models.CASCADE, related_name="+")
    distance_km = models.FloatField()
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["worker", "job"], name="one_job_alert_per_worker"),
            models.UniqueConstraint(fields=["service", "job"], name="one_service_alert_per_job"),
            models.CheckConstraint(condition=(
                models.Q(worker__isnull=False, service__isnull=True) |
                models.Q(worker__isnull=True, service__isnull=False)
            ), name="job_alert_has_one_recipient_type"),
        ]
        indexes = [models.Index(fields=["worker", "-id"])]


class PushDevice(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_push_devices")
    endpoint = models.URLField(max_length=2048, unique=True)
    p256dh = models.CharField(max_length=90)
    auth = models.CharField(max_length=24)


class JobPushDelivery(models.Model):
    alert = models.ForeignKey(JobAlert, on_delete=models.CASCADE)
    device = models.ForeignKey(PushDevice, on_delete=models.CASCADE)
    next_attempt = models.DateTimeField(db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["alert", "device"], name="one_job_push_per_device")]


class JobSubmission(models.Model):
    job_listing = models.ForeignKey(
        JobListing,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    worker_profile = models.ForeignKey(
        WorkerProfile,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    quoted_price = models.DecimalField(max_digits=10, decimal_places=2)
    message = models.TextField(blank=True)
    status = models.CharField(
        max_length=30,
        choices=JobSubmissionStatus.choices,
        default=JobSubmissionStatus.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "job_submission"
        constraints = [
            models.UniqueConstraint(
                fields=["job_listing", "worker_profile"],
                name="unique_listing_worker_submission",
            ),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"Submission by {self.worker_profile} on {self.job_listing} ({self.status})"
