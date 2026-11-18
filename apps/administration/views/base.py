from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.custom_pagination import StandardResultsPagination
from apps.common.permissions import IsAdmin

TRUE_VALUES = {"true", "1"}
FALSE_VALUES = {"false", "0"}


def parse_flag(value):
    cleaned = str(value or "").strip().lower()
    if cleaned in TRUE_VALUES:
        return True
    if cleaned in FALSE_VALUES:
        return False
    return None


class AdminAPIView(APIView):
    permission_classes = [IsAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "admin"

    def paginated(self, request, queryset, serializer_class):
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(serializer_class(page, many=True).data)
