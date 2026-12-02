from rest_framework import serializers

from apps.categories.models import ServiceCategory
from apps.categories.serializers import ServiceCategorySerializer
from apps.job_listings.models import JobListing, JobSubmission
from apps.job_listings.services.marketplace_service import expires_at, is_expired
from apps.profiles.serializers import CustomerProfileSerializer, WorkerProfileSerializer


class JobListingSerializer(serializers.ModelSerializer):
    customer_profile = CustomerProfileSerializer(read_only=True)
    service_category = ServiceCategorySerializer(read_only=True)
    distance_km = serializers.FloatField(read_only=True, required=False)
    expires_at = serializers.SerializerMethodField()
    is_expired = serializers.SerializerMethodField()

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
            "expires_at",
            "is_expired",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_expires_at(self, listing):
        return expires_at(listing)

    def get_is_expired(self, listing):
        return is_expired(listing)


class MarketJobSerializer(serializers.ModelSerializer):
    service_category = ServiceCategorySerializer(read_only=True)
    distance_km = serializers.FloatField(read_only=True, allow_null=True, required=False)
    expires_at = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()

    class Meta:
        model = JobListing
        fields = [
            "id",
            "service_category",
            "title",
            "description",
            "budget",
            "formatted_address",
            "distance_km",
            "expires_at",
            "customer",
            "created_at",
        ]
        read_only_fields = fields

    def get_expires_at(self, listing):
        return expires_at(listing)

    def get_customer(self, listing):
        customer = listing.customer_profile
        return {
            "user_id": customer.user_id,
            "first_name": customer.first_name,
            "city": customer.city,
            "jobs_posted": customer.jobs_posted,
            "member_since": customer.created_at,
        }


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
    formatted_address = serializers.CharField(
        required=False, allow_blank=True, max_length=500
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
