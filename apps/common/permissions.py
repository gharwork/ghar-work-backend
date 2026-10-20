from rest_framework.permissions import BasePermission
from apps.common.constants import RoleEnum


class IsAdmin(BasePermission):
    message = "Only admins can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role
            and request.user.role.role_key == RoleEnum.ADMIN
        )


class IsCustomer(BasePermission):
    message = "Only customers can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role
            and request.user.role.role_key == RoleEnum.CUSTOMER
        )


class IsWorker(BasePermission):
    message = "Only workers can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role
            and request.user.role.role_key == RoleEnum.WORKER
        )


class IsOwnerOrAdmin(BasePermission):
    message = "You do not have permission to access this resource."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.role and request.user.role.role_key == RoleEnum.ADMIN:
            return True
        user_id = getattr(obj, "user_id", None)
        if user_id is not None:
            return user_id == request.user.id
        user = getattr(obj, "user", None)
        if user is not None:
            return user == request.user or getattr(user, "id", None) == request.user.id
        return False