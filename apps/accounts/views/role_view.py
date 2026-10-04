from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from apps.common.api_response_builder import ApiResponse
from apps.accounts.serializers import UserSerializer
from ...profiles.serializers import SetRoleSerializer
from ...profiles.services import RoleService


class SetRoleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SetRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = serializer.validated_data["role_key"]

        service = RoleService(request.user)
        try:
            user = service.set_user_role(role)
            return ApiResponse.success(message="Role updated successfully", data=UserSerializer(user).data)
        except ValueError as e:
            return ApiResponse.error(message=str(e))