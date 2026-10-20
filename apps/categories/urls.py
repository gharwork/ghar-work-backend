from django.urls import path

from apps.categories.views import ServiceCategoryListView


urlpatterns = [path("", ServiceCategoryListView.as_view(), name="service-categories")]