from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper


class ServiceCategory(models.Model):

    service_name = models.CharField(max_length=100, unique=True)
    service_key = models.SlugField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "service_category"
        ordering = ["service_name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(service_key=Upper("service_key")),
                name="service_key_must_be_uppercase",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.service_key:
            self.service_key = self.service_key.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.service_name