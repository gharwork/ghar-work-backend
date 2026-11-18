from django.contrib.auth import get_user_model
from rest_framework.generics import ListAPIView
from rest_framework.views import APIView
from apps.common.permissions import IsAdmin
from ..serializers import AdminUserSerializer, SetUserActiveStatusSerializer
from apps.accounts.services.user_service import UserService
from apps.administration.models import AuditAction, AuditTarget
from apps.administration.services import AuditService
from apps.common.api_response_builder import ApiResponse
from rest_framework import status


User = get_user_model()


class UserListView(ListAPIView):
    permission_classes = [IsAdmin]
    serializer_class = AdminUserSerializer

    def get_queryset(self):
        is_active = self.request.query_params.get("is_active")
        role = self.request.query_params.get("role")
        if role:
            role = role.strip().upper()
        return UserService.list_all_users(
            role_key=role,
            is_active=(is_active.lower() == "true") if is_active is not None else None,
            search=self.request.query_params.get("search"),
        )


class UserStatusView(APIView):
    permission_classes = [IsAdmin]

    def patch(self, request, id):
        serializer = SetUserActiveStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_active = serializer.validated_data["is_active"]

        service = UserService(request.user)
        try:
            user = service.update_user_active_status_by_id(id, is_active)
        except User.DoesNotExist:
            return ApiResponse.error(message="User Not Found.", status_code=status.HTTP_404_NOT_FOUND)
        except PermissionError as e:
            return ApiResponse.error(message=str(e), status_code=status.HTTP_403_FORBIDDEN)

        AuditService.record(
            request,
            AuditAction.USER_ACTIVATED if is_active else AuditAction.USER_DEACTIVATED,
            AuditTarget.USER,
            user,
            note=serializer.validated_data.get("reason", ""),
        )
        return ApiResponse.success(
            message="User Activated." if is_active else "User Deactivated.",
            data=AdminUserSerializer(user).data,
        )


AdminUserListView = UserListView
AdminUserStatusView = UserStatusView
