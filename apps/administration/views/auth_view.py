from django.contrib.auth.models import update_last_login
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.serializers import UserSerializer
from apps.accounts.services.auth_service import AuthService
from apps.common.api_response_builder import ApiResponse
from ..serializers import AdminLoginSerializer
from ..services.auth_service import AdminAuthService


class AdminLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "admin_login"

    def post(self, request):
        serializer = AdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = AdminAuthService.authenticate(**serializer.validated_data)
        update_last_login(None, user)
        return ApiResponse.success(
            message="Login successful.",
            data={
                "user": UserSerializer(user).data,
                "tokens": AuthService().create_tokens_for_user(user),
            },
        )
