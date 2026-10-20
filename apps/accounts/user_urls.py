from django.urls import path
from .views.admin_user_view import UserListView, UserStatusView

urlpatterns = [
    path("", UserListView.as_view(), name="user-list"),
    path("<int:id>/", UserStatusView.as_view(), name="user-status"),
]
