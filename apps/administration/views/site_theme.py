import re
from django.db import transaction
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.api_response_builder import ApiResponse
from ..models import AuditAction, AuditTarget, SiteTheme
from ..serializers import ImageSource
from ..services import AuditService
from .base import AdminAPIView


class AppearanceSerializer(serializers.Serializer):
    heading_font = serializers.ChoiceField(choices=["brand", "arena", "editorial", "modern"], required=False)
    body_font = serializers.ChoiceField(choices=["brand", "modern", "system", "serif"], required=False)
    shadow = serializers.ChoiceField(choices=["soft", "flat", "raised"], required=False)
    home_image = ImageSource(max_length=1200, allow_blank=True, required=False)
    worker_image = ImageSource(max_length=1200, allow_blank=True, required=False)
    jobs_image = ImageSource(max_length=1200, allow_blank=True, required=False)
    home_intro = serializers.CharField(max_length=180, allow_blank=True, required=False)
    home_intro_ur = serializers.CharField(max_length=180, allow_blank=True, required=False)
    category_images = serializers.DictField(child=ImageSource(max_length=1200), required=False)
    customer_hidden = serializers.MultipleChoiceField(choices=["jobs", "bookings", "messages", "account", "settings"], required=False)
    worker_hidden = serializers.MultipleChoiceField(choices=["jobs", "bookings", "services", "verification", "messages", "account", "settings"], required=False)

    def validate_category_images(self, value):
        if len(value) > 250 or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key) for key in value):
            raise serializers.ValidationError("Choose valid categories.")
        return value

    def validate(self, data):
        for key in ("customer_hidden", "worker_hidden"):
            if key in data:
                data[key] = sorted(data[key])
        return data


class ThemeSerializer(serializers.Serializer):
    appearance = AppearanceSerializer(required=False)
    light_accent = serializers.RegexField(r"\A#[0-9a-fA-F]{6}\Z", max_length=7)
    dark_accent = serializers.RegexField(r"\A#[0-9a-fA-F]{6}\Z", max_length=7)


class PublicThemeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        theme = SiteTheme.objects.filter(pk=1).first() or SiteTheme()
        response = ApiResponse.success(data=ThemeSerializer(theme).data)
        response["Cache-Control"] = "no-cache"
        return response


class AdminThemeView(AdminAPIView):
    @transaction.atomic
    def put(self, request):
        serializer = ThemeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        for key in ("light_accent", "dark_accent"):
            values[key] = values[key].lower()
        theme, _ = SiteTheme.objects.update_or_create(pk=1, defaults=values)
        AuditService.record(request, AuditAction.THEME_UPDATED, AuditTarget.SITE_THEME,
                            theme, target_label="Site appearance", metadata={"updated": sorted(values)})
        return ApiResponse.success(data=ThemeSerializer(theme).data)
