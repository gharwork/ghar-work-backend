from django.urls import path

from .views import (
    AdminCustomerProfileListView,
    AdminDeleteCustomerProfileView,
    AdminDeleteWorkerProfileView,
    AdminVerifyWorkerView,
    AdminWorkerProfileListView,
    CustomerProfileDetailView,
    CustomerProfileView,
    WorkerProfileDetailView,
    WorkerProfileView,
)

urlpatterns = [
    # CUSTOMER
    path("customer/", CustomerProfileView.as_view(), name="customer-profile"),
    path(
        "customer/<int:id>/",
        CustomerProfileDetailView.as_view(),
        name="customer-profile-detail",
    ),
    # WORKER
    path("worker/", WorkerProfileView.as_view(), name="worker-profile"),
    path(
        "worker/<int:id>/",
        WorkerProfileDetailView.as_view(),
        name="worker-profile-detail",
    ),
    # ADMIN WORKER URLS
    path(
        "admin/worker/", AdminWorkerProfileListView.as_view(), name="admin-worker-list"
    ),
    path(
        "admin/worker/<int:id>/",
        AdminDeleteWorkerProfileView.as_view(),
        name="admin-worker-delete",
    ),
    path(
        "admin/worker/<int:id>/verify/",
        AdminVerifyWorkerView.as_view(),
        name="admin-worker-verify",
    ),
    # ADMIIN CUSTOMER URLS
    path(
        "admin/customer/",
        AdminCustomerProfileListView.as_view(),
        name="admin-customer-list",
    ),
    path(
        "admin/customer/<int:id>/",
        AdminDeleteCustomerProfileView.as_view(),
        name="admin-customer-delete",
    ),
]
