from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper


class Role(models.Model):

    role_key = models.SlugField(max_length=50, unique=True)       # e.g. "CUSTOMER"
    role_display_name = models.CharField(max_length=100)          # e.g. "Customer"
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "role"
        constraints = [
            models.CheckConstraint(
                condition=Q(role_key=Upper("role_key")),
                name="role_key_must_be_uppercase",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.role_key:
            self.role_key = self.role_key.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.role_display_name