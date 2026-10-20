from django.urls import path

from apps.job_listings.views import (
    WorkerJobListingListView,
    WorkerProposalListView,
    WorkerProposalSubmitView,
    WorkerProposalWithdrawView,
)

urlpatterns = [
    path("job-listings/", WorkerJobListingListView.as_view(), name="worker-job-listing-list"),
    path("job-listings/<int:id>/proposals/", WorkerProposalSubmitView.as_view(), name="worker-proposal-submit"),
    path("proposals/", WorkerProposalListView.as_view(), name="worker-proposal-list"),
    path("proposals/<int:id>/withdraw/", WorkerProposalWithdrawView.as_view(), name="worker-proposal-withdraw"),
]
