from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import CustomerHomeViewSet

router = SimpleRouter()
router.register(r'customer-home-api', CustomerHomeViewSet, basename='customer-home-api')

urlpatterns = [
    path('', include(router.urls)),
]
