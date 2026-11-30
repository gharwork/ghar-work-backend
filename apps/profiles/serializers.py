from rest_framework import serializers

from apps.categories.models import ServiceCategory
from apps.categories.serializers import ServiceCategorySerializer
from .models import CustomerProfile, WorkerProfile


def validate_profile_names(serializer_instance, attrs):
    request = serializer_instance.context.get("request")
    user = getattr(request, "user", None)
    instance = getattr(serializer_instance, "instance", None)

    first_name = attrs.get("first_name")
    if first_name is None:
        first_name = instance.first_name if instance else getattr(user, "first_name", None)

    last_name = attrs.get("last_name")
    if last_name is None:
        last_name = instance.last_name if instance else getattr(user, "last_name", None)

    errors = {}
    if not first_name or not str(first_name).strip():
        errors["first_name"] = ["First name is required."]
    if not last_name or not str(last_name).strip():
        errors["last_name"] = ["Last name is required."]

    if errors:
        raise serializers.ValidationError(errors)

    attrs["first_name"] = str(first_name).strip()
    attrs["last_name"] = str(last_name).strip()
    return attrs


class LocatedProfileSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is None or "first_name" in attrs or "last_name" in attrs:
            attrs = validate_profile_names(self, attrs)
        if self.instance is not None and set(attrs) == {"is_verified_worker"}:
            return attrs
        def value(field):
            return attrs.get(field, getattr(self.instance, field, None))

        lat, lon = value("latitude"), value("longitude")
        if lat is None and lon is None:
            missing = {field: "Enter this field or choose a map location."
                       for field in ("address_line", "city") if not (value(field) or "").strip()}
            if missing:
                raise serializers.ValidationError(missing)
        else:
            for field, coordinate, limit in (("latitude", lat, 90), ("longitude", lon, 180)):
                if coordinate is None or not -limit <= coordinate <= limit:
                    raise serializers.ValidationError({field: "Choose a valid map location for this profile."})
        return attrs


class CustomerProfileSerializer(LocatedProfileSerializer):
    first_name = serializers.CharField(required=False, max_length=150)
    last_name = serializers.CharField(required=False, max_length=150)

    class Meta:
        model = CustomerProfile
        fields = [
            "id",
            "user",
            "first_name",
            "last_name",
            "address_line",
            "city",
            "formatted_address",
            "latitude",
            "longitude",
            "place_id",
            "jobs_posted",
            "jobs_completed",
            "jobs_cancelled",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "jobs_posted",
            "jobs_completed",
            "jobs_cancelled",
            "created_at",
            "updated_at",
        ]


class WorkerProfileSerializer(LocatedProfileSerializer):
    is_best_worker = serializers.BooleanField(read_only=True)
    first_name = serializers.CharField(required=False, max_length=150)
    last_name = serializers.CharField(required=False, max_length=150)
    categories = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=ServiceCategory.objects.filter(is_active=True),
        required=False,
    )
    is_verified_worker = serializers.BooleanField(required=False)

    def validate_is_verified_worker(self, value):
        from rest_framework.exceptions import PermissionDenied

        if "is_verified_worker" not in self.initial_data:
            return value
        user = getattr(self.context.get("request"), "user", None)
        if getattr(getattr(user, "role", None), "role_key", None) != "ADMIN":
            raise PermissionDenied("Only admins can change verification status.")
        return value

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
            "is_verified_worker",
            "verification_declined",
            "is_best_worker",
            "show_phone",
            "address_line",
            "city",
            "formatted_address",
            "latitude",
            "longitude",
            "place_id",
            "jobs_completed",
            "jobs_cancelled",
            "categories",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "verification_declined",
            "id",
            "user",
            "jobs_completed",
            "jobs_cancelled",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if "is_verified_worker" not in self.initial_data:
            attrs.pop("is_verified_worker", None)
        return attrs

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation["categories"] = ServiceCategorySerializer(
            instance.categories.all(), many=True
        ).data
        return representation


class PublicWorkerProfileSerializer(serializers.ModelSerializer):
    categories = ServiceCategorySerializer(many=True, read_only=True)
    distance_km = serializers.FloatField(read_only=True, required=False)

    class Meta:
        model = WorkerProfile
        fields = [
            "id",
            "first_name",
            "last_name",
            "bio",
            "years_experience",
            "starting_price",
            "is_verified_worker",
            "city",
            "distance_km",
            "jobs_completed",
            "jobs_cancelled",
            "categories",
            "created_at",
        ]
        read_only_fields = fields


class AdminVerifyWorkerSerializer(serializers.ModelSerializer):
    is_verified_worker = serializers.BooleanField()

    class Meta:
        model = WorkerProfile
        fields = ["is_verified_worker"]
