from django.contrib import admin

from django.urls import (
    include,
    path,
)

from rest_framework_simplejwt.views import (
    TokenRefreshView,
)


urlpatterns = [

    # Django admin
    path(
        "admin/",
        admin.site.urls,
    ),

    # GharWork authentication
    path(
        "api/v1/auth/",
        include(
            "apps.accounts.urls"
        ),
    ),

    # JWT refresh
    path(
        "api/v1/auth/token/refresh/",
        TokenRefreshView.as_view(),
        name="token-refresh",
    ),
]