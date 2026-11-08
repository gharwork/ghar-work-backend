from django.conf import settings
from django.db import models


class Conversation(models.Model):
    booking = models.OneToOneField("bookings.Booking", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def public_id(self):
        return f"booking_{self.booking_id}"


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
