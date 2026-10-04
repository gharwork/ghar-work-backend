from rest_framework.generics import ListAPIView
from apps.common.permissions import IsAdmin
from ..serializers import CustomerProfileSerializer, WorkerProfileSerializer
from ..services import CustomerProfileService, WorkerProfileService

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


class AdminCustomerProfileListView(ListAPIView):
    permission_classes = [IsAdmin]
    serializer_class = CustomerProfileSerializer

    def get_queryset(self):
        return CustomerProfileService.list_all_customer_profiles(city=self.request.query_params.get("city"))