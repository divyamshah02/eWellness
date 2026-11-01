from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import BookingViewSet

router = SimpleRouter()
router.register(r'booking-api', BookingViewSet, basename='booking-api')

urlpatterns = [
    path('', include(router.urls)),
]
