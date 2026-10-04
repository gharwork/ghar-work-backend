from django.conf import settings
from django.db import models

from apps.categories.models import ServiceCategory


class CustomerProfile(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="customer_profile",
    )

    full_name = models.CharField(max_length=150)
    address_line = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "customer_profile"

    def __str__(self):
        return f"Customer: {self.full_name}"


class WorkerProfile(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="worker_profile",
    )

    full_name = models.CharField(max_length=150)
    cnic_number = models.CharField(max_length=20, unique=True)
    bio = models.TextField(blank=True)
    years_experience = models.PositiveSmallIntegerField(default=0)
    starting_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    city = models.CharField(max_length=100)
    is_verified_worker = models.BooleanField(default=False)

    categories = models.ManyToManyField(
        ServiceCategory, related_name="worker_profiles", blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "worker_profile"

    def __str__(self):
        return f"Worker: {self.full_name}"