from django.urls import path
from . import views


def conversation_routes(prefix):
    return [
        path(f"{prefix}/authorize/", views.Authorize.as_view()),
        path(f"{prefix}/sessions/<str:session_id>/", views.Registry.as_view()),
        path(f"{prefix}/sessions/<str:session_id>/peer/", views.Peer.as_view()),
        path(f"{prefix}/history/challenge/", views.Challenge.as_view()),
        path(f"{prefix}/history/authorize/", views.HistoryAuthorize.as_view()),
        path(f"{prefix}/history/<str:action>/", views.History.as_view()),
    ]


urlpatterns = [
    path("device/", views.Device.as_view()),
    path("bootstrap/", views.Bootstrap.as_view()),
    path("threads/", views.ThreadStart.as_view()),
    path("threads/<int:thread_id>/", views.ThreadDetail.as_view()),
    path("threads/<int:thread_id>/block/", views.ThreadBlock.as_view()),
    path("threads/<int:thread_id>/report/", views.ThreadReport.as_view()),
    path("threads/<int:thread_id>/hire/", views.ThreadHire.as_view()),
    *conversation_routes("bookings/<int:booking_id>"),
    *conversation_routes("threads/<int:thread_id>"),
]
