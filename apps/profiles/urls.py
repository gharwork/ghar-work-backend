from django.urls import path

from .views import (
    CustomerProfileView,
    WorkerProfileView,
    WorkerProfileDetailView,
    CustomerProfileDetailView,
    AdminCustomerProfileListView,
    AdminWorkerProfileListView,
)

urlpatterns = [
    path("customer/", CustomerProfileView.as_view(), name="customer-profile"),
    path(
        "customer/<int:id>/",
        CustomerProfileDetailView.as_view(),
        name="customer-profile-detail",
    ),
    
    path("worker/", WorkerProfileView.as_view(), name="worker-profile"),
    path(
        "worker/<int:id>/",
        WorkerProfileDetailView.as_view(),
        name="worker-profile-detail",
    ),
    
    path(
        "admin/worker/", AdminWorkerProfileListView.as_view(), name="admin-worker-list"
    ),
    path(
        "admin/customer/",
        AdminCustomerProfileListView.as_view(),
        name="admin-customer-list",
    ),
]
