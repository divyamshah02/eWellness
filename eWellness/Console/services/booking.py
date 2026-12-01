"""Staff books an appointment on behalf of a customer: find and verify the customer, pick partner and tests,
book the slot and share the secure payment link by email (SMS comes later)."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone

from Appointment import services as booking_services
from Appointment.models import Appointment
from Catalog.models import VendorService
from Console import common
from Console.common import iso
from Core.models import PlatformSetting
from Customer.services import serialize_service
from Notification import services as mail
from Payment import services as payment_services
from Payment.models import PaymentLink
from UserDetail.models import User
from Vendor.models import Vendor
from utils.exceptions import ServiceError

MIN_QUERY = 3
RESULT_LIMIT = 15


def _mask(mobile):
    mobile = mobile or ''
    return f"XXXXXX{mobile[-4:]}" if len(mobile) >= 4 else mobile


def _profile(customer):
    return getattr(customer, 'customer_profile', None)


def _address(profile):
    if not profile:
        return {'line': '', 'city': '', 'state': '', 'pincode': '', 'text': ''}
    parts = [profile.address_line, profile.city, profile.state, profile.pincode]
    return {'line': profile.address_line, 'city': profile.city, 'state': profile.state, 'pincode': profile.pincode,
            'text': ', '.join(p for p in parts if p)}


def _customer(customer_id):
    customer = User.objects.filter(pk=customer_id, role=User.ROLE_CUSTOMER, is_active=True).select_related(
        'customer_profile').first()
    if not customer:
        raise ServiceError('That customer could not be found.', 404)
    return customer


# ------------------------------------------------------------------ step 1: customer

def search_customers(query):
    query = (query or '').strip()
    if len(query) < MIN_QUERY:
        raise ServiceError(f'Type at least {MIN_QUERY} characters of the name, mobile number or email.')
    digits = ''.join(ch for ch in query if ch.isdigit())
    match = (Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(email__icontains=query)
             | Q(customer_profile__customer_id__iexact=query))
    if len(digits) >= MIN_QUERY:
        match |= Q(contact_number__icontains=digits)
    for part in query.split():
        if len(part) >= 2:
            match |= Q(first_name__icontains=part) | Q(last_name__icontains=part)
    rows = (User.objects.filter(role=User.ROLE_CUSTOMER, is_active=True).filter(match)
            .select_related('customer_profile').distinct().order_by('first_name', 'last_name')[:RESULT_LIMIT])
    return [{
        'id': c.id, 'mobile_masked': _mask(c.contact_number), 'initial': (c.first_name or c.contact_number or '?')[:1].upper(),
        'has_name': bool(c.first_name or c.last_name),
        'city': getattr(_profile(c), 'city', ''),
        'customer_id': getattr(_profile(c), 'customer_id', ''),
        'name_hint': f"{(c.first_name or '')[:1]}{'*' * 4}" if c.first_name else '',
    } for c in rows]


def verify_customer(staff, customer_id, first_name, last_name):
    """Staff must ask the caller for the first and last name before the full record is shown."""
    customer = _customer(customer_id)
    first, last = (first_name or '').strip(), (last_name or '').strip()
    if not first or not last:
        raise ServiceError("Please enter the customer's first and last name.")

    on_file = bool(customer.first_name or customer.last_name)
    if on_file:
        if (customer.first_name or '').strip().casefold() != first.casefold() or \
                (customer.last_name or '').strip().casefold() != last.casefold():
            common.log(staff, 'booking_verify_failed', 'User', customer.pk, 'Name did not match while booking for a customer')
            raise ServiceError('The name does not match our records. Please check the spelling with the customer.')
    else:
        customer.first_name, customer.last_name = first, last
        customer.save(update_fields=['first_name', 'last_name'])
        common.log(staff, 'customer_name_added', 'User', customer.pk, 'Name captured while booking on behalf of the customer')

    profile = _profile(customer)
    return {
        'id': customer.id, 'first_name': customer.first_name, 'last_name': customer.last_name,
        'full_name': customer.full_name, 'mobile': customer.contact_number, 'email': customer.email,
        'address': _address(profile), 'customer_id': getattr(profile, 'customer_id', ''),
        'gender': getattr(profile, 'gender', ''),
        'name_saved_now': not on_file,
    }


# ------------------------------------------------------------------ step 2: partner and tests

def search_vendors(query):
    query = (query or '').strip()
    vendors = Vendor.objects.filter(active=True, approval_status='approved')
    matched_tests = {}
    if query:
        tests = (VendorService.objects.live()
                 .filter(Q(name__icontains=query) | Q(doctor_name__icontains=query) | Q(parent__name__icontains=query))
                 .select_related('parent'))
        for test in tests:
            matched_tests.setdefault(test.vendor_id, []).append(test.display_name)
        vendors = vendors.filter(Q(name__icontains=query) | Q(city__icontains=query) | Q(landmark__icontains=query)
                                 | Q(id__in=list(matched_tests)))
    rows = []
    for vendor in vendors.order_by('name')[:30]:
        rows.append({
            'id': vendor.id, 'name': vendor.name, 'city': vendor.city,
            'area': vendor.landmark or vendor.address_line2 or '',
            'matching_tests': matched_tests.get(vendor.id, [])[:3],
        })
    return rows


def vendor_tests(vendor_id, query=''):
    vendor = booking_services._live_vendor(vendor_id)
    services = booking_services._live_services(vendor)
    query = (query or '').strip()
    if query:
        services = services.filter(
            Q(name__icontains=query) | Q(description__icontains=query) | Q(doctor_name__icontains=query)
            | Q(parent__name__icontains=query))
    config = PlatformSetting.get_solo()
    return {
        'vendor': {'id': vendor.id, 'name': vendor.name, 'city': vendor.city},
        'allow_multiple': config.allow_multiple_services_per_appointment,
        'services': [dict(serialize_service(s), duration_minutes=s.duration_minutes)
                     for s in services.order_by('-is_featured', 'name')[:80]],
    }


# ------------------------------------------------------------------ step 3: slot and booking

def quote(vendor_id, service_ids):
    vendor = booking_services._live_vendor(vendor_id)
    return booking_services.serialize_quote(booking_services.build_quote(vendor, service_ids))


def schedule(vendor_id, selected_date, exclude_appointment_id=None):
    """`exclude_appointment_id` lets a reschedule treat the visit's own slot as free."""
    return booking_services.build_schedule(vendor_id, common.parse_date(selected_date), exclude_appointment_id)


def link_payload(appointment, link, origin):
    customer = appointment.customer
    return {
        'appointment_id': appointment.id, 'reference': appointment.reference_number,
        'status': appointment.status, 'total': common.num(appointment.total_amount),
        'pay_url': f"{origin}/pay/{link.token}/", 'expires_at': iso(link.expires_at),
        'sent_via': link.sent_via or [], 'sent_at': iso(link.sent_at),
        'customer': {'name': customer.full_name, 'email': customer.email, 'mobile': customer.contact_number},
        'email_enabled': mail.email_ready(),
        'when': f"{appointment.scheduled_date:%d %b %Y} at {appointment.start_time:%I:%M %p}",
        'vendor_name': appointment.vendor.name,
    }


def create(staff, data, origin):
    customer = _customer(data.get('customer_id'))
    try:
        service_ids = [int(i) for i in data.get('service_ids') or []]
        vendor_id = int(data.get('vendor_id'))
    except (TypeError, ValueError):
        raise ServiceError('Please choose a partner and at least one test.')
    patient = (data.get('patient_name') or '').strip() or customer.full_name
    if not patient:
        raise ServiceError("Please enter the patient's name.")
    age = data.get('patient_age')
    try:
        age = int(age) if age not in (None, '') else None
    except (TypeError, ValueError):
        raise ServiceError('Please enter a valid age.')
    if age is not None and not 0 <= age <= 120:
        raise ServiceError('Please enter a valid age.')
    mobile = common.clean_mobile(data['patient_mobile']) if data.get('patient_mobile') else customer.contact_number

    config = PlatformSetting.get_solo()
    payload = {
        'vendor_id': vendor_id, 'service_ids': service_ids,
        'date': common.parse_date(data.get('date')), 'time': common.parse_time(data.get('time')),
        'patient_name': patient, 'patient_age': age, 'patient_gender': (data.get('patient_gender') or '')[:10],
        'patient_mobile': mobile, 'notes': (data.get('notes') or '').strip()[:500],
    }
    if not payload['date']:
        raise ServiceError('Please choose a date.')
    appointment, link = booking_services.create_booking(
        customer, payload, booked_by=staff, source=Appointment.SOURCE_PAYMENT_LINK,
        hold_minutes=config.payment_link_expiry_hours * 60)
    common.log(staff, 'booking_created_for_customer', 'Appointment', appointment.pk,
               f'{appointment.reference_number} booked on behalf of {customer.contact_number}')
    return link_payload(appointment, link, origin)


# ------------------------------------------------------------------ step 4: share the link

def payment_status(appointment_id, refresh=False):
    """Polled by the booking screen. `refresh` also asks Razorpay directly, for when the webhook is late or off."""
    link = PaymentLink.objects.select_related('appointment__vendor').filter(
        appointment_id=appointment_id, purpose=PaymentLink.PURPOSE_APPOINTMENT).order_by('-created_at').first()
    if not link:
        raise ServiceError('No payment link was found for this appointment.', 404)

    if refresh and link.status == PaymentLink.STATUS_ACTIVE and payment_services.reconcile_with_gateway(link):
        link = PaymentLink.objects.select_related('appointment__vendor').get(pk=link.pk)

    state = payment_services.link_state(link)
    appointment = link.appointment
    return {
        'state': 'pending' if state == 'ready' else state,
        'appointment_status': appointment.status,
        'payment_status': appointment.payment_status,
        'amount_paid': common.num(appointment.amount_paid),
        'paid_at': iso(appointment.paid_at),
        'seconds_left': max(int((link.expires_at - timezone.now()).total_seconds()), 0) if state == 'ready' else 0,
        'checked_at': iso(timezone.now()),
        'test_mode': not payment_services.gateway_configured(),
    }


def active_link(appointment):
    link = appointment.payment_links.filter(status=PaymentLink.STATUS_ACTIVE).order_by('-created_at').first()
    return link if link and link.is_usable else None


def send_link(staff, appointment_id, channel, origin):
    if channel == 'sms':
        raise ServiceError('SMS sending will be available soon. Please use email for now.', 501)
    if channel != 'email':
        raise ServiceError('Choose how to send the link.')

    appointment = Appointment.objects.select_related('customer', 'vendor').filter(pk=appointment_id).first()
    if not appointment:
        raise ServiceError('Appointment not found.', 404)
    link = active_link(appointment)
    if appointment.status != Appointment.STATUS_PENDING_PAYMENT or not link:
        raise ServiceError('This payment link is no longer active. Please create a new booking.')
    customer = appointment.customer
    if not customer.email:
        raise ServiceError('This customer has no email address on file, so the link can only be copied for now.')

    delivery = mail.payment_link_email(appointment, f"{origin}/pay/{link.token}/", link.expires_at)
    link.sent_via = sorted(set(link.sent_via or []) | {'email'})
    link.sent_at = timezone.now()
    link.save(update_fields=['sent_via', 'sent_at', 'updated_at'])
    common.log(staff, 'payment_link_sent', 'Appointment', appointment.pk, f'Payment link emailed to {customer.email}')

    sent = bool(delivery and delivery.status != 'skipped')
    result = link_payload(appointment, link, origin)
    result['delivered'] = sent
    result['message'] = (f'Payment link emailed to {customer.email}.' if sent else
                         'Email notifications are switched off, so nothing was sent. Copy the link instead.')
    return result
