from rest_framework.generics import ListAPIView
from apps.common.permissions import IsAdmin
from ..serializers import CustomerProfileSerializer, WorkerProfileSerializer
from ..services import CustomerProfileService, WorkerProfileService
from rest_framework.views import APIView
from ..serializers import AdminVerifyWorkerSerializer
from ..models import CustomerProfile,WorkerProfile
from apps.common.api_response_builder import ApiResponse
from rest_framework import status

# CUSTOMER PROFILE
class AdminCustomerProfileListView(ListAPIView):
    permission_classes = [IsAdmin]
    serializer_class = CustomerProfileSerializer

    def get_queryset(self):
        return CustomerProfileService.list_all_customer_profiles(city=self.request.query_params.get("city"))

class AdminDeleteCustomerProfileView(APIView):
    permission_classes = [IsAdmin]

    def delete(self, request, id):
        try:
            CustomerProfileService.admin_delete_customer_profile_by_id(id)
        except CustomerProfile.DoesNotExist:
            return ApiResponse.error(message="Customer profile not found.", status_code=status.HTTP_404_NOT_FOUND)

        return ApiResponse.success(message="Customer profile deleted by admin.", data=None)
 
# WORKER PROFILE
class AdminWorkerProfileListView(ListAPIView):
    permission_classes = [IsAdmin]
    serializer_class = WorkerProfileSerializer

    def get_queryset(self):
        is_verified = self.request.query_params.get("is_verified")
        return WorkerProfileService.list_all_worker_profiles(
            city=self.request.query_params.get("city"),
            category=self.request.query_params.get("category"),
            is_verified=(is_verified.lower() == "true") if is_verified is not None else None,
        )
   
class AdminVerifyWorkerView(APIView):
    permission_classes = [IsAdmin]
    
    def patch(self,request,id):
        serializer = AdminVerifyWorkerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_verified = serializer.validated_data["is_verified_worker"]
        
        try:
            profile = WorkerProfileService.admin_update_worker_verification_by_id(id,is_verified)
        except WorkerProfile.DoesNotExist:
            return ApiResponse.error(message="Worker profile not found.", status_code=status.HTTP_404_NOT_FOUND)
        
        return ApiResponse.success(
            message="Worker Verified Successfully." if is_verified else "Worker verification removed.",
            data=WorkerProfileSerializer(profile).data,
        )
    
class AdminDeleteWorkerProfileView(APIView):
    permission_classes = [IsAdmin]
    
    def delete(self, request, id):
        try:
            WorkerProfileService.admin_delete_worker_profile_by_id(id)
        except WorkerProfile.DoesNotExist:
            return ApiResponse.error(message="Worker profile not found.", status_code=status.HTTP_404_NOT_FOUND)

        return ApiResponse.success(message="Worker profile deleted by admin.", data=None)