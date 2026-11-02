import hashlib
import hmac
import json
import logging
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import login
from django.db import transaction
from django.utils import timezone

from Appointment.models import Appointment, AppointmentStatusHistory
from Core.models import ActivityLog
from Events.models import EventRegistration
from utils.exceptions import ServiceError

from .models import Payment, PaymentLink
from Notification import services as notification_services

logger = logging.getLogger(__name__)


def gateway_configured():
    """True only when the Razorpay switch is on in settings.py. Off means payments are skipped (test mode)."""
    if not settings.RAZORPAY_ENABLED:
        return False
    if not (settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET):
        raise ServiceError('Razorpay is switched on but RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are missing in settings.py.', 500)
    return True


def _client():
    import razorpay
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def get_link(token):
    link = PaymentLink.objects.select_related(
        'customer', 'appointment__vendor', 'appointment__service_category', 'event_registration__event').filter(
        token=token, active=True).first()
    if not link:
        raise ServiceError('This payment link is not valid.', 404)
    is_appointment = link.purpose == PaymentLink.PURPOSE_APPOINTMENT and link.appointment_id
    is_event = link.purpose == PaymentLink.PURPOSE_EVENT and link.event_registration_id
    if not (is_appointment or is_event):
        raise ServiceError('This payment link is not valid.', 404)
    return link


def _event_link_state(link):
    registration = link.event_registration
    if link.status == PaymentLink.STATUS_PAID or registration.payment_status == EventRegistration.PAYMENT_PAID:
        return 'paid'
    if link.status == PaymentLink.STATUS_CANCELLED or registration.status == EventRegistration.STATUS_CANCELLED:
        return 'cancelled'
    if link.expires_at <= timezone.now():
        if link.status == PaymentLink.STATUS_ACTIVE:
            link.status = PaymentLink.STATUS_EXPIRED
            link.save(update_fields=['status', 'updated_at'])
        if registration.status == EventRegistration.STATUS_PENDING_PAYMENT:
            registration.status = EventRegistration.STATUS_CANCELLED
            registration.cancelled_at = timezone.now()
            registration.cancellation_reason = 'Payment window expired'
            registration.save(update_fields=['status', 'cancelled_at', 'cancellation_reason', 'updated_at'])
        return 'expired'
    return 'ready'


def link_state(link):
    """One of: ready, paid, expired, cancelled."""
    if link.purpose == PaymentLink.PURPOSE_EVENT:
        return _event_link_state(link)
    appointment = link.appointment
    if link.status == PaymentLink.STATUS_PAID or appointment.payment_status == Appointment.PAYMENT_PAID:
        return 'paid'
    if link.status == PaymentLink.STATUS_CANCELLED or appointment.status == Appointment.STATUS_CANCELLED:
        return 'cancelled'
    lapsed = link.expires_at <= timezone.now() or appointment.status == Appointment.STATUS_EXPIRED
    if lapsed:
        if link.status == PaymentLink.STATUS_ACTIVE:
            link.status = PaymentLink.STATUS_EXPIRED
            link.save(update_fields=['status', 'updated_at'])
        if appointment.status == Appointment.STATUS_PENDING_PAYMENT:
            appointment.status = Appointment.STATUS_EXPIRED
            appointment.save(update_fields=['status', 'updated_at'])
        return 'expired'
    return 'ready'


def open_link(request, token):
    """Opening the link signs the customer in, so it also works on another device or browser."""
    link = get_link(token)
    link.open_count += 1
    link.first_opened_at = link.first_opened_at or timezone.now()
    link.save(update_fields=['open_count', 'first_opened_at', 'updated_at'])
    if not request.user.is_authenticated or request.user.pk != link.customer_id:
        login(request, link.customer, backend='django.contrib.auth.backends.ModelBackend')
    return link


def _assert_owner(user, link):
    if link.customer_id != user.pk:
        raise ServiceError('This payment link belongs to a different account.', 403)


def _event_summary(link):
    registration = link.event_registration
    event = registration.event
    start = timezone.localtime(event.start_datetime)
    split = event_money(event, registration.participants)
    return {
        'kind': 'event',
        'state': link_state(link),
        'reference': registration.registration_ref,
        'appointment_id': registration.id,
        'vendor_name': event.title,
        'category': event.get_event_type_display(),
        'patient_name': registration.customer.full_name or registration.customer.contact_number,
        'date_label': start.strftime('%a, %d %b %Y'),
        'time': start.strftime('%I:%M %p').lstrip('0'),
        'items': [{'name': f'{event.title} x {registration.participants}', 'price': float(split['base'])}],
        'subtotal': float(split['base']),
        'gst': float(split['gst']),
        'total': float(link.amount),
        'expires_at': link.expires_at.isoformat(),
        'seconds_left': max(int((link.expires_at - timezone.now()).total_seconds()), 0),
        'test_mode': not gateway_configured(),
    }


def event_money(event, participants):
    """Splits what the customer pays into base and GST. Returned numbers always add up to the total."""
    total = (event.payable_amount * participants).quantize(Decimal('0.01'))
    rate = Decimal(event.gst_percent or 0)
    base = (total * 100 / (100 + rate)).quantize(Decimal('0.01')) if rate else total
    return {'total': total, 'base': base, 'gst': total - base}


def success_redirect(confirmed):
    """Where the customer lands after paying: the appointment page or the events page."""
    if isinstance(confirmed, EventRegistration):
        return f'/customer/events/?paid={confirmed.registration_ref}'
    return f'/customer/appointment/{confirmed.id}/?paid=1'


def payment_summary(link):
    if link.purpose == PaymentLink.PURPOSE_EVENT:
        return _event_summary(link)
    appointment = link.appointment
    return {
        'kind': 'appointment',
        'state': link_state(link),
        'reference': appointment.reference_number,
        'appointment_id': appointment.id,
        'vendor_name': appointment.vendor.name,
        'category': appointment.service_category.name,
        'patient_name': appointment.patient_name,
        'date_label': appointment.scheduled_date.strftime('%a, %d %b %Y'),
        'time': appointment.start_time.strftime('%I:%M %p').lstrip('0'),
        'items': [{'name': i.service_name, 'price': float(i.total_amount)} for i in appointment.items.all()],
        'subtotal': float(appointment.base_amount),
        'gst': float(appointment.gst_amount),
        'total': float(link.amount),
        'expires_at': link.expires_at.isoformat(),
        'seconds_left': max(int((link.expires_at - timezone.now()).total_seconds()), 0),
        'test_mode': not gateway_configured(),
    }


@transaction.atomic
def create_order(user, token):
    link = get_link(token)
    _assert_owner(user, link)
    if link_state(link) != 'ready':
        raise ServiceError('This payment can no longer be completed.', 410)

    amount = Decimal(link.amount)
    payment = link.payments.filter(status=Payment.STATUS_CREATED, amount=amount).first()
    is_event = link.purpose == PaymentLink.PURPOSE_EVENT
    reference = link.event_registration.registration_ref if is_event else link.appointment.reference_number
    if payment is None:
        payment = Payment.objects.create(
            customer=user, purpose=link.purpose, appointment=link.appointment if not is_event else None,
            event_registration=link.event_registration if is_event else None, payment_link=link, amount=amount,
            gateway='razorpay' if gateway_configured() else 'test')

    if not gateway_configured():
        payment.razorpay_order_id = payment.razorpay_order_id or f'order_test_{payment.payment_ref}'
        payment.save(update_fields=['razorpay_order_id', 'updated_at'])
        return {'mode': 'test', 'payment_ref': payment.payment_ref, 'amount': float(amount)}

    if not payment.razorpay_order_id:
        try:
            order = _client().order.create({
                'amount': int(amount * 100), 'currency': 'INR', 'receipt': payment.payment_ref[:40],
                'notes': {link.purpose: reference},
            })
        except Exception as exc:
            logger.error('Razorpay order failed: %s', exc, exc_info=True)
            raise ServiceError('We could not start the payment. Please try again.', 502)
        payment.razorpay_order_id = order['id']
        payment.save(update_fields=['razorpay_order_id', 'updated_at'])
    return {
        'mode': 'razorpay', 'key': settings.RAZORPAY_KEY_ID, 'order_id': payment.razorpay_order_id,
        'amount_paise': int(amount * 100), 'payment_ref': payment.payment_ref,
        'name': 'E-Wellness', 'description': f"{'Event registration' if is_event else 'Appointment'} {reference}",
        'prefill': {'name': user.full_name or '', 'contact': user.contact_number},
    }


def _confirm_event(payment, link, payment_id='', signature='', method=''):
    registration = EventRegistration.objects.select_for_update().select_related('event').get(pk=link.event_registration_id)
    if payment.status == Payment.STATUS_SUCCESS:
        return registration
    now = timezone.now()
    payment.status = Payment.STATUS_SUCCESS
    payment.razorpay_payment_id = payment_id or payment.razorpay_payment_id
    payment.razorpay_signature = signature
    payment.method = method or payment.method
    payment.paid_at = now
    payment.save()

    link.status = PaymentLink.STATUS_PAID
    link.paid_at = now
    link.save(update_fields=['status', 'paid_at', 'updated_at'])

    registration.status = EventRegistration.STATUS_REGISTERED
    registration.payment_status = EventRegistration.PAYMENT_PAID
    registration.amount = payment.amount
    registration.save(update_fields=['status', 'payment_status', 'amount', 'updated_at'])
    ActivityLog.objects.create(
        user=payment.customer, role=payment.customer.role, action='event_payment_success', entity_type='Payment',
        entity_id=str(payment.pk), description=f'{payment.payment_ref} paid for {registration.registration_ref}')
    notification_services.event_registered(registration)
    return registration


def _confirm(payment, link, payment_id='', signature='', method=''):
    if link.purpose == PaymentLink.PURPOSE_EVENT:
        return _confirm_event(payment, link, payment_id, signature, method)
    appointment = Appointment.objects.select_for_update().get(pk=link.appointment_id)
    if payment.status == Payment.STATUS_SUCCESS:
        return appointment

    now = timezone.now()
    payment.status = Payment.STATUS_SUCCESS
    payment.razorpay_payment_id = payment_id or payment.razorpay_payment_id
    payment.razorpay_signature = signature
    payment.method = method or payment.method
    payment.paid_at = now
    payment.save()

    link.status = PaymentLink.STATUS_PAID
    link.paid_at = now
    link.save(update_fields=['status', 'paid_at', 'updated_at'])

    previous = appointment.status
    appointment.amount_paid = payment.amount
    appointment.payment_status = Appointment.PAYMENT_PAID
    appointment.paid_at = now
    appointment.slot_hold_expires_at = None
    appointment.status = Appointment.STATUS_AWAITING_VENDOR
    appointment.save()
    AppointmentStatusHistory.objects.create(
        appointment=appointment, from_status=previous, to_status=appointment.status, changed_by=payment.customer,
        note=f'Payment {payment.payment_ref} received')
    ActivityLog.objects.create(
        user=payment.customer, role=payment.customer.role, action='payment_success', entity_type='Payment',
        entity_id=str(payment.pk), description=f'{payment.payment_ref} paid for {appointment.reference_number}')
    notification_services.booking_confirmed(appointment)
    return appointment


@transaction.atomic
def verify_payment(user, token, order_id, payment_id, signature):
    link = get_link(token)
    _assert_owner(user, link)
    payment = link.payments.select_for_update().filter(razorpay_order_id=order_id).first()
    if not payment:
        raise ServiceError('Payment record not found.', 404)
    if payment.status == Payment.STATUS_SUCCESS:
        return link.event_registration if link.purpose == PaymentLink.PURPOSE_EVENT else link.appointment
    try:
        _client().utility.verify_payment_signature({
            'razorpay_order_id': order_id, 'razorpay_payment_id': payment_id, 'razorpay_signature': signature})
    except Exception:
        payment.status = Payment.STATUS_FAILED
        payment.failure_reason = 'Signature verification failed'
        payment.save(update_fields=['status', 'failure_reason', 'updated_at'])
        raise ServiceError('We could not verify this payment. If money was debited it will be refunded automatically.', 400)
    return _confirm(payment, link, payment_id, signature)


@transaction.atomic
def reconcile_with_gateway(link):
    """Asks Razorpay whether an open order on this link was captured. Safety net for when the customer paid but
    closed the tab before our verify call, and the webhook has not arrived (or is not configured)."""
    if not gateway_configured():
        return False
    for payment in link.payments.select_for_update().filter(status=Payment.STATUS_CREATED).exclude(razorpay_order_id=''):
        try:
            items = _client().order.payments(payment.razorpay_order_id).get('items', [])
        except Exception as exc:
            logger.error('Razorpay reconcile failed for %s: %s', payment.razorpay_order_id, exc, exc_info=True)
            continue
        captured = next((i for i in items if i.get('status') == 'captured'), None)
        if captured:
            _confirm(payment, link, payment_id=captured.get('id', ''), method=captured.get('method', ''))
            return True
    return False


def _valid_webhook_signature(raw_body, signature):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret:
        raise ServiceError('RAZORPAY_WEBHOOK_SECRET is missing in settings.py.', 503)
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or '')


@transaction.atomic
def handle_webhook(raw_body, signature):
    """Razorpay calls this when a payment is captured, even if the customer's browser never came back."""
    if not _valid_webhook_signature(raw_body, signature):
        raise ServiceError('Invalid webhook signature.', 400)
    try:
        event = json.loads(raw_body)
    except ValueError:
        raise ServiceError('Invalid webhook body.', 400)

    if event.get('event') not in ('payment.captured', 'order.paid'):
        return {'handled': False, 'reason': 'ignored event'}
    entity = (event.get('payload', {}).get('payment') or {}).get('entity') or {}
    order_id = entity.get('order_id')
    payment = Payment.objects.select_for_update().filter(razorpay_order_id=order_id).select_related(
        'payment_link').first() if order_id else None
    if not payment or not payment.payment_link_id:
        return {'handled': False, 'reason': 'unknown order'}
    if payment.status == Payment.STATUS_SUCCESS:
        return {'handled': True, 'reason': 'already confirmed'}

    link = PaymentLink.objects.select_related('appointment').get(pk=payment.payment_link_id)
    if link_state(link) != 'ready':
        logger.warning('Payment %s captured after the link lapsed; needs a manual refund.', entity.get('id'))
        ActivityLog.objects.create(
            user=payment.customer, role=payment.customer.role, action='payment_after_lapse', entity_type='Payment',
            entity_id=str(payment.pk), description=f"{entity.get('id', '')} captured after the booking was closed. Refund needed.")
        return {'handled': False, 'reason': 'link no longer open'}
    _confirm(payment, link, payment_id=entity.get('id', ''), method=entity.get('method', ''))
    return {'handled': True}


@transaction.atomic
def test_pay(user, token):
    """Simulated payment for demos. Only works while no Razorpay keys are configured."""
    if gateway_configured():
        raise ServiceError('Test payments are disabled.', 403)
    link = get_link(token)
    _assert_owner(user, link)
    if link_state(link) != 'ready':
        raise ServiceError('This payment can no longer be completed.', 410)
    payment = link.payments.select_for_update().filter(status=Payment.STATUS_CREATED).first()
    if not payment:
        raise ServiceError('Please start the payment first.', 400)
    return _confirm(payment, link, payment_id=f'pay_test_{payment.payment_ref}', method='test')
