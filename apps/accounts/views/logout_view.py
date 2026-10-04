from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from apps.common.api_response_builder import ApiResponse
from rest_framework import status


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")

        if not refresh_token:
            return ApiResponse.error(message="Refresh token is required.", status_code=status.HTTP_400_BAD_REQUEST)

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return ApiResponse.error(message="Invalid or expired refresh token.", status_code=status.HTTP_400_BAD_REQUEST)

        return ApiResponse.success(message="Logout successful.")