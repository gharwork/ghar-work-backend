from django.urls import path

from apps.profiles.views import CustomerProfileView, SetRoleView, WorkerProfileView

urlpatterns = [
    path("role/", SetRoleView.as_view(), name="set-role"),
    
    path("customer/", CustomerProfileView.as_view(), name="customer-profile"),
    path("customer/<int:profile_id>/", CustomerProfileView.as_view(), name="customer-profile-detail"),
    
    path("worker/", WorkerProfileView.as_view(), name="worker-profile"),
    path("worker/<int:profile_id>/", WorkerProfileView.as_view(), name="worker-profile-detail")
]