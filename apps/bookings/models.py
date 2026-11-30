from django.conf import settings
from django.db import models

from apps.common.constants import BookingStatus, CompletedBy
from apps.job_listings.models import JobListing, JobSubmission
from apps.profiles.models import CustomerProfile, WorkerProfile


class Booking(models.Model):
    job_listing = models.ForeignKey(
        JobListing,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    customer_profile = models.ForeignKey(
        CustomerProfile,
        on_delete=models.PROTECT,
        related_name="customer_bookings",
    )
    worker_profile = models.ForeignKey(
        WorkerProfile,
        on_delete=models.PROTECT,
        related_name="worker_bookings",
    )
    job_submission = models.OneToOneField(
        JobSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking",
    )
    price_snapshot = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )
    formatted_address = models.CharField(max_length=500)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    place_id = models.CharField(max_length=255, null=True, blank=True)

    status = models.CharField(
        max_length=30,
        choices=BookingStatus.choices,
        default=BookingStatus.PENDING_CONFIRMATION,
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancel_requested_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.CharField(
        max_length=20,
        choices=CompletedBy.choices,
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "booking"
        constraints = [
            models.UniqueConstraint(
                fields=["job_listing"],
                condition=models.Q(
                    status__in=[
                        BookingStatus.PENDING_CONFIRMATION,
                        BookingStatus.IN_PROGRESS,
                        BookingStatus.CANCEL_REQUESTED,
                    ]
                ),
                name="unique_active_booking_per_listing",
            ),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"Booking #{self.id} for {self.job_listing} ({self.status})"


class BookingLocation(models.Model):
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE)
    session = models.UUIDField()
    latitude = models.FloatField(null=True)
    longitude = models.FloatField(null=True)
    accuracy = models.FloatField(null=True)
    observed_at = models.DateTimeField(null=True)


class BookingStatusEvent(models.Model):
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="status_events",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking_status_events",
    )
    from_status = models.CharField(
        max_length=30,
        null=True,
        blank=True,
    )
    to_status = models.CharField(
        max_length=30,
        choices=BookingStatus.choices,
    )
    note = models.CharField(
        max_length=255,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "booking_status_event"
        ordering = ["created_at"]

    def __str__(self):
        return f"Event {self.from_status} -> {self.to_status} on Booking #{self.booking_id}"
