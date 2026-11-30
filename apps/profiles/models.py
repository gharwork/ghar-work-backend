from django.conf import settings
from django.db import models

from apps.categories.models import ServiceCategory


class CustomerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    address_line = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    formatted_address = models.CharField(max_length=500, null=True, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    place_id = models.CharField(max_length=255, null=True, blank=True)

    jobs_posted = models.PositiveIntegerField(default=0)
    jobs_completed = models.PositiveIntegerField(default=0)
    jobs_cancelled = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "customer_profile"

    def __str__(self):
        return f"Customer: {self.first_name} {self.last_name}"


class WorkerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="worker_profile",
    )
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    cnic_number = models.CharField(max_length=20, unique=True)
    bio = models.TextField(blank=True)
    years_experience = models.PositiveSmallIntegerField(default=0)
    starting_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    verification_declined = models.BooleanField(default=False)
    is_verified_worker = models.BooleanField(default=False)
    is_best_worker = models.BooleanField(default=False)
    show_phone = models.BooleanField(default=True)
    address_line = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    formatted_address = models.CharField(max_length=500, null=True, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    place_id = models.CharField(max_length=255, null=True, blank=True)

    jobs_completed = models.PositiveIntegerField(default=0)
    jobs_cancelled = models.PositiveIntegerField(default=0)

    categories = models.ManyToManyField(
        ServiceCategory,
        related_name="worker_profiles",
        blank=True,
        db_table="worker_profile_categories",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "worker_profile"

    def __str__(self):
        return f"Worker: {self.first_name} {self.last_name}"

class WorkerService(models.Model):
    class Review(models.TextChoices):
        PENDING = "PENDING_REVIEW", "Pending review"
        APPROVED = "APPROVED", "Approved"
        DECLINED = "DECLINED", "Declined"

    review_status = models.CharField(max_length=16, choices=Review.choices, default=Review.PENDING)
    worker_profile = models.ForeignKey(
        WorkerProfile,
        on_delete=models.CASCADE,
        related_name="services",
    )
    category = models.ForeignKey(
        ServiceCategory,
        on_delete=models.PROTECT,
        related_name="worker_services",
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.TextField(blank=True, default="")
    years_experience = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "worker_service"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["worker_profile", "category"],
                name="unique_worker_service_per_category",
            ),
        ]
        indexes = [
            models.Index(fields=["category", "is_active"]),
        ]

    def __str__(self):
        return f"{self.worker_profile} · {self.category}"


class ContactReveal(models.Model):
    worker_profile = models.ForeignKey(
        WorkerProfile,
        on_delete=models.CASCADE,
        related_name="contact_reveals",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="contact_reveals",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "worker_contact_reveal"
        indexes = [
            models.Index(fields=["customer", "created_at"]),
        ]
