from django.urls import path

from apps.roles.views import RoleListView

urlpatterns = [path("", RoleListView.as_view(), name="roles-list")]