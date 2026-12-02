from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers

from apps.common.api_response_builder import ApiResponse
from apps.common.constants import JobListingStatus
from apps.common.exceptions import ConflictDomainError
from apps.job_listings.models import JobListing
from apps.job_listings.services.alerts import publish_job_alerts, publish_service_alerts
from apps.job_listings.serializers import JobListingSerializer
from apps.profiles.directory_serializers import WorkerServiceSerializer
from apps.profiles.models import WorkerService
from ..models import AuditAction, AuditTarget
from ..services import AuditService
from .base import AdminAPIView


class Decision(serializers.Serializer):
    decision = serializers.ChoiceField(choices=("APPROVE", "DECLINE"))
    updated_at = serializers.DateTimeField()
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)


class ReviewView(AdminAPIView):
    def published(self, item):
        pass

    @transaction.atomic
    def post(self, request, id):
        form = Decision(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        item = get_object_or_404(self.model.objects.select_for_update(), pk=id)
        if getattr(item, self.field) != "PENDING_REVIEW" or item.updated_at != data["updated_at"]:
            raise ConflictDomainError("This listing changed. Refresh and review the latest version.")
        approved = data["decision"] == "APPROVE"
        if approved and not self.can_publish(item):
            raise ConflictDomainError("The category and listing owner must be active and eligible.")
        result = self.approved if approved else "DECLINED"
        setattr(item, self.field, result)
        item.save(update_fields=[self.field, "updated_at"])
        if approved:
            self.published(item)
        AuditService.record(request, AuditAction.LISTING_REVIEWED, self.target, item,
                            note=data.get("note", ""), metadata={"status": result})
        return ApiResponse.success(message="Review saved.", data=self.serializer(item).data)


class JobReview(ReviewView):
    def published(self, item):
        transaction.on_commit(lambda: publish_job_alerts(item.pk), robust=True)

    model = JobListing
    field = "status"
    approved = JobListingStatus.OPEN
    target = AuditTarget.JOB_LISTING
    serializer = JobListingSerializer

    def can_publish(self, item):
        owner = item.customer_profile.user
        return not item.is_direct and item.service_category.is_active and owner.is_active and owner.can_post_jobs


class ServiceReview(ReviewView):
    def published(self, item):
        transaction.on_commit(lambda: publish_service_alerts(item.pk), robust=True)

    model = WorkerService
    field = "review_status"
    approved = WorkerService.Review.APPROVED
    target = AuditTarget.WORKER_SERVICE
    serializer = WorkerServiceSerializer

    def can_publish(self, item):
        return item.category.is_active and item.worker_profile.is_verified_worker and item.worker_profile.user.is_active


class ServiceQueueSerializer(WorkerServiceSerializer):
    worker = serializers.SerializerMethodField()

    class Meta(WorkerServiceSerializer.Meta):
        fields = [*WorkerServiceSerializer.Meta.fields, "worker"]

    def get_worker(self, item):
        return f"{item.worker_profile.first_name} {item.worker_profile.last_name}".strip()


class ServiceQueue(AdminAPIView):
    def get(self, request):
        rows = WorkerService.objects.select_related("worker_profile", "category").order_by("updated_at", "pk")
        return self.paginated(request, rows.filter(review_status=WorkerService.Review.PENDING), ServiceQueueSerializer)
