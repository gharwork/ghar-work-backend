from rest_framework import serializers

from apps.categories.models import ServiceCategory
from apps.categories.serializers import ServiceCategorySerializer
from apps.job_listings.models import JobListing, JobSubmission
from apps.profiles.serializers import CustomerProfileSerializer, WorkerProfileSerializer


class JobListingSerializer(serializers.ModelSerializer):
    customer_profile = CustomerProfileSerializer(read_only=True)
    service_category = ServiceCategorySerializer(read_only=True)
    distance_km = serializers.FloatField(read_only=True, required=False)

    class Meta:
        model = JobListing
        fields = [
            "id",
            "customer_profile",
            "service_category",
            "title",
            "description",
            "budget",
            "formatted_address",
            "latitude",
            "longitude",
            "place_id",
            "status",
            "distance_km",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class JobListingCreateSerializer(serializers.ModelSerializer):
    service_category = serializers.PrimaryKeyRelatedField(
        queryset=ServiceCategory.objects.filter(is_active=True),
    )
    formatted_address = serializers.CharField(
        required=False, allow_blank=True, max_length=500
    )

    class Meta:
        model = JobListing
        fields = [
            "id",
            "service_category",
            "title",
            "description",
            "budget",
            "formatted_address",
            "latitude",
            "longitude",
            "place_id",
        ]


class JobListingUpdateSerializer(serializers.ModelSerializer):
    service_category = serializers.PrimaryKeyRelatedField(
        queryset=ServiceCategory.objects.filter(is_active=True),
        required=False,
    )

    class Meta:
        model = JobListing
        fields = [
            "service_category",
            "title",
            "description",
            "budget",
            "formatted_address",
            "latitude",
            "longitude",
            "place_id",
        ]


class JobSubmissionSerializer(serializers.ModelSerializer):
    worker_profile = WorkerProfileSerializer(read_only=True)

    class Meta:
        model = JobSubmission
        fields = [
            "id",
            "job_listing_id",
            "worker_profile",
            "quoted_price",
            "message",
            "status",
            "created_at",
        ]
        read_only_fields = fields


class JobSubmissionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobSubmission
        fields = [
            "quoted_price",
            "message",
        ]
