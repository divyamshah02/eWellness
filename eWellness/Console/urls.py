from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    ConsoleAppointmentViewSet, ConsoleApprovalViewSet, ConsoleBookingViewSet, ConsoleCancellationViewSet,
    ConsoleDashboardViewSet, ConsoleEventViewSet,
    ConsoleFinanceViewSet, ConsoleImportViewSet, ConsolePartnerViewSet, ConsolePeopleViewSet, ConsoleSettingsViewSet,
    ConsoleVendorViewSet,
)

router = SimpleRouter()
router.register(r'console-dashboard-api', ConsoleDashboardViewSet, basename='console-dashboard-api')
router.register(r'console-appointment-api', ConsoleAppointmentViewSet, basename='console-appointment-api')
router.register(r'console-booking-api', ConsoleBookingViewSet, basename='console-booking-api')
router.register(r'console-finance-api', ConsoleFinanceViewSet, basename='console-finance-api')
router.register(r'console-cancellation-api', ConsoleCancellationViewSet, basename='console-cancellation-api')
router.register(r'console-people-api', ConsolePeopleViewSet, basename='console-people-api')
router.register(r'console-vendor-api', ConsoleVendorViewSet, basename='console-vendor-api')
router.register(r'console-approval-api', ConsoleApprovalViewSet, basename='console-approval-api')
router.register(r'console-partner-api', ConsolePartnerViewSet, basename='console-partner-api')
router.register(r'console-settings-api', ConsoleSettingsViewSet, basename='console-settings-api')
router.register(r'console-import-api', ConsoleImportViewSet, basename='console-import-api')
router.register(r'console-event-api', ConsoleEventViewSet, basename='console-event-api')

urlpatterns = [
    path('', include(router.urls)),
]
