from django.db import connection
from django.db.utils import OperationalError
from django.conf import settings
from django.contrib import admin

from django.http import JsonResponse
from django.urls import (
    include,
    path,
)

from rest_framework_simplejwt.views import (
    TokenRefreshView,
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


urlpatterns = [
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
    # JWT refresh
    path(
        "api/v1/auth/token/refresh/",
        TokenRefreshView.as_view(),
        name="token-refresh",
    ),
    # Roles
    path("api/v1/roles/", include("apps.roles.urls"), name="roles"),
    # Profiles
    path("api/v1/profiles/", include("apps.profiles.urls"), name="profiles"),
    # Categories
    path("api/v1/categories/", include("apps.categories.urls"), name="categories"),
]
