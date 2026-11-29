from django.urls import path

from .views import (
    CustomerProfileDetailView,
    CustomerProfileListCreateView,
    NearbyWorkersView,
    WorkerProfileDetailView,
    WorkerProfileListCreateView,
)
from .views.directory_view import WorkerServiceDetailView, WorkerServiceListCreateView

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
    # WORKER SERVICES
    path(
        "worker-services/",
        WorkerServiceListCreateView.as_view(),
        name="worker-service-list-create",
    ),
    path(
        "worker-services/<int:id>/",
        WorkerServiceDetailView.as_view(),
        name="worker-service-detail",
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
