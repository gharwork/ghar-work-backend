from django.urls import path

from apps.categories.views import ServiceCategoryListView


urlpatterns = [path("service-categories/", ServiceCategoryListView.as_view(), name="service-categories")]