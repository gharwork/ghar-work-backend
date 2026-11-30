from django.db import transaction
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.api_response_builder import ApiResponse
from ..models import AuditAction, AuditTarget, SiteTheme
from ..services import AuditService
from .base import AdminAPIView


class ThemeSerializer(serializers.Serializer):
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
        values = {key: value.lower() for key, value in serializer.validated_data.items()}
        theme, _ = SiteTheme.objects.update_or_create(pk=1, defaults=values)
        AuditService.record(request, AuditAction.THEME_UPDATED, AuditTarget.SITE_THEME,
                            theme, target_label="Site colors", metadata=values)
        return ApiResponse.success(data=ThemeSerializer(theme).data)
