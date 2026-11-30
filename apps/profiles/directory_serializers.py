from decimal import Decimal

from rest_framework import serializers

from apps.categories.models import ServiceCategory
from apps.categories.serializers import ServiceCategorySerializer
from .models import WorkerProfile, WorkerService
from .services.directory_service import DirectoryService

MAX_PRICE = Decimal("10000000")


class WorkerServiceSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=ServiceCategory.objects.filter(is_active=True)
    )
    price = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("1"), max_value=MAX_PRICE
    )
    description = serializers.CharField(
        required=False, allow_blank=True, max_length=600, trim_whitespace=True
    )
    years_experience = serializers.IntegerField(required=False, min_value=0, max_value=60)

    class Meta:
        model = WorkerService
        fields = [
            "id",
            "category",
            "price",
            "description",
            "years_experience",
            "is_active",
            "review_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "review_status", "created_at", "updated_at"]

    def validate_category(self, value):
        if self.instance is not None and self.instance.category_id != value.id:
            raise serializers.ValidationError("The category of a service cannot be changed.")
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["category"] = ServiceCategorySerializer(instance.category).data
        return data


class DirectoryCategorySerializer(serializers.ModelSerializer):
    worker_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = ServiceCategory
        fields = ["id", "service_name", "service_key", "worker_count"]
        read_only_fields = fields


class DirectoryWorkerSerializer(serializers.ModelSerializer):
    phone_available = serializers.SerializerMethodField()

    class Meta:
        model = WorkerProfile
        fields = [
            "id",
            "first_name",
            "last_name",
            "bio",
            "city",
            "is_verified_worker",
            "is_best_worker",
            "jobs_completed",
            "phone_available",
            "created_at",
        ]
        read_only_fields = fields

    def get_phone_available(self, profile):
        return DirectoryService.phone_available(profile)


class DirectoryServiceCardSerializer(serializers.ModelSerializer):
    category = ServiceCategorySerializer(read_only=True)
    worker = DirectoryWorkerSerializer(source="worker_profile", read_only=True)
    distance_km = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = WorkerService
        fields = [
            "id",
            "category",
            "price",
            "description",
            "years_experience",
            "distance_km",
            "worker",
        ]
        read_only_fields = fields


class PublicServiceSerializer(serializers.ModelSerializer):
    category = ServiceCategorySerializer(read_only=True)

    class Meta:
        model = WorkerService
        fields = ["id", "category", "price", "description", "years_experience"]
        read_only_fields = fields


class DirectoryProfileSerializer(DirectoryWorkerSerializer):
    services = PublicServiceSerializer(source="active_services", many=True, read_only=True)

    class Meta(DirectoryWorkerSerializer.Meta):
        fields = [
            *DirectoryWorkerSerializer.Meta.fields,
            "years_experience",
            "jobs_cancelled",
            "services",
        ]
        read_only_fields = fields
