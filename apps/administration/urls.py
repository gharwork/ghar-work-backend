from django.urls import path

from . import views
from .views.site_theme import AdminThemeView
from .views.posting_access import PostingAccessView
from .views.worker_award import WorkerAward
from .views.listing_review import JobReview, ServiceQueue, ServiceReview

urlpatterns = [
    path("workers/<int:id>/award/", WorkerAward.as_view()),
    path("users/<int:id>/job-posting/", PostingAccessView.as_view()),
    path("settings/theme/", AdminThemeView.as_view(), name="admin-site-theme"),
    path("job-listings/<int:id>/review/", JobReview.as_view()),
    path("worker-services/", ServiceQueue.as_view()),
    path("worker-services/<int:id>/review/", ServiceReview.as_view()),
    path("auth/login/", views.AdminLoginView.as_view(), name="admin-login"),
    path("stats/", views.DashboardStatsView.as_view(), name="admin-stats"),
    path("audit-logs/", views.AuditLogListView.as_view(), name="admin-audit-logs"),
    path("categories/", views.CategoryListCreateView.as_view(), name="admin-categories"),
    path("categories/<int:id>/", views.CategoryDetailView.as_view(), name="admin-category-detail"),
    path("bookings/", views.AdminBookingListView.as_view(), name="admin-bookings"),
    path(
        "bookings/<int:id>/resolve-cancel/",
        views.AdminBookingResolveView.as_view(),
        name="admin-booking-resolve",
    ),
    path("job-listings/", views.AdminJobListingListView.as_view(), name="admin-job-listings"),
    path(
        "job-listings/<int:id>/cancel/",
        views.AdminJobListingCancelView.as_view(),
        name="admin-job-listing-cancel",
    ),
    path("chat-reports/", views.AdminChatReportListView.as_view(), name="admin-chat-reports"),
    path(
        "chat-reports/<int:id>/resolve/",
        views.AdminChatReportResolveView.as_view(),
        name="admin-chat-report-resolve",
    ),
    path(
        "workers/<int:id>/verification/",
        views.AdminWorkerVerificationView.as_view(),
        name="admin-worker-verification",
    ),
]
