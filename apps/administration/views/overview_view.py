from apps.common.api_response_builder import ApiResponse
from ..serializers import AuditLogSerializer, DashboardSerializer
from ..services import AuditService, StatsService
from .base import AdminAPIView


class DashboardStatsView(AdminAPIView):
    def get(self, request):
        return ApiResponse.success(data=DashboardSerializer(StatsService.dashboard()).data)


class AuditLogListView(AdminAPIView):
    def get(self, request):
        logs = AuditService.list_logs(
            action=request.query_params.get("action"),
            target_type=request.query_params.get("target_type"),
            search=request.query_params.get("search"),
        )
        return self.paginated(request, logs, AuditLogSerializer)
