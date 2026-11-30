from django.db import connection
from django.db.utils import OperationalError
from django.conf import settings
from django.contrib import admin

from django.http import JsonResponse
from django.urls import (
    include,
    path,
)

def health_check(request):
    if request.method != "GET":
        return JsonResponse(
            {"detail": "Method not allowed."},
            status=405,
        )

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()

        return JsonResponse(
            {
                "status": "healthy",
                "environment": settings.ENVIRONMENT,
                "database": {
                    "status": "connected",
                },
            },
            status=200,
        )

    except OperationalError as exc:
        return JsonResponse(
            {
                "status": "unhealthy",
                "environment": settings.ENVIRONMENT,
                "database": {
                    "status": "disconnected",
                    "error": str(exc),
                },
            },
            status=503,
        )


from apps.accounts.views import PhoneOTPRequestView, PhoneOTPVerifyView
from apps.administration.views.site_theme import PublicThemeView


urlpatterns = [
    path("api/v1/site/theme/", PublicThemeView.as_view(), name="site-theme"),
    path("api/v1/phone/request-otp/", PhoneOTPRequestView.as_view()),
    path("api/v1/phone/verify-otp/", PhoneOTPVerifyView.as_view()),
    path("api/v1/chat/", include("apps.chat.urls")),
    path("api/v1/admin/", include("apps.administration.urls")),
    # Root endpoint
    path("", health_check, name="api-root"),
    # Django admin
    path(
        "admin/",
        admin.site.urls,
    ),
    # GharWork authentication
    path(
        "api/v1/auth/",
        include("apps.accounts.urls"),
    ),
    # Users (Admin)
    path(
        "api/v1/users/",
        include("apps.accounts.user_urls"),
    ),
    # Roles
    path("api/v1/roles/", include("apps.roles.urls"), name="roles"),
    # Profiles
    path("api/v1/profiles/", include("apps.profiles.urls"), name="profiles"),
    # Worker directory
    path("api/v1/directory/", include("apps.profiles.directory_urls")),
    # Categories
    path("api/v1/categories/", include("apps.categories.urls"), name="categories"),
    # Job Listings - Customer namespace
    path("api/v1/customer/", include("apps.job_listings.customer_urls")),
    # Job Listings - Worker namespace
    path("api/v1/worker/", include("apps.job_listings.worker_urls")),
    # Job Listings - Admin namespace
    path("api/v1/job-listings/", include("apps.job_listings.admin_urls")),
    # Bookings
    path("api/v1/bookings/", include("apps.bookings.urls"), name="bookings"),
]
