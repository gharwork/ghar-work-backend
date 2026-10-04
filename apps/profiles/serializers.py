from rest_framework import serializers

from apps.roles.models import Role
from .models import CustomerProfile, WorkerProfile
from apps.categories.models import ServiceCategory


class SetRoleSerializer(serializers.Serializer):
    role_key = serializers.SlugRelatedField(
        slug_field="role_key", queryset=Role.objects.filter(is_active=True)
    )


class CustomerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerProfile
        fields = [
            "id",
            "user",
            "full_name",
            "address_line",
            "city",
            "latitude",
            "longitude",
            "created_at",
            "updated_at",
        ]


class WorkerProfileSerializer(serializers.ModelSerializer):

    category_ids = serializers.PrimaryKeyRelatedField(
        source="categories",
        many=True,
        queryset=ServiceCategory.objects.all(),
    )

    class Meta:
        model = WorkerProfile
        fields = [
            "id",
            "user",
            "full_name",
            "cnic_number",
            "bio",
            "years_experience",
            "starting_price",
            "city",
            "is_verified_worker",
            "categories",
            "category_ids",
            "created_at",
            "updated_at",
        ]
