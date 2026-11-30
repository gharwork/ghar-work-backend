# apps/accounts/serializers.py

import phonenumbers

from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import OTPVerification

User = get_user_model()


def normalize_phone(phone):
    if not phone:
        raise serializers.ValidationError(
            "Phone number is required."
        )

    phone = phone.strip()

    try:
        parsed = phonenumbers.parse(
            phone,
            "PK",
        )
    except phonenumbers.NumberParseException:
        raise serializers.ValidationError(
            "Invalid phone number."
        )

    if not phonenumbers.is_valid_number(parsed):
        raise serializers.ValidationError(
            "Invalid phone number."
        )

    return phonenumbers.format_number(
        parsed,
        phonenumbers.PhoneNumberFormat.E164,
    )


class UserSerializer(serializers.ModelSerializer):
    role_key = serializers.CharField(source="role.role_key", read_only=True, default=None)
    role_display_name = serializers.CharField(source="role.role_display_name", read_only=True, default=None)
    customer_profile_id = serializers.IntegerField(source="customer_profile.id", read_only=True, default=None)
    worker_profile_id = serializers.IntegerField(source="worker_profile.id", read_only=True, default=None)
    onboarding_step = serializers.SerializerMethodField()
    can_post_jobs = serializers.BooleanField(read_only=True)

    def get_onboarding_step(self, user):
        role = getattr(user.role, "role_key", None)
        if role is None:
            return "choose_role"
        if role == "ADMIN":
            return "ready"
        relation = "worker_profile" if role == "WORKER" else "customer_profile"
        profile = getattr(user, relation, None)
        if profile and ((profile.address_line.strip() and profile.city.strip())
                        or (profile.latitude is not None and profile.longitude is not None)):
            return "ready"
        return "complete_profile"

    class Meta:
        model = User

        fields = [
            "id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role_key",
            "role_display_name",
            "customer_profile_id",
            "worker_profile_id",
            "onboarding_step",
            "can_post_jobs",
            "is_verified",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "is_verified",
            "created_at",
            "updated_at",
        ]

class AdminUserSerializer(UserSerializer):
    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["is_active", "last_login"]
        read_only_fields = UserSerializer.Meta.read_only_fields + ["is_active", "last_login"]

class SetUserActiveStatusSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)


class PhoneOTPRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(
        max_length=20,
    )

    purpose = serializers.ChoiceField(
        choices=[
            OTPVerification.Purpose.PHONE_AUTH,
            OTPVerification.Purpose.PHONE_LINK,
        ],
        default=OTPVerification.Purpose.PHONE_AUTH,
    )

    def validate_phone(self, value):
        return normalize_phone(value)

    def validate(self, attrs):
        request = self.context["request"]

        purpose = attrs["purpose"]
        phone = attrs["phone"]

        if purpose == OTPVerification.Purpose.PHONE_LINK:
            if not request.user.is_authenticated:
                raise serializers.ValidationError({
                    "phone": "Authentication is required to link a phone number."
                })

            if request.user.phone == phone:
                raise serializers.ValidationError({
                    "phone": "This phone number is already linked to your account."
                })

            existing_user = User.objects.filter(
                phone=phone
            ).exists()

            if existing_user:
                raise serializers.ValidationError({
                    "phone": (
                        "This phone number is already associated "
                        "with another account."
                    )
                })

        return attrs


class PhoneOTPVerifySerializer(serializers.Serializer):
    phone = serializers.CharField(
        max_length=20,
    )

    code = serializers.CharField(
        min_length=6,
        max_length=6,
        trim_whitespace=True,
    )

    purpose = serializers.ChoiceField(
        choices=[
            OTPVerification.Purpose.PHONE_AUTH,
            OTPVerification.Purpose.PHONE_LINK,
        ],
        default=OTPVerification.Purpose.PHONE_AUTH,
    )

    def validate_phone(self, value):
        return normalize_phone(value)

    def validate_code(self, value):
        if not value.isdigit():
            raise serializers.ValidationError(
                "OTP must contain only numbers."
            )

        return value


class GoogleAuthSerializer(serializers.Serializer):
    id_token = serializers.CharField(
        trim_whitespace=True,
    )



class SetRoleSerializer(serializers.Serializer):
    role_key = serializers.CharField(trim_whitespace=True)

    def validate_role_key(self, value):
        from apps.common.constants import RoleEnum
        from apps.roles.models import Role

        role_key = str(value).strip().upper()
        if role_key not in [RoleEnum.CUSTOMER, RoleEnum.WORKER]:
            raise serializers.ValidationError(
                "Role must be either CUSTOMER or WORKER. Self-assigning ADMIN is not allowed."
            )
        try:
            return Role.objects.get(role_key=role_key, is_active=True)
        except Role.DoesNotExist:
            raise serializers.ValidationError(f"Role '{role_key}' does not exist or is inactive.")
