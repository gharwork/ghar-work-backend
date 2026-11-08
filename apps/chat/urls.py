from django.urls import path
from . import views

urlpatterns = [
    path("bootstrap/", views.Bootstrap.as_view()),
    path("bookings/<int:booking_id>/authorize/", views.Authorize.as_view()),
    path("bookings/<int:booking_id>/sessions/<str:session_id>/", views.Registry.as_view()),
    path("bookings/<int:booking_id>/history/challenge/", views.Challenge.as_view()),
    path("bookings/<int:booking_id>/history/authorize/", views.HistoryAuthorize.as_view()),
    path("bookings/<int:booking_id>/history/<str:action>/", views.History.as_view()),
]
