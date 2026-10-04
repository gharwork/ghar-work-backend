from rest_framework.permissions import BasePermission


class IsAdmin(BasePermission):
    # Custom permission -- DRF calls has_permission() before the view's method runs.

    message = "Only admins can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role
            and request.user.role.role_key == "ADMIN"
        )