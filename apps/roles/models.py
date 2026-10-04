from django.db import models


class Role(models.Model):

    role_key = models.SlugField(max_length=50, unique=True)       # e.g. "customer"
    role_display_name = models.CharField(max_length=100)          # e.g. "Customer"
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "role"

    def __str__(self):
        return self.role_display_name