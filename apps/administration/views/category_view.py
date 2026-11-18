from rest_framework import status

from apps.common.api_response_builder import ApiResponse
from ..models import AuditAction, AuditTarget
from ..serializers import (
    AdminCategorySerializer,
    CategoryCreateSerializer,
    CategoryUpdateSerializer,
)
from ..services import AuditService, CategoryAdminService
from .base import AdminAPIView, parse_flag


class CategoryListCreateView(AdminAPIView):
    def get(self, request):
        categories = CategoryAdminService.list_categories(
            is_active=parse_flag(request.query_params.get("is_active")),
            search=request.query_params.get("search"),
        )
        return self.paginated(request, categories, AdminCategorySerializer)

    def post(self, request):
        serializer = CategoryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = CategoryAdminService.create(**serializer.validated_data)
        AuditService.record(
            request,
            AuditAction.CATEGORY_CREATED,
            AuditTarget.CATEGORY,
            category,
            target_label=category.service_name,
            metadata={"service_key": category.service_key},
        )
        return ApiResponse.success(
            message="Service category created.",
            data=AdminCategorySerializer(category).data,
            status_code=status.HTTP_201_CREATED,
        )


class CategoryDetailView(AdminAPIView):
    def patch(self, request, id):
        serializer = CategoryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category, changes = CategoryAdminService.update(id, **serializer.validated_data)
        if changes:
            AuditService.record(
                request,
                AuditAction.CATEGORY_UPDATED,
                AuditTarget.CATEGORY,
                category,
                target_label=category.service_name,
                metadata=changes,
            )
        return ApiResponse.success(
            message="Service category updated." if changes else "No changes were needed.",
            data=AdminCategorySerializer(category).data,
        )
