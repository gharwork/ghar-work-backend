from django.db.models import Q
from rest_framework import serializers

from apps.chat.models import Report
from apps.common.api_response_builder import ApiResponse
from apps.common.exceptions import NotFoundDomainError, ValidationDomainError
from .base import AdminAPIView, parse_flag


def person(user):
    name = f"{user.first_name or ''} {user.last_name or ''}".strip()
    role = user.role.role_key if user.role else None
    return {"id": user.pk, "name": name or f"User #{user.pk}", "role": role, "is_active": user.is_active}


class ChatReportSerializer(serializers.ModelSerializer):
    reporter = serializers.SerializerMethodField()
    reported = serializers.SerializerMethodField()
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)

    class Meta:
        model = Report
        fields = ["id", "reason", "reason_label", "details", "resolved", "reporter", "reported", "created_at"]
        read_only_fields = fields

    def get_reporter(self, report):
        return person(report.reporter)

    def get_reported(self, report):
        return person(report.reported)


class AdminChatReportListView(AdminAPIView):
    def get(self, request):
        reports = Report.objects.select_related("reporter__role", "reported__role")
        resolved = request.query_params.get("resolved")
        if resolved not in (None, ""):
            flag = parse_flag(resolved)
            if flag is None:
                raise ValidationDomainError("resolved must be true or false.")
            reports = reports.filter(resolved=flag)
        reason = str(request.query_params.get("reason") or "").strip().upper()
        if reason:
            if reason not in dict(Report.REASONS):
                raise ValidationDomainError("Unknown report reason.")
            reports = reports.filter(reason=reason)
        search = str(request.query_params.get("search") or "").strip()
        if search:
            reports = reports.filter(
                Q(reporter__first_name__icontains=search)
                | Q(reporter__last_name__icontains=search)
                | Q(reported__first_name__icontains=search)
                | Q(reported__last_name__icontains=search)
            )
        return self.paginated(request, reports, ChatReportSerializer)


class AdminChatReportResolveView(AdminAPIView):
    def post(self, request, id):
        resolved = request.data.get("resolved") if isinstance(request.data, dict) else None
        if type(resolved) is not bool:
            raise ValidationDomainError("resolved must be true or false.")
        report = Report.objects.select_related("reporter__role", "reported__role").filter(pk=id).first()
        if report is None:
            raise NotFoundDomainError("Report not found.")
        report.resolved = resolved
        report.save(update_fields=["resolved"])
        return ApiResponse.success(
            message="Report resolved." if resolved else "Report reopened.",
            data=ChatReportSerializer(report).data,
        )
