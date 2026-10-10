from rest_framework_simplejwt.views import TokenRefreshView

from apps.common.api_response_builder import ApiResponse


class CustomTokenRefreshView(TokenRefreshView):
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        return ApiResponse.success(
            message="Token refreshed successfully.",
            data=response.data,
        )