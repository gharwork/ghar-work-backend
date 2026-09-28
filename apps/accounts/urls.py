from django.urls import path

from .views import (
    CurrentUserView,
    GoogleAuthView,
    LogoutView,
    PhoneOTPRequestView,
    PhoneOTPVerifyView,
)


urlpatterns = [

    # Phone authentication
    path(
        "phone/request-otp/",
        PhoneOTPRequestView.as_view(),
        name="phone-request-otp",
    ),

    path(
        "phone/verify-otp/",
        PhoneOTPVerifyView.as_view(),
        name="phone-verify-otp",
    ),

    # Google authentication
    path(
        "google/",
        GoogleAuthView.as_view(),
        name="google-auth",
    ),

    # Current authenticated user
    path(
        "me/",
        CurrentUserView.as_view(),
        name="current-user",
    ),

    # Logout
    path(
        "logout/",
        LogoutView.as_view(),
        name="logout",
    ),
]