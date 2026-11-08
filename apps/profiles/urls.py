from django.urls import path

from .views import (
    CustomerProfileDetailView,
    CustomerProfileListCreateView,
    NearbyWorkersView,
    WorkerProfileDetailView,
    WorkerProfileListCreateView,
)

urlpatterns = [
    # CUSTOMERS
    path(
        "customers/",
        CustomerProfileListCreateView.as_view(),
        name="customer-profile-list-create",
    ),
    path(
        "customers/<int:id>/",
        CustomerProfileDetailView.as_view(),
        name="customer-profile-detail",
    ),
    # WORKERS
    path(
        "workers/nearby/",
        NearbyWorkersView.as_view(),
        name="worker-profile-nearby",
    ),
    path(
        "workers/",
        WorkerProfileListCreateView.as_view(),
        name="worker-profile-list-create",
    ),
    path(
        "workers/<int:id>/",
        WorkerProfileDetailView.as_view(),
        name="worker-profile-detail",
    ),
]
