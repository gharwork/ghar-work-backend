from django.urls import path

from .views import (
    AdminUserListView,
    AdminUserStatusView,
    CurrentUserView,
    CustomTokenRefreshView,
    GoogleAuthView,
    LogoutView,
    PhoneOTPRequestView,
    PhoneOTPVerifyView,
    SetRoleView,
)

urlpatterns = [
    # Phone authentication
    path("phone/request-otp/", PhoneOTPRequestView.as_view(), name="phone-request-otp"),
    path("phone/verify-otp/", PhoneOTPVerifyView.as_view(), name="phone-verify-otp"),

    # Google authentication
    path("google/", GoogleAuthView.as_view(), name="google-auth"),

    # Role, current user, session
    path("role/", SetRoleView.as_view(), name="set-role"),
    path("me/", CurrentUserView.as_view(), name="current-user"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("token/refresh/", CustomTokenRefreshView.as_view(), name="token-refresh"),

    # Admin
    path("admin/user/", AdminUserListView.as_view(), name="admin-user-list"),
    path("admin/user/<int:id>/status/", AdminUserStatusView.as_view(), name="admin-user-status"),
]