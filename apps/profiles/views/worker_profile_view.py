from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework import status
from apps.common.api_response_builder import ApiResponse
from ..models import WorkerProfile
from ..serializers import WorkerProfileSerializer
from ..services import WorkerProfileService


class WorkerProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = WorkerProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        service = WorkerProfileService(request.user)
        try:
            profile = service.complete_worker_profile(serializer.validated_data)
            return ApiResponse.success(
                message="Worker Profile Completed Successfully",
                data=WorkerProfileSerializer(profile).data,
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e))

    def get(self, request):
        try:
            profile = WorkerProfile.objects.get(user=request.user)
            return ApiResponse.success(data=WorkerProfileSerializer(profile).data)
        except WorkerProfile.DoesNotExist:
            return ApiResponse.error(message="Worker Profile does not exist.", status_code=status.HTTP_404_NOT_FOUND)


class WorkerProfileDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated()]

    def get(self, request, id):
        try:
            profile = WorkerProfileService.get_worker_profile_by_id(id)
        except WorkerProfile.DoesNotExist:
            return ApiResponse.error(message="Worker profile not found.", status_code=status.HTTP_404_NOT_FOUND)

        return ApiResponse.success(data=WorkerProfileSerializer(profile).data)

    def patch(self, request, id):
        serializer = WorkerProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        service = WorkerProfileService(request.user)
        try:
            profile = service.update_worker_profile_by_id(id, serializer.validated_data)
        except WorkerProfile.DoesNotExist:
            return ApiResponse.error(message="Worker profile not found.", status_code=status.HTTP_404_NOT_FOUND)
        except PermissionError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_403_FORBIDDEN)

        return ApiResponse.success(message="Worker profile updated.", data=WorkerProfileSerializer(profile).data)

    def delete(self, request, id):
        service = WorkerProfileService(request.user)
        try:
            service.delete_worker_profile_by_id(id)
        except WorkerProfile.DoesNotExist:
            return ApiResponse.error(message="Worker profile not found.", status_code=status.HTTP_404_NOT_FOUND)
        except PermissionError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_403_FORBIDDEN)

        return ApiResponse.success(message="Worker profile deleted.", data=None)