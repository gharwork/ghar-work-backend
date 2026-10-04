from rest_framework import serializers

from apps.roles.models import Role
from .models import CustomerProfile, WorkerProfile
from apps.categories.models import ServiceCategory
from apps.categories.serializers import ServiceCategorySerializer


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
            "first_name",
            "last_name",
            "address_line",
            "formatted_address",
            "city",
            "latitude",
            "longitude",
            "created_at",
            "updated_at",
        ]
        
        read_only_fields = ["id", "user", "created_at", "updated_at"]


class WorkerProfileSerializer(serializers.ModelSerializer):
    
    categories = ServiceCategorySerializer(many=True,read_only=True)

    class Meta:
        model = WorkerProfile
        fields = [
            "id",
            "user",
            "first_name",
            "last_name",
            "cnic_number",
            "bio",
            "years_experience",
            "starting_price",
            "address_line",
            "formatted_address",
            "city",
            "latitude",
            "longitude",
            "is_verified_worker",
            "categories",
            "created_at",
            "updated_at",
        ]
        
        read_only_fields = ["id", "user", "is_verified_worker", "created_at", "updated_at"]
