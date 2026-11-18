from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.administration.models import AuditAction, AuditTarget
from apps.administration.services import AuditService
from apps.administration.services.audit_service import person_label
from apps.common.api_response_builder import ApiResponse
from apps.common.constants import RoleEnum
from apps.common.custom_pagination import StandardResultsPagination
from apps.common.permissions import IsAdmin, IsOwnerOrAdmin, IsWorker
from ..models import WorkerProfile
from ..serializers import (
    PublicWorkerProfileSerializer,
    WorkerProfileSerializer,
)
from ..services import WorkerProfileService


class WorkerProfileListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsWorker()]
        return [IsAdmin()]

    def post(self, request):
        # Validate a repeated setup submission against its existing owner profile.
        # This excludes the owner's own CNIC from the uniqueness check.
        existing = WorkerProfile.objects.filter(user=request.user).first()
        serializer = WorkerProfileSerializer(existing, data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        service = WorkerProfileService(request.user)
        profile = service.complete_worker_profile(serializer.validated_data)
        return ApiResponse.success(
            message="Worker Profile Completed Successfully",
            data=WorkerProfileSerializer(profile).data,
            status_code=status.HTTP_201_CREATED,
        )

    def get(self, request):
        category = request.query_params.get("category")
        if category:
            category = category.strip().upper()
        is_verified = request.query_params.get("is_verified")
        is_verified_bool = (is_verified.lower() == "true") if is_verified is not None else None

        queryset = WorkerProfileService.list_all_worker_profiles(
            service_category=category,
            is_verified=is_verified_bool,
        )
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = WorkerProfileSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class WorkerProfileDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsOwnerOrAdmin()]

    def get(self, request, id):
        profile, is_full = WorkerProfileService.get_public_or_full_worker_profile(request.user, id)
        if is_full:
            return ApiResponse.success(data=WorkerProfileSerializer(profile).data)
        return ApiResponse.success(data=PublicWorkerProfileSerializer(profile).data)

    def patch(self, request, id):
        if "is_verified_worker" in request.data:
            if not (
                request.user
                and request.user.is_authenticated
                and request.user.role
                and request.user.role.role_key == RoleEnum.ADMIN
            ):
                return ApiResponse.error(
                    message="Only admins can change verification status.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )

        service = WorkerProfileService(request.user)
        profile = service.get_worker_profile(id)

        serializer = WorkerProfileSerializer(
            profile, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        profile = service.update_worker_profile_by_id(id, serializer.validated_data)
        action = AuditAction.PROFILE_UPDATED
        if "is_verified_worker" in serializer.validated_data:
            verified = profile.is_verified_worker
            action = AuditAction.WORKER_VERIFIED if verified else AuditAction.WORKER_UNVERIFIED
        AuditService.record_if_admin(
            request,
            action,
            AuditTarget.WORKER_PROFILE,
            profile,
            metadata={"fields": sorted(serializer.validated_data)},
        )
        return ApiResponse.success(
            message="Worker profile updated.",
            data=WorkerProfileSerializer(profile).data,
        )

    def delete(self, request, id):
        service = WorkerProfileService(request.user)
        label = person_label(service.get_worker_profile(id))
        service.delete_worker_profile_by_id(id)
        AuditService.record_if_admin(
            request, AuditAction.PROFILE_DELETED, AuditTarget.WORKER_PROFILE, id, target_label=label
        )
        return ApiResponse.success(message="Worker profile deleted.", data=None)


class NearbyWorkersView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        lat = request.query_params.get("latitude")
        lon = request.query_params.get("longitude")

        # Fallback to customer's saved profile coordinates if authenticated and not passed explicitly
        if (not lat or not lon) and request.user and request.user.is_authenticated:
            try:
                cp = request.user.customer_profile
                if cp and cp.latitude is not None and cp.longitude is not None:
                    lat = cp.latitude
                    lon = cp.longitude
            except Exception:
                pass

        if not lat or not lon:
            return ApiResponse.error(
                message="Latitude and longitude are required to search nearby workers.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        try:
            latitude = float(lat)
            longitude = float(lon)
        except (ValueError, TypeError):
            return ApiResponse.error(
                message="Invalid latitude or longitude values.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        radius = request.query_params.get("radius_km") or request.query_params.get("radius", "5")
        try:
            radius_km = float(radius)
            if radius_km <= 0:
                radius_km = 5.0
        except (ValueError, TypeError):
            radius_km = 5.0

        category = request.query_params.get("category")

        workers = WorkerProfileService.find_nearby_workers(
            latitude=latitude,
            longitude=longitude,
            category=category,
            radius_km=radius_km,
        )

        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(workers, request)
        serializer = PublicWorkerProfileSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


WorkerProfileView = WorkerProfileListCreateView
