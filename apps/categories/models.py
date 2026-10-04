from django.db import models


class ServiceCategory(models.Model):

    service_name = models.CharField(max_length=100, unique=True)
    service_key = models.SlugField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "service_category"
        ordering = ["service_name"]

    def __str__(self):
        return self.service_name