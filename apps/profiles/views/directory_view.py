from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.api_response_builder import ApiResponse
from apps.common.custom_pagination import StandardResultsPagination
from apps.common.permissions import IsCustomer, IsWorker
from ..directory_serializers import (
    DirectoryCategorySerializer,
    DirectoryProfileSerializer,
    DirectoryServiceCardSerializer,
    WorkerServiceSerializer,
)
from ..services.catalog_service import WorkerCatalogService
from ..services.directory_service import DirectoryService


class WorkerServiceListCreateView(APIView):
    permission_classes = [IsWorker]

    def get(self, request):
        services = WorkerCatalogService(request.user).list_services()
        return ApiResponse.success(data=WorkerServiceSerializer(services, many=True).data)

    def post(self, request):
        serializer = WorkerServiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = WorkerCatalogService(request.user).create_service(serializer.validated_data)
        return ApiResponse.success(
            message="Service added.",
            data=WorkerServiceSerializer(service).data,
            status_code=status.HTTP_201_CREATED,
        )


class WorkerServiceDetailView(APIView):
    permission_classes = [IsWorker]

    def patch(self, request, id):
        catalog = WorkerCatalogService(request.user)
        current = catalog.list_services().filter(pk=id).first()
        serializer = WorkerServiceSerializer(current, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        service = catalog.update_service(id, serializer.validated_data)
        return ApiResponse.success(
            message="Service updated.", data=WorkerServiceSerializer(service).data
        )

    def delete(self, request, id):
        WorkerCatalogService(request.user).delete_service(id)
        return ApiResponse.success(message="Service removed.", data=None)


class DirectoryCategoryListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        categories = DirectoryService.categories()
        return ApiResponse.success(data=DirectoryCategorySerializer(categories, many=True).data)


class DirectoryWorkerListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        services = DirectoryService.search(request.query_params)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(services, request)
        return paginator.get_paginated_response(
            DirectoryServiceCardSerializer(page, many=True).data
        )


class DirectoryWorkerDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id):
        profile = DirectoryService.public_profile(id)
        return ApiResponse.success(data=DirectoryProfileSerializer(profile).data)


class DirectoryWorkerContactView(APIView):
    permission_classes = [IsCustomer]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "contact_reveal"

    def post(self, request, id):
        phone = DirectoryService.reveal_contact(request.user, id)
        return ApiResponse.success(data={"phone": phone})
