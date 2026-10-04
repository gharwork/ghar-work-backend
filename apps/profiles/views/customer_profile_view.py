from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from apps.common.api_response_builder import ApiResponse
from ..models import CustomerProfile
from ..serializers import CustomerProfileSerializer
from ..services import CustomerProfileService


class CustomerProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CustomerProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        service = CustomerProfileService(request.user)
        try:
            profile = service.complete_customer_profile(serializer.validated_data)
            return ApiResponse.success(
                message="Customer Profile Completed Successfully",
                data=CustomerProfileSerializer(profile).data,
            )
        except ValueError as e:
            return ApiResponse.error(message=str(e))

    def get(self, request):
        try:
            profile = CustomerProfile.objects.get(user=request.user)
            return ApiResponse.success(data=CustomerProfileSerializer(profile).data)
        except CustomerProfile.DoesNotExist:
            return ApiResponse.error(message="Customer Profile does not exist.", status_code=status.HTTP_404_NOT_FOUND)


class CustomerProfileDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id):
        try:
            profile = CustomerProfileService.get_customer_profile_by_id(id)
        except CustomerProfile.DoesNotExist:
            return ApiResponse.error(message="Customer profile not found.", status_code=status.HTTP_404_NOT_FOUND)

        if profile.user_id != request.user.id:
            return ApiResponse.error(message="You do not have permission to view this profile.", status_code=status.HTTP_403_FORBIDDEN)

        return ApiResponse.success(data=CustomerProfileSerializer(profile).data)

    def patch(self, request, id):
        serializer = CustomerProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        service = CustomerProfileService(request.user)
        try:
            profile = service.update_customer_profile_by_id(id, serializer.validated_data)
        except CustomerProfile.DoesNotExist:
            return ApiResponse.error(message="Customer profile not found.", status_code=status.HTTP_404_NOT_FOUND)
        except PermissionError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_403_FORBIDDEN)

        return ApiResponse.success(message="Customer profile updated.", data=CustomerProfileSerializer(profile).data)

    def delete(self, request, id):
        service = CustomerProfileService(request.user)
        try:
            service.delete_customer_profile_by_id(id)
        except CustomerProfile.DoesNotExist:
            return ApiResponse.error(message="Customer profile not found.", status_code=status.HTTP_404_NOT_FOUND)
        except PermissionError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_403_FORBIDDEN)

        return ApiResponse.success(message="Customer profile deleted.", data=None)