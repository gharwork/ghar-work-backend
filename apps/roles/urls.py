from django.urls import path

from apps.roles.views import RoleListView

urlpatterns = [path("roles/", RoleListView.as_view(), name="roles-list")]