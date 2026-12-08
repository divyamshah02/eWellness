from django.urls import path
from django.views.generic import RedirectView

from . import views

# Page urls are plain (no "-api" suffix). JSON endpoints live in each app's own urls.py.
urlpatterns = [
    path('', RedirectView.as_view(pattern_name='app', permanent=False), name='root'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('admin-login/', views.AdminLoginView.as_view(), name='admin-login'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('passcode/', views.PasscodeView.as_view(), name='passcode'),
    path('app/', views.AppRedirectView.as_view(), name='app'),
    path('not-accessible/', views.NotAccessibleView.as_view(), name='not-accessible'),

    # Public developer documentation for the vendor / third party push API
    path('developers/', RedirectView.as_view(pattern_name='api-docs', permanent=False)),
    path('developers/api/', views.ApiDocsView.as_view(), name='api-docs'),
    path('developers/api/push_sample_data.py', views.ApiSampleScriptView.as_view(), name='api-docs-script'),

    path('customer/home/', views.CustomerHomeView.as_view(), name='customer-home'),
    path('customer/nearby/', views.CustomerNearbyView.as_view(), name='customer-nearby'),
    path('customer/partner/<int:pk>/', views.CustomerPartnerView.as_view(), name='customer-partner'),
    path('customer/book/<int:pk>/', views.CustomerBookView.as_view(), name='customer-book'),
    path('customer/appointment/<int:pk>/', views.CustomerAppointmentView.as_view(), name='customer-appointment'),
    path('customer/appointments/', views.CustomerAppointmentsView.as_view(), name='customer-appointments'),
    path('customer/events/', views.CustomerEventsView.as_view(), name='customer-events'),
    path('customer/coming-soon/<slug:code>/', views.CustomerComingSoonView.as_view(), name='customer-coming-soon'),
    path('customer/account/', views.CustomerAccountView.as_view(), name='customer-account'),
    path('pay/<str:token>/', views.PayLinkView.as_view(), name='customer-pay'),
    path('vendor/home/', views.VendorHomeView.as_view(), name='vendor-home'),
    path('vendor/appointments/', views.VendorAppointmentsView.as_view(), name='vendor-appointments'),
    path('vendor/appointment/<int:pk>/', views.VendorAppointmentView.as_view(), name='vendor-appointment'),
    path('vendor/tests/', views.VendorTestsView.as_view(), name='vendor-tests'),
    path('vendor/finance/', views.VendorFinanceView.as_view(), name='vendor-finance'),
    path('vendor/profile/', views.VendorProfileView.as_view(), name='vendor-profile'),
    path('staff/home/', views.StaffHomeView.as_view(), name='staff-home'),
    path('staff/appointments/', views.StaffAppointmentsView.as_view(), name='staff-appointments'),
    path('staff/book/', views.StaffBookView.as_view(), name='staff-book'),
    path('staff/finance/', views.StaffFinanceView.as_view(), name='staff-finance'),
    path('staff/cancellations/', views.StaffCancellationsView.as_view(), name='staff-cancellations'),
    path('staff/people/', views.StaffPeopleView.as_view(), name='staff-people'),
    path('staff/vendors/', views.StaffVendorsView.as_view(), name='staff-vendors'),
    path('staff/approvals/', views.StaffApprovalsView.as_view(), name='staff-approvals'),
    path('staff/partners/', views.StaffPartnersView.as_view(), name='staff-partners'),
    path('staff/imports/', views.StaffImportsView.as_view(), name='staff-imports'),
    path('staff/events/', views.StaffEventsView.as_view(), name='staff-events'),
    path('staff/settings/', views.StaffSettingsView.as_view(), name='staff-settings'),
]
