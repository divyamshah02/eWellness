from functools import wraps

from django.contrib.auth import update_session_auth_hash
from django.http import HttpResponse
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny

from UserDetail.models import StaffProfile
from utils.decorators import check_authentication, handle_exceptions
from utils.exceptions import ServiceError
from utils.responses import success_response

from . import common
from .services import (
    appointments, approvals, booking, cancellations, dashboard, events, finance, imports, partners, people, platform,
    vendors,
)

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def staff_action(perm, methods=('get',), url_path=None):
    """One decorator stack for every staff endpoint: error handling, login, staff role and permission code."""
    def decorator(fn):
        @wraps(fn)
        def guarded(self, request, *args, **kwargs):
            common.require_permission(request.user, perm)
            return fn(self, request, *args, **kwargs)
        wrapped = handle_exceptions(check_authentication('staff')(guarded))
        return action(detail=False, methods=list(methods), url_path=url_path or fn.__name__.removeprefix('ep_').replace('_', '-'))(wrapped)
    return decorator


def _id(request, name='id'):
    raw = request.query_params.get(name) or request.data.get(name)
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ServiceError(f"Missing or invalid {name.replace('_', ' ')}.")


def _truthy(value):
    return str(value).strip().lower() not in ('false', '0', 'no', 'off', '')


def _origin(request):
    return request.build_absolute_uri('/').rstrip('/')


class ConsoleBaseViewSet(viewsets.ViewSet):
    permission_classes = [AllowAny]
    parser_classes = [JSONParser, FormParser, MultiPartParser]


class ConsoleDashboardViewSet(ConsoleBaseViewSet):
    @staff_action(None, url_path='overview')
    def overview(self, request):
        return success_response(dashboard.overview(request.user, request.query_params))

    @staff_action(None)
    def ep_options(self, request):
        return success_response(appointments.options())


class ConsoleAppointmentViewSet(ConsoleBaseViewSet):
    @staff_action(StaffProfile.PERM_APPOINTMENTS, url_path='list')
    def list_appointments(self, request):
        return success_response(appointments.listing(request.user, request.query_params))

    @staff_action(StaffProfile.PERM_APPOINTMENTS)
    def ep_detail(self, request):
        return success_response(appointments.detail(request.user, _id(request, 'appointment_id')))

    @staff_action(StaffProfile.PERM_APPOINTMENTS, ('post',))
    def remarks(self, request):
        return success_response(appointments.set_remarks(
            request.user, _id(request, 'appointment_id'), request.data.get('remarks')))

    @staff_action(StaffProfile.PERM_APPOINTMENTS, ('post',))
    def reschedule(self, request):
        data = request.data
        return success_response(appointments.reschedule(
            request.user, _id(request, 'appointment_id'), data.get('date'), data.get('time'),
            data.get('reason'), _truthy(data.get('notify', True))), message='Appointment rescheduled.')

    @staff_action(StaffProfile.PERM_APPOINTMENTS, ('post',))
    def cancel(self, request):
        data = request.data
        return success_response(appointments.cancel(
            request.user, _id(request, 'appointment_id'), data.get('reason'),
            _truthy(data.get('refund', True)), _truthy(data.get('notify', True))), message='Appointment cancelled.')

    @staff_action(StaffProfile.PERM_APPOINTMENTS)
    def ep_options(self, request):
        return success_response(appointments.options())


class ConsoleBookingViewSet(ConsoleBaseViewSet):
    """Staff books on behalf of a customer."""

    @staff_action(StaffProfile.PERM_APPOINTMENTS, url_path='customers')
    def customers(self, request):
        return success_response({'customers': booking.search_customers(request.query_params.get('q'))})

    @staff_action(StaffProfile.PERM_APPOINTMENTS, ('post',))
    def verify(self, request):
        data = request.data
        return success_response(booking.verify_customer(
            request.user, _id(request, 'customer_id'), data.get('first_name'), data.get('last_name')))

    @staff_action(StaffProfile.PERM_APPOINTMENTS, url_path='vendors')
    def vendors(self, request):
        return success_response({'vendors': booking.search_vendors(request.query_params.get('q'))})

    @staff_action(StaffProfile.PERM_APPOINTMENTS, url_path='tests')
    def tests(self, request):
        return success_response(booking.vendor_tests(_id(request, 'vendor_id'), request.query_params.get('q')))

    @staff_action(StaffProfile.PERM_APPOINTMENTS, ('post',))
    def quote(self, request):
        return success_response(booking.quote(_id(request, 'vendor_id'), request.data.get('service_ids')))

    @staff_action(StaffProfile.PERM_APPOINTMENTS, url_path='schedule')
    def schedule(self, request):
        exclude = request.query_params.get('appointment_id')
        return success_response(booking.schedule(
            _id(request, 'vendor_id'), request.query_params.get('date'), int(exclude) if (exclude or '').isdigit() else None))

    @staff_action(StaffProfile.PERM_APPOINTMENTS, ('post',), url_path='create')
    def create_booking(self, request):
        return success_response(booking.create(request.user, request.data, _origin(request)), message='Booking created.')

    @staff_action(StaffProfile.PERM_APPOINTMENTS, url_path='payment-status')
    def payment_status(self, request):
        return success_response(booking.payment_status(
            _id(request, 'appointment_id'), _truthy(request.query_params.get('refresh', 'false'))))

    @staff_action(StaffProfile.PERM_APPOINTMENTS, ('post',), url_path='send-link')
    def send_link(self, request):
        return success_response(booking.send_link(
            request.user, _id(request, 'appointment_id'), request.data.get('channel'), _origin(request)))


class ConsoleCancellationViewSet(ConsoleBaseViewSet):
    """Cancelled bookings and the refunds customers are waiting for. Refunds are money, so it follows the finance permission."""

    @staff_action(StaffProfile.PERM_FINANCE)
    def summary(self, request):
        return success_response(cancellations.summary())

    @staff_action(StaffProfile.PERM_FINANCE)
    def listing(self, request):
        return success_response(cancellations.listing(request.query_params))

    @staff_action(StaffProfile.PERM_FINANCE, ('post',), 'complete-refund')
    def complete_refund(self, request):
        return success_response(cancellations.complete_refund(
            request.user, _id(request, 'appointment_id'), request.data.get('reference', '')))


class ConsoleFinanceViewSet(ConsoleBaseViewSet):
    perm = StaffProfile.PERM_FINANCE

    @staff_action(StaffProfile.PERM_FINANCE)
    def ep_options(self, request):
        return success_response(finance.options())

    @staff_action(StaffProfile.PERM_FINANCE)
    def summary(self, request):
        return success_response(finance.summary(request.query_params))

    @staff_action(StaffProfile.PERM_FINANCE)
    def appointments(self, request):
        return success_response(finance.appointments(request.query_params))

    @staff_action(StaffProfile.PERM_FINANCE)
    def payables(self, request):
        return success_response(finance.vendor_payables(request.query_params))

    @staff_action(StaffProfile.PERM_FINANCE)
    def gst(self, request):
        return success_response(finance.gst_summary(request.query_params))

    @staff_action(StaffProfile.PERM_FINANCE)
    def payouts(self, request):
        return success_response(finance.payouts(request.query_params))

    @staff_action(StaffProfile.PERM_FINANCE, url_path='payout-detail')
    def payout_detail(self, request):
        return success_response(finance.payout_detail(_id(request, 'payout_id')))

    @staff_action(StaffProfile.PERM_FINANCE, ('post',), 'create-payouts')
    def create_payouts(self, request):
        return success_response(finance.create_payouts(request.user, request.query_params, request.data))

    @staff_action(StaffProfile.PERM_FINANCE, ('post',), 'payout-action')
    def payout_action(self, request):
        return success_response(finance.payout_action(
            request.user, _id(request, 'payout_id'), request.data.get('action'), request.data))

    @staff_action(StaffProfile.PERM_FINANCE)
    def export(self, request):
        payout_id = request.query_params.get('payout_id')
        content, name = finance.build_workbook(request.user, request.query_params, int(payout_id) if payout_id else None)
        response = HttpResponse(content, content_type=XLSX)
        response['Content-Disposition'] = f'attachment; filename="{name}"'
        response['X-Filename'] = name
        return response


class ConsolePeopleViewSet(ConsoleBaseViewSet):
    @staff_action(StaffProfile.PERM_CUSTOMERS, url_path='list')
    def list_people(self, request):
        return success_response(people.listing(request.query_params))

    @staff_action(StaffProfile.PERM_CUSTOMERS)
    def ep_detail(self, request):
        return success_response(people.detail(_id(request, 'user_id')))

    @staff_action(StaffProfile.PERM_CUSTOMERS)
    def ep_options(self, request):
        return success_response(people.options(request.user))

    @staff_action(StaffProfile.PERM_CUSTOMERS, ('post',), 'create-customer')
    def create_customer(self, request):
        return success_response(people.create_customer(request.user, request.data))

    @staff_action(StaffProfile.PERM_STAFF, ('post',), 'create-staff')
    def create_staff(self, request):
        return success_response(people.create_staff(request.user, request.data))

    @staff_action(StaffProfile.PERM_CUSTOMERS, ('post',))
    def ep_update(self, request):
        user_id = _id(request, 'user_id')
        result = people.update(request.user, user_id, request.data)
        if user_id == request.user.pk and request.data.get('password'):
            # Changing your own password must not sign you out of this session.
            request.user.refresh_from_db(fields=['password'])
            update_session_auth_hash(request, request.user)
        return success_response(result)

    @staff_action(StaffProfile.PERM_CUSTOMERS, ('post',), 'set-active')
    def set_active(self, request):
        return success_response(people.set_active(
            request.user, _id(request, 'user_id'), bool(request.data.get('active'))))

    @staff_action(StaffProfile.PERM_CUSTOMERS, ('post',))
    def verify(self, request):
        return success_response(people.verify_customer(request.user, _id(request, 'user_id')))


class ConsoleVendorViewSet(ConsoleBaseViewSet):
    V = StaffProfile.PERM_VENDORS

    @staff_action(StaffProfile.PERM_VENDORS)
    def ep_options(self, request):
        return success_response(vendors.options())

    @staff_action(StaffProfile.PERM_VENDORS, url_path='list')
    def list_vendors(self, request):
        return success_response(vendors.listing(request.query_params))

    @staff_action(StaffProfile.PERM_VENDORS)
    def ep_detail(self, request):
        return success_response(vendors.detail(_id(request, 'vendor_id')))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',))
    def ep_geocode(self, request):
        return success_response(vendors.geocode(request.data.get('address')))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',))
    def ep_create(self, request):
        return success_response(vendors.create(request.user, request.data))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',))
    def ep_update(self, request):
        return success_response(vendors.update(request.user, _id(request, 'vendor_id'), request.data))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',))
    def review(self, request):
        return success_response(vendors.review(
            request.user, _id(request, 'vendor_id'), bool(request.data.get('approve')), request.data.get('reason', '')))

    # tests
    @staff_action(StaffProfile.PERM_VENDORS, url_path='services')
    def services_list(self, request):
        return success_response(vendors.service_listing(request.query_params))

    @staff_action(StaffProfile.PERM_VENDORS, url_path='service-detail')
    def service_detail(self, request):
        return success_response(vendors.service_detail(_id(request, 'service_id')))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',), 'service-create')
    def service_create(self, request):
        return success_response(vendors.create_service(request.user, request.data))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',), 'service-update')
    def service_update(self, request):
        return success_response(vendors.update_service(request.user, _id(request, 'service_id'), request.data))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',), 'service-review')
    def service_review(self, request):
        return success_response(vendors.review_service(
            request.user, _id(request, 'service_id'), bool(request.data.get('approve')), request.data.get('reason', '')))

    # api keys
    @staff_action(StaffProfile.PERM_API_ACCESS, url_path='tokens')
    def tokens(self, request):
        return success_response(vendors.token_listing(request.query_params))

    @staff_action(StaffProfile.PERM_API_ACCESS, ('post',), 'token-issue')
    def token_issue(self, request):
        return success_response(vendors.issue_token(request.user, request.data))

    @staff_action(StaffProfile.PERM_API_ACCESS, ('post',), 'token-revoke')
    def token_revoke(self, request):
        return success_response(vendors.revoke_token(request.user, _id(request, 'token_id')))


class ConsoleApprovalViewSet(ConsoleBaseViewSet):
    @staff_action(StaffProfile.PERM_VENDORS)
    def summary(self, request):
        return success_response(approvals.summary())

    @staff_action(StaffProfile.PERM_VENDORS)
    def batches(self, request):
        return success_response(approvals.batch_listing(request.query_params))

    @staff_action(StaffProfile.PERM_VENDORS, url_path='batch-detail')
    def batch_detail(self, request):
        return success_response(approvals.batch_detail(_id(request, 'batch_id')))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',), 'review-batch')
    def review_batch(self, request):
        return success_response(approvals.review_batch(
            request.user, _id(request, 'batch_id'), bool(request.data.get('approve')), request.data.get('reason', '')))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',), 'bulk-review')
    def bulk_review(self, request):
        return success_response(approvals.bulk_review(
            request.user, request.data.get('kind'), request.data.get('ids') or [],
            bool(request.data.get('approve')), request.data.get('reason', '')))


class ConsolePartnerViewSet(ConsoleBaseViewSet):
    @staff_action(StaffProfile.PERM_API_ACCESS, url_path='list')
    def list_partners(self, request):
        return success_response(partners.listing(request.query_params))

    @staff_action(StaffProfile.PERM_API_ACCESS)
    def ep_detail(self, request):
        return success_response(partners.detail(request.query_params.get('name', '')))

    @staff_action(StaffProfile.PERM_API_ACCESS, ('post',))
    def ep_create(self, request):
        return success_response(partners.create_partner(request.user, request.data))

    @staff_action(StaffProfile.PERM_VENDORS, ('post',), 'add-vendor')
    def add_vendor(self, request):
        return success_response(partners.add_vendor(request.user, request.data.get('partner_name', ''), request.data))


class ConsoleImportViewSet(ConsoleBaseViewSet):
    PERMS = {'vendors': StaffProfile.PERM_VENDORS, 'customers': StaffProfile.PERM_CUSTOMERS, 'tests': StaffProfile.PERM_VENDORS}

    def _kind(self, request):
        kind = request.query_params.get('kind') or request.data.get('kind')
        if kind not in self.PERMS:
            raise ServiceError("Choose what to import: vendors, customers or tests.")
        common.require_permission(request.user, self.PERMS[kind])
        return kind

    @staff_action(None)
    def guide(self, request):
        return success_response(imports.guide(self._kind(request)))

    @staff_action(None)
    def template(self, request):
        kind = self._kind(request)
        filled = _truthy(request.query_params.get('filled', 'false'))
        response = HttpResponse(imports.build_template(kind, filled), content_type=XLSX)
        suffix = 'sample' if filled else 'template'
        response['Content-Disposition'] = f'attachment; filename="ewellness-{kind}-{suffix}.xlsx"'
        return response

    @staff_action(None, ('post',))
    def check(self, request):
        kind = self._kind(request)
        return success_response(imports.run(request.user, kind, request.FILES.get('file'), dry_run=True))

    @staff_action(None, ('post',), 'run')
    def run_import(self, request):
        kind = self._kind(request)
        return success_response(imports.run(request.user, kind, request.FILES.get('file'), dry_run=False))


class ConsoleEventViewSet(ConsoleBaseViewSet):
    """Events: CRUD, registrations (including on behalf of a customer) and event accounts."""

    PERM = StaffProfile.PERM_EVENTS

    @staff_action(StaffProfile.PERM_EVENTS)
    def ep_options(self, request):
        return success_response(events.options())

    @staff_action(StaffProfile.PERM_EVENTS, url_path='list')
    def list_events(self, request):
        return success_response(events.listing(request.query_params))

    @staff_action(StaffProfile.PERM_EVENTS)
    def ep_detail(self, request):
        return success_response(events.detail(_id(request, 'event_id')))

    @staff_action(StaffProfile.PERM_EVENTS, ('post',), 'save')
    def save_event(self, request):
        raw = request.data.get('id')
        return success_response(events.save(request.user, request.data, int(raw) if raw else None), message='Event saved.')

    @staff_action(StaffProfile.PERM_EVENTS, ('post',))
    def status(self, request):
        return success_response(events.set_status(request.user, _id(request, 'event_id'), request.data.get('status')))

    @staff_action(StaffProfile.PERM_EVENTS, ('post',), 'delete')
    def delete_event(self, request):
        return success_response(events.delete(request.user, _id(request, 'event_id')), message='Event deleted.')

    @staff_action(StaffProfile.PERM_EVENTS)
    def registrations(self, request):
        return success_response(events.registrations(_id(request, 'event_id'), request.query_params))

    @staff_action(StaffProfile.PERM_EVENTS, ('post',))
    def register(self, request):
        data = request.data
        return success_response(events.register_customer(
            request.user, _id(request, 'event_id'), _id(request, 'customer_id'), data.get('participants'),
            _origin(request), data.get('notes')), message='Registration created.')

    @staff_action(StaffProfile.PERM_EVENTS, ('post',), 'send-link')
    def send_link(self, request):
        return success_response(events.send_link(request.user, _id(request, 'registration_id'), _origin(request)))

    @staff_action(StaffProfile.PERM_EVENTS, url_path='payment-status')
    def payment_status(self, request):
        return success_response(events.registration_status(_id(request, 'registration_id')))

    @staff_action(StaffProfile.PERM_EVENTS, ('post',), 'cancel-registration')
    def cancel_registration(self, request):
        return success_response(events.cancel_registration(
            request.user, _id(request, 'registration_id'), request.data.get('reason'),
            _truthy(request.data.get('refunded', False))))

    @staff_action(StaffProfile.PERM_EVENTS, ('post',))
    def attendance(self, request):
        return success_response(events.mark_attendance(
            request.user, _id(request, 'registration_id'), _truthy(request.data.get('attended', True))))

    @staff_action(StaffProfile.PERM_FINANCE)
    def accounts(self, request):
        return success_response(events.accounts(request.query_params))

    @staff_action(StaffProfile.PERM_FINANCE, url_path='accounts-csv')
    def accounts_csv(self, request):
        response = HttpResponse(events.accounts_csv(request.query_params), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="ewellness-event-accounts.csv"'
        return response

    @staff_action(StaffProfile.PERM_FINANCE, ('post',), 'create-expense')
    def create_expense(self, request):
        return success_response(events.create_expense(request.user, _id(request, 'event_id'), request.data),
                                message='Payable created.')

    @staff_action(StaffProfile.PERM_FINANCE, ('post',), 'expense-paid')
    def expense_paid(self, request):
        return success_response(events.mark_expense_paid(request.user, _id(request, 'expense_id')))

    @staff_action(StaffProfile.PERM_FINANCE)
    def invoice(self, request):
        return HttpResponse(events.invoice_html(_id(request, 'expense_id')), content_type='text/html')


class ConsoleSettingsViewSet(ConsoleBaseViewSet):
    @staff_action(StaffProfile.PERM_SETTINGS, url_path='get')
    def get_settings(self, request):
        return success_response(platform.get_settings())

    @staff_action(StaffProfile.PERM_SETTINGS, ('post',))
    def ep_update(self, request):
        return success_response(platform.update_settings(request.user, request.data))

    @staff_action(StaffProfile.PERM_SETTINGS)
    def branches(self, request):
        return success_response(platform.branch_listing())

    @staff_action(StaffProfile.PERM_SETTINGS, ('post',), 'save-branch')
    def save_branch(self, request):
        raw = request.data.get('id')
        return success_response(platform.save_branch(request.user, request.data, int(raw) if raw else None))

    @staff_action(StaffProfile.PERM_SETTINGS)
    def categories(self, request):
        return success_response(platform.category_listing())

    @staff_action(StaffProfile.PERM_SETTINGS, ('post',), 'save-category')
    def save_category(self, request):
        return success_response(platform.save_category(request.user, _id(request, 'id'), request.data))

    @staff_action(StaffProfile.PERM_SETTINGS)
    def activity(self, request):
        return success_response(platform.activity(request.query_params))
