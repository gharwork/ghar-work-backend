from django.urls import path
from .location_view import BookingLocationView

from apps.bookings.views import (
    BookingAcceptView,
    BookingAvailableActionsView,
    BookingCancelRequestResolveView,
    BookingCancelView,
    BookingCompleteView,
    BookingDeclineView,
    BookingDetailView,
    BookingListView,
)

urlpatterns = [
    path("<int:id>/live-location/", BookingLocationView.as_view()),
    path("", BookingListView.as_view(), name="booking-list"),
    path("<int:id>/", BookingDetailView.as_view(), name="booking-detail"),
    path("<int:id>/accept/", BookingAcceptView.as_view(), name="booking-accept"),
    path("<int:id>/decline/", BookingDeclineView.as_view(), name="booking-decline"),
    path("<int:id>/cancel/", BookingCancelView.as_view(), name="booking-cancel"),
    path(
        "<int:id>/cancel-request/resolve/",
        BookingCancelRequestResolveView.as_view(),
        name="booking-cancel-request-resolve",
    ),
    path("<int:id>/complete/", BookingCompleteView.as_view(), name="booking-complete"),
    path(
        "<int:id>/available-actions/",
        BookingAvailableActionsView.as_view(),
        name="booking-available-actions",
    ),
]
