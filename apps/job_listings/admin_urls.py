from django.urls import path

from apps.job_listings.views import AdminJobListingListView

urlpatterns = [
    path("", AdminJobListingListView.as_view(), name="admin-job-listing-list"),
]
