from django.urls import path

from apps.job_listings.views import (
    WorkerJobListingDetailView,
    WorkerJobListingListView,
    WorkerJobListingSummaryView,
    WorkerProposalListView,
    WorkerProposalSubmitView,
    WorkerProposalWithdrawView,
)

urlpatterns = [
    path("job-listings/", WorkerJobListingListView.as_view(), name="worker-job-listing-list"),
    path("job-listings/summary/", WorkerJobListingSummaryView.as_view(), name="worker-job-listing-summary"),
    path("job-listings/<int:id>/", WorkerJobListingDetailView.as_view(), name="worker-job-listing-detail"),
    path("job-listings/<int:id>/proposals/", WorkerProposalSubmitView.as_view(), name="worker-proposal-submit"),
    path("proposals/", WorkerProposalListView.as_view(), name="worker-proposal-list"),
    path("proposals/<int:id>/withdraw/", WorkerProposalWithdrawView.as_view(), name="worker-proposal-withdraw"),
]
