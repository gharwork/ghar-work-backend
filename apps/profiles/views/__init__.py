# apps/profiles/views/__init__.py
from .customer_profile_view import CustomerProfileView, CustomerProfileDetailView
from .worker_profile_view import WorkerProfileView, WorkerProfileDetailView
from .admin_profile_view import (
    AdminWorkerProfileListView,
    AdminCustomerProfileListView,
    AdminVerifyWorkerView,
    AdminDeleteWorkerProfileView,
    AdminDeleteCustomerProfileView,
)