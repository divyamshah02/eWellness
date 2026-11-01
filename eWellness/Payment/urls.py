from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import PaymentViewSet

router = SimpleRouter()
router.register(r'payment-api', PaymentViewSet, basename='payment-api')

urlpatterns = [
    path('', include(router.urls)),
]
