from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers

from apps.accounts.serializers import AdminUserSerializer
from apps.common.api_response_builder import ApiResponse
from ..models import AuditAction, AuditTarget
from ..services import AuditService
from .base import AdminAPIView


class PostingAccessForm(serializers.Serializer):
    can_post_jobs = serializers.BooleanField(required=True)


class PostingAccessView(AdminAPIView):
    @transaction.atomic
    def put(self, request, id):
        form = PostingAccessForm(data=request.data)
        form.is_valid(raise_exception=True)
        account = get_object_or_404(get_user_model().objects.select_for_update(), pk=id, role__role_key="CUSTOMER")
        enabled = form.validated_data["can_post_jobs"]
        if account.can_post_jobs != enabled:
            account.can_post_jobs = enabled
            account.save(update_fields=["can_post_jobs", "updated_at"])
            AuditService.record(request, AuditAction.POSTING_ACCESS_CHANGED, AuditTarget.USER,
                                account, metadata={"can_post_jobs": enabled})
        return ApiResponse.success(data=AdminUserSerializer(account).data)
