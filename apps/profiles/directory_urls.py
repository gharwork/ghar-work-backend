from django.urls import path
from .views.home_view import HomeDirectory

from .views.directory_view import (
    DirectoryCategoryListView,
    DirectoryWorkerContactView,
    DirectoryWorkerDetailView,
    DirectoryWorkerListView,
)

urlpatterns = [
    path("home/", HomeDirectory.as_view()),
    path("categories/", DirectoryCategoryListView.as_view(), name="directory-categories"),
    path("workers/", DirectoryWorkerListView.as_view(), name="directory-workers"),
    path("workers/<int:id>/", DirectoryWorkerDetailView.as_view(), name="directory-worker-detail"),
    path(
        "workers/<int:id>/contact/",
        DirectoryWorkerContactView.as_view(),
        name="directory-worker-contact",
    ),
]
