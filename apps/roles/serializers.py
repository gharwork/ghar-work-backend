from rest_framework import serializers
from .models import Role

class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = [
            "id",
            "role_key",
            "role_display_name",
            "is_active",
            "created_at",
            "updated_at",
        ]