from django.conf import settings
from django.db import models


class Conversation(models.Model):
    booking = models.OneToOneField("bookings.Booking", on_delete=models.PROTECT, null=True, blank=True)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="customer_threads")
    worker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="worker_threads")
    job_listing = models.ForeignKey("job_listings.JobListing", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    worker_service = models.ForeignKey("profiles.WorkerService", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    blocked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    has_messages = models.BooleanField(default=False)
    last_activity = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["customer", "worker"], condition=models.Q(booking__isnull=True), name="chat_one_direct_thread_per_pair"),
            models.CheckConstraint(condition=models.Q(booking__isnull=False) | (models.Q(customer__isnull=False) & models.Q(worker__isnull=False)), name="chat_thread_has_members"),
        ]

    @property
    def public_id(self):
        return f"booking_{self.booking_id}" if self.booking_id else f"direct_{self.pk}"


class Report(models.Model):
    REASONS = [("SPAM", "Spam"), ("ABUSE", "Abusive behaviour"), ("FRAUD", "Fraud or scam"), ("OTHER", "Other")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_reports")
    reported = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_reports_received")
    reason = models.CharField(max_length=12, choices=REASONS)
    details = models.CharField(max_length=500, blank=True, default="")
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "chat_report"
        ordering = ["-created_at"]


class InboxDevice(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    app_id = models.CharField(max_length=64)
    origin = models.URLField()
    device = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "app_id", "origin"], name="chat_one_inbox_device")]


class Enrollment(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    device_id = models.CharField(max_length=64)
    device = models.JSONField()
    revoked = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["conversation", "user"], name="chat_one_device_per_member")]


class Session(models.Model):
    id = models.CharField(max_length=43, primary_key=True)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    snapshot = models.JSONField()
    ended_at = models.BigIntegerField(null=True)
    end_pending = models.BooleanField(default=False)


class DeviceAccess(models.Model):
    digest = models.CharField(max_length=64, primary_key=True)
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12)
    expires_at = models.BigIntegerField()


class Ciphertext(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    device_id = models.CharField(max_length=64)
    message_id = models.CharField(max_length=64)
    envelope = models.JSONField()
    digest = models.CharField(max_length=64)
    byte_size = models.PositiveIntegerField()
    retain_until = models.BigIntegerField(db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["conversation", "recipient", "device_id", "message_id"], name="chat_ciphertext_copy")]
        indexes = [models.Index(fields=["conversation", "recipient", "device_id", "id"])]
