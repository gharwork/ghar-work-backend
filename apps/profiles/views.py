from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from apps.common.api_response_builder import ApiResponse

from apps.profiles.models import CustomerProfile

from .serializers import (
    SetRoleSerializer,
    CustomerProfileSerializer,
    WorkerProfileSerializer,
)
from .services import ProfileService
from apps.accounts.serializers import UserSerializer


class SetRoleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        profile_service_instance = ProfileService(request.user)

        # VALIDATE WHAT'S INSIDE THE BODY
        serializer = SetRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # GET THE ROLE FROM THE BODY
        role = serializer.validated_data["role_key"]

        try:
            user = profile_service_instance.set_user_role(role)
            return ApiResponse.success(
                message="Role updated successfully",
                data=UserSerializer(user).data,
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e))


class CustomerProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # PROFILE SERVICE INSTANCE
        profile_service_instance = ProfileService(request.user)

        serializer = CustomerProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            profile = profile_service_instance.complete_customer_profile(
                serializer.validated_data
            )
            return ApiResponse.success(
                message="Customer Profile Completed Successfully",
                data=CustomerProfileSerializer(profile).data,
                status_code=status.HTTP_201_CREATED
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_400_BAD_REQUEST)
    def get(self, request):
        try:
            profile = CustomerProfile.objects.get(user=request.user)
            return ApiResponse.success(
                message="Customer Profile Retrieved Successfully",
                data=CustomerProfileSerializer(profile).data,
                status_code=status.HTTP_200_OK
            )
        except CustomerProfile.DoesNotExist:
            return ApiResponse.error(
                message="Customer Profile does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

class CustomerProfileDetailView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request, profile_id):
        profile_service_instance = ProfileService(request.user)
        try:
            profile = profile_service_instance.get_customer_profile_by_id(profile_id)
            return ApiResponse.success(
                message="Customer Profile Retrieved Successfully",
                data=CustomerProfileSerializer(profile).data,
                status_code=status.HTTP_200_OK
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_404_NOT_FOUND)
        
    def patch(self, request, profile_id):
        profile_service_instance = ProfileService(request.user)
        serializer = CustomerProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        try:
            profile = profile_service_instance.update_customer_profile(profile_id, serializer.validated_data)
            return ApiResponse.success(
                message="Customer Profile Updated Successfully",
                data=CustomerProfileSerializer(profile).data,
                status_code=status.HTTP_200_OK
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_400_BAD_REQUEST)
        except PermissionError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_403_FORBIDDEN)

    def delete(self, request, profile_id):
        profile_service_instance = ProfileService(request.user)
        try:
            profile_service_instance.delete_customer_profile(profile_id)
            return ApiResponse.success(
                message="Customer Profile Deleted Successfully",
                status_code=status.HTTP_200_OK
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_404_NOT_FOUND)
        except PermissionError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_403_FORBIDDEN)


class WorkerProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        # PROFILE SERVICE INSTANCE
        profile_service_instance = ProfileService(request.user)

        serializer = WorkerProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            profile = profile_service_instance.complete_worker_profile(
                serializer.validated_data
            )
            return ApiResponse.success(
                message="Worker Profile Completed Successfully",
                data=WorkerProfileSerializer(profile).data,
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e),status_code=status.HTTP_400_BAD_REQUEST)
    
    def get(self, request):
        try:
            profile = request.user.worker_profile
            return ApiResponse.success(
                message="Worker Profile Retrieved Successfully",
                data=WorkerProfileSerializer(profile).data,
                status_code=status.HTTP_200_OK
            )
        except AttributeError:
            return ApiResponse.error(
                message="Worker Profile does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
    
class WorkerProfileDetailView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request, profile_id):
        try:
            profile = request.user.worker_profile
            if profile.id != profile_id:
                return ApiResponse.error(
                    message="You do not have permission to view this profile.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            return ApiResponse.success(
                message="Worker Profile Retrieved Successfully",
                data=WorkerProfileSerializer(profile).data,
                status_code=status.HTTP_200_OK
            )
        except AttributeError:
            return ApiResponse.error(
                message="Worker Profile does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        
    def patch(self, request, profile_id):
        serializer = WorkerProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        try:
            profile = request.user.worker_profile
            if profile.id != profile_id:
                return ApiResponse.error(
                    message="You do not have permission to update this profile.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            for field, value in serializer.validated_data.items():
                setattr(profile, field, value)
            profile.save(update_fields=list(serializer.validated_data.keys()) + ["updated_at"])
            return ApiResponse.success(
                message="Worker Profile Updated Successfully",
                data=WorkerProfileSerializer(profile).data,
                status_code=status.HTTP_200_OK
            )
        except AttributeError:
            return ApiResponse.error(
                message="Worker Profile does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
    
    def delete(self, request, profile_id):
        try:
            profile = request.user.worker_profile
            if profile.id != profile_id:
                return ApiResponse.error(
                    message="You do not have permission to delete this profile.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            profile.delete()
            return ApiResponse.success(
                message="Worker Profile Deleted Successfully",
                status_code=status.HTTP_200_OK
            )
        except AttributeError:
            return ApiResponse.error(
                message="Worker Profile does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        
