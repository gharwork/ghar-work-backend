from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated, AllowAny

from .models import ServiceCategory
from .serializers import ServiceCategorySerializer

class ServiceCategoryListView(ListAPIView):
    permission_classes = [AllowAny]
    queryset = ServiceCategory.objects.filter(is_active=True)
    serializer_class = ServiceCategorySerializer