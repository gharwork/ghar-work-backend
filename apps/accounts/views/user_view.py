from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from apps.common.api_response_builder import ApiResponse
from ..serializers import UserSerializer


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return ApiResponse.success(
            message="Current user retrieved successfully.",
            data=UserSerializer(request.user).data,
        )