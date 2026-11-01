from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    VendorAppointmentViewSet, VendorDashboardViewSet, VendorFinanceViewSet, VendorProfileViewSet, VendorServiceViewSet,
)

router = SimpleRouter()
router.register(r'vendor-dashboard-api', VendorDashboardViewSet, basename='vendor-dashboard-api')
router.register(r'vendor-appointment-api', VendorAppointmentViewSet, basename='vendor-appointment-api')
router.register(r'vendor-service-api', VendorServiceViewSet, basename='vendor-service-api')
router.register(r'vendor-profile-api', VendorProfileViewSet, basename='vendor-profile-api')
router.register(r'vendor-finance-api', VendorFinanceViewSet, basename='vendor-finance-api')

urlpatterns = [
    path('', include(router.urls)),
]
