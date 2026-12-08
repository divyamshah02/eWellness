from django.conf import settings
from django.contrib.auth import logout
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

from Core.models import PlatformSetting, ServiceCategory
from DataSync import docs as api_docs
from Payment import services as payment_services
from UserDetail import services as user_services
from utils.exceptions import ServiceError
from utils.roles import ROLE_LABELS, home_url_for

from .mixins import RoleRequiredMixin, render_not_accessible


@method_decorator(ensure_csrf_cookie, name='dispatch')
class LoginView(TemplateView):
    """Global login for every role."""
    template_name = 'auth/login.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('app')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        config = PlatformSetting.get_solo()
        context['next_url'] = self.request.GET.get('next', '')
        context['forgot_passcode'] = self.request.GET.get('forgot') == '1'
        context['support_phone'] = config.support_phone
        return context


@method_decorator(ensure_csrf_cookie, name='dispatch')
class AdminLoginView(TemplateView):
    """Staff sign in with mobile and password. No OTP; accounts without a password are pointed to the OTP login."""
    template_name = 'auth/admin_login.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('app')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['next_url'] = self.request.GET.get('next', '')
        context['support_phone'] = PlatformSetting.get_solo().support_phone
        return context


@method_decorator(ensure_csrf_cookie, name='dispatch')
class PasscodeView(TemplateView):
    """Customers create (first time) or enter their 4 digit passcode here before the app opens."""
    template_name = 'auth/passcode.html'

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect('login')
        if user.role != 'customer':
            return redirect(home_url_for(user))
        self.next_url = user_services.safe_next_url(request, request.GET.get('next', ''), home_url_for(user))
        if user.has_passcode and user_services.is_passcode_verified(request, user):
            return redirect(self.next_url)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context.update({
            'mode': 'verify' if user.has_passcode else 'setup',
            'next_url': self.next_url,
            'first_name': user.first_name or 'there',
            'support_phone': PlatformSetting.get_solo().support_phone,
        })
        return context


class AppRedirectView(View):
    """`/app/` is dynamic: it sends the user to the home of their own role."""

    def get(self, request):
        if not request.user.is_authenticated:
            return redirect('login')
        return redirect(home_url_for(request.user))


class LogoutView(View):
    def post(self, request):
        logout(request)
        return redirect('login')

    def get(self, request):
        return redirect('app')


class NotAccessibleView(TemplateView):
    template_name = 'errors/not_accessible.html'

    def get(self, request, *args, **kwargs):
        return render_not_accessible(request)


class RoleHomeView(RoleRequiredMixin, TemplateView):
    """Temporary landing page per role. Replaced module by module as each flow is built."""
    template_name = 'pages/role_home.html'
    role = None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context.update({
            'role_label': ROLE_LABELS[self.role],
            'home_url': home_url_for(user),
            'page_title': 'Home',
            'nav_items': [
                {'label': 'Home', 'icon': 'bi-house-door', 'icon_active': 'bi-house-door-fill',
                 'url': self.request.path, 'active': True},
            ],
            'display_name': user.full_name or user.contact_number,
        })
        return context


def customer_nav(active):
    """Bottom bar / side rail for every customer page. `active` is one of home, nearby, bookings, events, account or ''."""
    return [
        {'label': 'Home', 'icon': 'bi-house-door', 'icon_active': 'bi-house-door-fill', 'url': reverse('customer-home'), 'active': active == 'home'},
        {'label': 'Nearby', 'icon': 'bi-geo-alt', 'icon_active': 'bi-geo-alt-fill', 'url': reverse('customer-nearby'), 'active': active == 'nearby'},
        {'label': 'Bookings', 'icon': 'bi-calendar2-check', 'icon_active': 'bi-calendar2-check-fill', 'url': reverse('customer-appointments'), 'active': active == 'bookings'},
        {'label': 'Events', 'icon': 'bi-calendar-event', 'icon_active': 'bi-calendar-event-fill', 'url': reverse('customer-events'), 'active': active == 'events'},
        {'label': 'Account', 'icon': 'bi-person-circle', 'icon_active': 'bi-person-circle', 'url': reverse('customer-account'), 'active': active == 'account'},
    ]


def customer_shell_context(active):
    """Shared shell context: the nav, plus a flag so the shell links Account to its page instead of opening a sheet."""
    return {'nav_items': customer_nav(active), 'nav_has_account': True, 'nav_home_first': True,
            'account_url': reverse('customer-account')}


class CustomerHomeView(RoleHomeView):
    allowed_roles = ('customer',)
    role = 'customer'
    template_name = 'pages/customer_home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(customer_shell_context('home'))
        return context


class CustomerPageView(RoleHomeView):
    """Base for the booking pages. Subclasses set the template, title and which nav item is lit."""
    allowed_roles = ('customer',)
    role = 'customer'
    page_title = ''
    active_nav = ''

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = self.page_title
        context.update(customer_shell_context(self.active_nav))
        context['object_id'] = self.kwargs.get('pk')
        return context


class CustomerNearbyView(CustomerPageView):
    template_name = 'pages/customer_nearby.html'
    page_title = 'Nearby Care Centers'
    active_nav = 'nearby'


class CustomerPartnerView(CustomerPageView):
    template_name = 'pages/customer_partner.html'
    page_title = 'Care Center'
    active_nav = 'nearby'


class CustomerBookView(CustomerPageView):
    template_name = 'pages/customer_book.html'
    page_title = 'Book appointment'
    active_nav = 'nearby'


class CustomerAppointmentView(CustomerPageView):
    template_name = 'pages/customer_appointment.html'
    page_title = 'Appointment'
    active_nav = 'bookings'


class CustomerAppointmentsView(CustomerPageView):
    template_name = 'pages/customer_appointments.html'
    page_title = 'My appointments'
    active_nav = 'bookings'


class CustomerEventsView(CustomerPageView):
    template_name = 'pages/customer_events.html'
    page_title = 'Events'
    active_nav = 'events'


class CustomerComingSoonView(CustomerPageView):
    """Tile for a service we have not launched yet. Tells the customer we are working on reaching their area."""
    template_name = 'pages/customer_coming_soon.html'
    active_nav = 'home'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        category = get_object_or_404(ServiceCategory, code=self.kwargs['code'], kind=ServiceCategory.KIND_COMING_SOON, active=True)
        location = self.request.session.get('ew_location') or {}
        context.update({'category': category, 'area': location.get('label', ''), 'page_title': f'{category.name} coming soon'})
        return context


class CustomerAccountView(CustomerPageView):
    template_name = 'pages/customer_account.html'
    page_title = 'My account'
    active_nav = 'account'


class PayLinkView(View):
    """Public payment link. Opening it signs the owner in, then shows the payment page."""

    def get(self, request, token):
        try:
            link = payment_services.open_link(request, token)
        except ServiceError:
            return handler404(request)
        user = request.user
        context = {
            'role_label': ROLE_LABELS['customer'],
            'home_url': home_url_for(user),
            'page_title': 'Payment',
            **customer_shell_context('bookings'),
            'display_name': user.full_name or user.contact_number,
            'token': token,
            'summary': payment_services.payment_summary(link),
        }
        return render(request, 'pages/customer_pay.html', context)


def vendor_nav(active):
    """Bottom bar / side rail for every partner page."""
    return [
        {'label': 'Dashboard', 'icon': 'bi-grid', 'icon_active': 'bi-grid-fill', 'url': reverse('vendor-home'), 'active': active == 'home'},
        {'label': 'Bookings', 'icon': 'bi-calendar2-check', 'icon_active': 'bi-calendar2-check-fill', 'url': reverse('vendor-appointments'), 'active': active == 'appointments'},
        {'label': 'Tests', 'icon': 'bi-clipboard2-pulse', 'icon_active': 'bi-clipboard2-pulse-fill', 'url': reverse('vendor-tests'), 'active': active == 'tests'},
        {'label': 'Finance', 'icon': 'bi-wallet2', 'icon_active': 'bi-wallet-fill', 'url': reverse('vendor-finance'), 'active': active == 'finance'},
        {'label': 'Profile', 'icon': 'bi-building', 'icon_active': 'bi-building-fill', 'url': reverse('vendor-profile'), 'active': active == 'profile'},
    ]


class VendorPageView(RoleHomeView):
    allowed_roles = ('vendor',)
    role = 'vendor'
    page_title = ''
    active_nav = ''

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = self.page_title
        context.update({
            'nav_items': vendor_nav(self.active_nav), 'nav_has_account': True,
            'account_url': reverse('vendor-profile'), 'object_id': self.kwargs.get('pk'),
        })
        return context


class VendorHomeView(VendorPageView):
    template_name = 'pages/vendor_dashboard.html'
    page_title = 'Dashboard'
    active_nav = 'home'


class VendorAppointmentsView(VendorPageView):
    template_name = 'pages/vendor_appointments.html'
    page_title = 'Appointments'
    active_nav = 'appointments'


class VendorAppointmentView(VendorPageView):
    template_name = 'pages/vendor_appointment.html'
    page_title = 'Appointment'
    active_nav = 'appointments'


class VendorTestsView(VendorPageView):
    template_name = 'pages/vendor_tests.html'
    page_title = 'Tests and packages'
    active_nav = 'tests'


class VendorFinanceView(VendorPageView):
    template_name = 'pages/vendor_finance.html'
    page_title = 'Finance'
    active_nav = 'finance'


class VendorProfileView(VendorPageView):
    template_name = 'pages/vendor_profile.html'
    page_title = 'Partner profile'
    active_nav = 'profile'


CONSOLE_SECTIONS = [
    ('home', 'Dashboard', 'bi-grid-1x2', 'staff-home', None),
    ('appointments', 'Appointments', 'bi-calendar2-check', 'staff-appointments', 'manage_appointments'),
    ('book', 'Book for customer', 'bi-telephone-plus', 'staff-book', 'manage_appointments'),
    ('finance', 'Finance', 'bi-wallet2', 'staff-finance', 'view_finance'),
    ('cancellations', 'Cancellations', 'bi-x-octagon', 'staff-cancellations', 'view_finance'),
    ('events', 'Events', 'bi-calendar-event', 'staff-events', 'manage_events'),
    ('people', 'People', 'bi-people', 'staff-people', 'manage_customers'),
    ('vendors', 'Vendors and tests', 'bi-hospital', 'staff-vendors', 'manage_vendors'),
    ('approvals', 'Approvals', 'bi-patch-check', 'staff-approvals', 'manage_vendors'),
    ('imports', 'Bulk import', 'bi-file-earmark-spreadsheet', 'staff-imports', ('manage_vendors', 'manage_customers')),
    ('partners', 'Third parties', 'bi-diagram-3', 'staff-partners', 'manage_api_access'),
    ('settings', 'Settings', 'bi-sliders', 'staff-settings', 'manage_settings'),
]


def console_nav(user, active):
    """Sidebar of the staff console, limited to what this person may open. A tuple of permissions means any one is enough."""
    from Console.common import has_permission

    def allowed(perm):
        if not perm:
            return True
        perms = perm if isinstance(perm, tuple) else (perm,)
        return any(has_permission(user, p) for p in perms)

    return [{'key': key, 'label': label, 'icon': icon, 'url': reverse(url), 'active': key == active}
            for key, label, icon, url, perm in CONSOLE_SECTIONS if allowed(perm)]


class StaffPageView(RoleHomeView):
    """Base for every staff console page. Permission is enforced by the API, the sidebar only hides what you cannot use."""
    allowed_roles = ('staff',)
    role = 'staff'
    page_title = ''
    active_nav = ''

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        profile = getattr(user, 'staff_profile', None)
        context.update({
            'page_title': self.page_title,
            'console_nav': console_nav(user, self.active_nav),
            'staff_role_label': profile.get_staff_role_display() if profile else 'Administrator',
        })
        return context


class StaffHomeView(StaffPageView):
    template_name = 'pages/console_dashboard.html'
    page_title = 'Dashboard'
    active_nav = 'home'


class StaffAppointmentsView(StaffPageView):
    template_name = 'pages/console_appointments.html'
    page_title = 'Appointments'
    active_nav = 'appointments'


class StaffBookView(StaffPageView):
    template_name = 'pages/console_book.html'
    page_title = 'Book for a customer'
    active_nav = 'book'


class StaffFinanceView(StaffPageView):
    template_name = 'pages/console_finance.html'
    page_title = 'Finance'
    active_nav = 'finance'


class StaffCancellationsView(StaffPageView):
    template_name = 'pages/console_cancellations.html'
    page_title = 'Cancellations and refunds'
    active_nav = 'cancellations'


class StaffPeopleView(StaffPageView):
    template_name = 'pages/console_people.html'
    page_title = 'People'
    active_nav = 'people'


class StaffVendorsView(StaffPageView):
    template_name = 'pages/console_vendors.html'
    page_title = 'Vendors and tests'
    active_nav = 'vendors'


class StaffApprovalsView(StaffPageView):
    template_name = 'pages/console_approvals.html'
    page_title = 'Approvals'
    active_nav = 'approvals'


class StaffPartnersView(StaffPageView):
    template_name = 'pages/console_partners.html'
    page_title = 'Third parties'
    active_nav = 'partners'


class StaffEventsView(StaffPageView):
    template_name = 'pages/console_events.html'
    page_title = 'Events'
    active_nav = 'events'


class StaffImportsView(StaffPageView):
    template_name = 'pages/console_imports.html'
    page_title = 'Bulk import'
    active_nav = 'imports'


class StaffSettingsView(StaffPageView):
    template_name = 'pages/console_settings.html'
    page_title = 'Settings'
    active_nav = 'settings'


class ApiDocsView(TemplateView):
    """Public developer documentation for the vendor and third party push API."""
    template_name = 'pages/api_docs.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(api_docs.build_context(self.request.build_absolute_uri('/')))
        return context


class ApiSampleScriptView(View):
    """The standalone sample data script, served as a download."""

    def get(self, request):
        path = settings.BASE_DIR / 'scripts' / 'push_sample_data.py'
        return FileResponse(open(path, 'rb'), as_attachment=True, filename='push_sample_data.py',
                            content_type='text/x-python; charset=utf-8')


def handler403(request, exception=None):
    return render_not_accessible(request)


def handler404(request, exception=None):
    context = {
        'variant': 'not_found',
        'code': 404,
        'home_url': home_url_for(request.user) if request.user.is_authenticated else '/login/',
    }
    return render(request, 'errors/not_accessible.html', context, status=404)
