from rest_framework import status
from rest_framework.views import APIView

from apps.administration.models import AuditAction, AuditTarget
from apps.administration.services import AuditService
from apps.administration.services.audit_service import person_label
from apps.common.api_response_builder import ApiResponse
from apps.common.custom_pagination import StandardResultsPagination
from apps.common.permissions import IsAdmin, IsCustomer, IsOwnerOrAdmin
from ..models import CustomerProfile
from ..serializers import CustomerProfileSerializer
from ..services import CustomerProfileService


class CustomerProfileListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsCustomer()]
        return [IsAdmin()]

    def post(self, request):
        serializer = CustomerProfileSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        service = CustomerProfileService(request.user)
        profile = service.complete_customer_profile(serializer.validated_data)
        return ApiResponse.success(
            message="Customer Profile Completed Successfully",
            data=CustomerProfileSerializer(profile).data,
            status_code=status.HTTP_201_CREATED,
        )

    def get(self, request):
        queryset = CustomerProfileService.list_all_customer_profiles()
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = CustomerProfileSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class CustomerProfileDetailView(APIView):
    permission_classes = [IsOwnerOrAdmin]

    def get(self, request, id):
        service = CustomerProfileService(request.user)
        profile = service.get_customer_profile(id)
        return ApiResponse.success(data=CustomerProfileSerializer(profile).data)

    def patch(self, request, id):
        service = CustomerProfileService(request.user)
        profile = service.get_customer_profile(id)

        serializer = CustomerProfileSerializer(
            profile, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        profile = service.update_customer_profile_by_id(id, serializer.validated_data)
        AuditService.record_if_admin(
            request,
            AuditAction.PROFILE_UPDATED,
            AuditTarget.CUSTOMER_PROFILE,
            profile,
            metadata={"fields": sorted(serializer.validated_data)},
        )
        return ApiResponse.success(
            message="Customer profile updated.",
            data=CustomerProfileSerializer(profile).data,
        )

    def delete(self, request, id):
        service = CustomerProfileService(request.user)
        label = person_label(service.get_customer_profile(id))
        service.delete_customer_profile_by_id(id)
        AuditService.record_if_admin(
            request, AuditAction.PROFILE_DELETED, AuditTarget.CUSTOMER_PROFILE, id, target_label=label
        )
        return ApiResponse.success(message="Customer profile deleted.", data=None)


CustomerProfileView = CustomerProfileListCreateView