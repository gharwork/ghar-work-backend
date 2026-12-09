from urllib.parse import urlsplit

from django.utils.functional import cached_property
from rest_framework import serializers

from apps.categories.models import ServiceCategory
from .models import AuditLog, SiteTheme

KEY_PATTERN = r"^[A-Za-z0-9_-]+$"
DECISIONS = ("APPROVE", "REJECT")


class ImageSource(serializers.CharField):
    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if value in ("/home-interior.webp", "/home-repair.webp", "/home-cleaning.webp", "/home-plumbing.webp"):
            return value
        try:
            url = urlsplit(value)
            if url.scheme == "https" and url.hostname and not url.username and not url.password:
                return value
        except ValueError:
            pass
        raise serializers.ValidationError("Use an HTTPS image URL or a built-in photo.")


class AuditLogSerializer(serializers.ModelSerializer):
    action_label = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor_id",
            "actor_label",
            "action",
            "action_label",
            "target_type",
            "target_id",
            "target_label",
            "note",
            "metadata",
            "created_at",
        ]
        read_only_fields = fields


class AdminCategorySerializer(serializers.ModelSerializer):
    worker_count = serializers.IntegerField(read_only=True)
    listing_count = serializers.IntegerField(read_only=True)
    image_url = serializers.SerializerMethodField()

    @cached_property
    def category_images(self):
        appearance = SiteTheme.objects.filter(pk=1).values_list("appearance", flat=True).first() or {}
        return appearance.get("category_images", {})

    def get_image_url(self, category):
        return self.category_images.get(category.service_key, "")

    class Meta:
        model = ServiceCategory
        fields = [
            "id",
            "service_name",
            "service_key",
            "image_url",
            "is_active",
            "worker_count",
            "listing_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class CategoryCreateSerializer(serializers.Serializer):
    service_name = serializers.CharField(max_length=100, min_length=2, trim_whitespace=True)
    service_key = serializers.RegexField(
        KEY_PATTERN, max_length=100, required=False, allow_blank=True
    )
    image_url = ImageSource(max_length=1200, required=False, allow_blank=True)


class CategoryUpdateSerializer(serializers.Serializer):
    service_name = serializers.CharField(
        max_length=100, min_length=2, trim_whitespace=True, required=False
    )
    is_active = serializers.BooleanField(required=False)
    image_url = ImageSource(max_length=1200, required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide service_name, is_active, or image_url.")
        return attrs


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=5, max_length=500, trim_whitespace=True)


class ResolveCancelSerializer(serializers.Serializer):
    decision = serializers.CharField(max_length=10)
    note = serializers.CharField(
        max_length=500, required=False, allow_blank=True, trim_whitespace=True
    )

    def validate_decision(self, value):
        decision = value.strip().upper()
        if decision not in DECISIONS:
            raise serializers.ValidationError(f"Use one of: {', '.join(DECISIONS)}.")
        return decision


class WorkerVerificationSerializer(serializers.Serializer):
    is_verified = serializers.BooleanField()
    note = serializers.CharField(
        max_length=500, required=False, allow_blank=True, trim_whitespace=True
    )

    def validate(self, attrs):
        if not attrs["is_verified"] and len(attrs.get("note", "")) < 5:
            raise serializers.ValidationError(
                {"note": ["Explain why verification is being removed (at least 5 characters)."]}
            )
        return attrs


class DashboardSerializer(serializers.Serializer):
    users = serializers.DictField()
    workers = serializers.DictField()
    customers = serializers.DictField()
    job_listings = serializers.DictField()
    bookings = serializers.DictField()
    categories = serializers.DictField()
    recent_activity = AuditLogSerializer(many=True)


class AdminLoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=128, trim_whitespace=False)
