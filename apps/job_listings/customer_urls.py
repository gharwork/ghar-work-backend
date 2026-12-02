from django.urls import path
from .alert_views import CustomerAlerts, CustomerPushDevice, ReadCustomerAlert

from apps.job_listings.views import (
    CustomerJobListingCancelView,
    CustomerJobListingDetailView,
    CustomerJobListingListCreateView,
    CustomerJobListingProposalsView,
    CustomerJobListingRenewView,
    CustomerProposalApproveView,
)

urlpatterns = [
    path("job-alerts/", CustomerAlerts.as_view()),
    path("job-alerts/<int:id>/read/", ReadCustomerAlert.as_view()),
    path("push-device/", CustomerPushDevice.as_view()),
    path("job-listings/", CustomerJobListingListCreateView.as_view(), name="customer-job-listing-list-create"),
    path("job-listings/<int:id>/", CustomerJobListingDetailView.as_view(), name="customer-job-listing-detail"),
    path("job-listings/<int:id>/cancel/", CustomerJobListingCancelView.as_view(), name="customer-job-listing-cancel"),
    path("job-listings/<int:id>/renew/", CustomerJobListingRenewView.as_view(), name="customer-job-listing-renew"),
    path("job-listings/<int:id>/proposals/", CustomerJobListingProposalsView.as_view(), name="customer-job-listing-proposals"),
    path("proposals/<int:id>/approve/", CustomerProposalApproveView.as_view(), name="customer-proposal-approve"),
]
