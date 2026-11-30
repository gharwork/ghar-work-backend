from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers

from apps.common.api_response_builder import ApiResponse
from apps.common.exceptions import ConflictDomainError
from apps.profiles.models import WorkerProfile
from ..models import AuditAction, AuditTarget
from ..services import AuditService
from .base import AdminAPIView


class AwardForm(serializers.Serializer):
    awarded = serializers.BooleanField(required=True)


class WorkerAward(AdminAPIView):
    @transaction.atomic
    def put(self, request, id):
        form = AwardForm(data=request.data)
        form.is_valid(raise_exception=True)
        profile = get_object_or_404(WorkerProfile.objects.select_for_update().select_related("user"), pk=id)
        award = form.validated_data["awarded"]
        if award and not (profile.is_verified_worker and profile.user.is_active):
            raise ConflictDomainError("Only an active, verified worker can be recommended.")
        if profile.is_best_worker != award:
            profile.is_best_worker = award
            profile.save(update_fields=["is_best_worker", "updated_at"])
            AuditService.record(request, AuditAction.PROFILE_UPDATED, AuditTarget.WORKER_PROFILE,
                                profile, metadata={"is_best_worker": award})
        return ApiResponse.success(data={"is_best_worker": award})
