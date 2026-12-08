"""Staff view of every booking, with filters and a full detail card."""
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from Appointment import services as booking_services
from Appointment.models import Appointment, AppointmentStatusHistory, RescheduleRequest
from Console import common
from Console.common import num
from Console.services import finance
from Core.models import ServiceCategory
from Notification import services as mail
from Payment.models import Payment, PaymentLink, Refund
from UserDetail.models import StaffProfile
from Vendor.models import Vendor

OPEN_STATUSES = (
    Appointment.STATUS_PENDING_PAYMENT, Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_CONFIRMED,
    Appointment.STATUS_RESCHEDULE_PENDING,
)

SORTS = {
    'visit': ('scheduled_date', 'start_time'), 'visit_desc': ('-scheduled_date', '-start_time'),
    'booked': ('created_at',), 'booked_desc': ('-created_at',), 'amount_desc': ('-total_amount',),
}


def _queryset():
    return Appointment.objects.select_related('customer', 'vendor', 'service_category', 'branch', 'vendor_payout') \
        .prefetch_related('items')


def _filter(params):
    qs = _queryset()
    status = params.get('status')
    if status:
        qs = qs.filter(status=status)
    elif not common.flag(params, 'include_unpaid'):
        qs = qs.exclude(status__in=[Appointment.STATUS_PENDING_PAYMENT, Appointment.STATUS_EXPIRED])
    for field in ('payment_status', 'visit_status', 'report_status', 'booking_source'):
        if params.get(field):
            qs = qs.filter(**{field: params[field]})
    vendor_ids = common.csv_ints(params.get('vendor'))
    if vendor_ids:
        qs = qs.filter(vendor_id__in=vendor_ids)
    if params.get('category'):
        qs = qs.filter(service_category__code=params['category'])
    if params.get('date_from'):
        qs = qs.filter(scheduled_date__gte=common.parse_date(params['date_from']))
    if params.get('date_to'):
        qs = qs.filter(scheduled_date__lte=common.parse_date(params['date_to']))
    if params.get('booked_from'):
        qs = qs.filter(created_at__date__gte=common.parse_date(params['booked_from']))
    if params.get('booked_to'):
        qs = qs.filter(created_at__date__lte=common.parse_date(params['booked_to']))
    if params.get('q'):
        q = params['q'].strip()
        qs = qs.filter(
            Q(reference_number__icontains=q) | Q(patient_name__icontains=q) | Q(patient_mobile__icontains=q)
            | Q(customer__first_name__icontains=q) | Q(customer__last_name__icontains=q)
            | Q(customer__contact_number__icontains=q) | Q(vendor__name__icontains=q)
            | Q(items__service_name__icontains=q)).distinct()
    return qs.order_by(*SORTS.get(params.get('sort'), SORTS['visit_desc']))


def _row(a, user):
    data = {
        'id': a.id,
        'reference': a.reference_number,
        'status': a.status,
        'status_label': a.get_status_display(),
        'customer': common.person_name(a.customer),
        'customer_mobile': a.customer.contact_number,
        'patient': a.patient_name,
        'vendor_id': a.vendor_id,
        'vendor': a.vendor.name,
        'category': a.service_category.name,
        'services': ', '.join(i.service_name for i in a.items.all()),
        'date': a.scheduled_date.isoformat(),
        'time': a.start_time.strftime('%H:%M') if a.start_time else '',
        'total': num(a.total_amount),
        'paid': num(a.amount_paid),
        'payment_status': a.payment_status,
        'payment_label': a.get_payment_status_display(),
        'visit_status': a.visit_status,
        'visit_label': a.get_visit_status_display(),
        'report_status': a.report_status,
        'report_label': a.get_report_status_display(),
        'source': a.booking_source,
        'source_label': a.get_booking_source_display(),
        'booked_at': common.iso(a.created_at),
    }
    if common.has_permission(user, StaffProfile.PERM_FINANCE):
        data['vendor_payable'] = num(a.vendor_payable_amount)
        data['settled'] = bool(a.vendor_payout_id)
    return data


def listing(user, params):
    qs = _filter(params)
    data = common.paginate(qs, params, lambda a: _row(a, user))
    data['total_amount'] = num(sum((a.total_amount for a in qs), 0))
    return data


def detail(user, appointment_id):
    try:
        a = _queryset().prefetch_related('items__service', 'history__changed_by').get(pk=appointment_id)
    except Appointment.DoesNotExist:
        raise common.ServiceError("Appointment not found.", 404)
    can_finance = common.has_permission(user, StaffProfile.PERM_FINANCE)
    data = _row(a, user)
    data.update({
        'customer_id': a.customer_id,
        'patient_age': a.patient_age,
        'patient_gender': a.patient_gender,
        'patient_mobile': a.patient_mobile,
        'branch': a.branch.name if a.branch else '',
        'customer_notes': a.customer_notes,
        'gst_number': a.customer_gst_number,
        'gst_address': a.customer_gst_address,
        'vendor_remarks': a.vendor_remarks,
        'staff_remarks': a.staff_remarks,
        'reschedule_count': a.reschedule_count,
        'original_date': a.original_date.isoformat() if a.original_date else None,
        'cancelled_at': common.iso(a.cancelled_at),
        'cancellation_reason': a.cancellation_reason,
        'vendor_accepted_at': common.iso(a.vendor_accepted_at),
        'confirmed_at': common.iso(a.confirmed_at),
        'paid_at': common.iso(a.paid_at),
        'visit_marked_at': common.iso(a.visit_marked_at),
        'items': [{
            'name': i.service_name, 'quantity': i.quantity, 'gst_percent': float(i.gst_percent or 0),
            'base': num(i.base_amount), 'gst': num(i.gst_amount), 'total': num(i.total_amount),
            **({'vendor_price': num(i.vendor_price)} if can_finance else {}),
        } for i in a.items.all()],
        'history': [{
            'from': h.from_status, 'to': h.to_status, 'note': h.note, 'at': common.iso(h.created_at),
            'by': common.person_name(h.changed_by),
        } for h in a.history.all()],
        'payments': [{
            'ref': p.payment_ref, 'amount': num(p.amount), 'status': p.status, 'method': p.method,
            'gateway_id': p.razorpay_payment_id, 'paid_at': common.iso(p.paid_at),
            'refunded': num(p.refunded_amount),
        } for p in Payment.objects.filter(appointment=a).order_by('-created_at')],
        'refunds': [{
            'ref': r.refund_ref, 'amount': num(r.amount), 'status': r.status, 'reason': r.reason,
            'at': common.iso(r.processed_at or r.created_at),
        } for r in Refund.objects.filter(appointment=a).order_by('-created_at')],
    })
    is_open = a.status in OPEN_STATUSES
    data['can_reschedule'] = is_open
    data['can_cancel'] = is_open
    data['refundable'] = num(max(Decimal(a.amount_paid) - Decimal(a.amount_refunded), Decimal('0')))
    link = a.payment_links.filter(status=PaymentLink.STATUS_ACTIVE).order_by('-created_at').first()
    if a.status == Appointment.STATUS_PENDING_PAYMENT and link and link.is_usable:
        data['pay_link'] = {'path': f'/pay/{link.token}/', 'expires_at': common.iso(link.expires_at),
                            'sent_via': link.sent_via or []}
    if can_finance:
        fin = finance.appointment_finance(a)
        data['finance'] = {k: num(v) for k, v in fin.items() if k != 'lines'}
        data['payout_ref'] = a.vendor_payout.payout_ref if a.vendor_payout else ''
    return data


def _open_appointment(appointment_id):
    a = Appointment.objects.select_for_update().select_related('customer', 'vendor').filter(pk=appointment_id).first()
    if not a:
        raise common.ServiceError("Appointment not found.", 404)
    if a.status not in OPEN_STATUSES:
        raise common.ServiceError("This appointment is already closed, so it can no longer be changed.")
    return a


def _reason(value):
    reason = (value or '').strip()
    if len(reason) < 3:
        raise common.ServiceError("Please enter a reason. It is kept in the history and shown to the customer.")
    return reason[:255]


@transaction.atomic
def reschedule(user, appointment_id, date_value, time_value, reason, notify=True):
    a = _open_appointment(appointment_id)
    reason = _reason(reason)
    day = common.parse_date(date_value)
    if not day:
        raise common.ServiceError("Please choose a new date.")
    start_t = common.parse_time(time_value)
    old_when = f"{a.scheduled_date:%d %b %Y} at {a.start_time:%I:%M %p}"
    was_pending = a.status == Appointment.STATUS_RESCHEDULE_PENDING

    booking_services.apply_reschedule(user, a, day, start_t, f'Staff: {reason}')
    if was_pending:
        RescheduleRequest.objects.filter(appointment=a, status=RescheduleRequest.STATUS_PENDING).update(
            status=RescheduleRequest.STATUS_REJECTED, responded_at=timezone.now())
        a.status = Appointment.STATUS_CONFIRMED
        a.save(update_fields=['status', 'updated_at'])
        AppointmentStatusHistory.objects.create(
            appointment=a, from_status=Appointment.STATUS_RESCHEDULE_PENDING, to_status=a.status, changed_by=user,
            note='Staff set a new time, the open proposal was closed')
    common.log(user, 'appointment.rescheduled', 'Appointment', a.reference_number, reason)
    if notify and a.status != Appointment.STATUS_PENDING_PAYMENT:
        mail.appointment_rescheduled(a, old_when)
    return detail(user, a.pk)


@transaction.atomic
def cancel(user, appointment_id, reason, refund=True, notify=True):
    """Closes the booking and frees the slot. Paid money is only queued as a pending refund here; the actual
    gateway refund runs from the Finance refund queue."""
    a = _open_appointment(appointment_id)
    reason = _reason(reason)
    previous = a.status

    queued = Decimal('0')
    if refund and Decimal(a.amount_paid) - Decimal(a.amount_refunded) > 0:
        for payment in Payment.objects.select_for_update().filter(appointment=a, status__in=[
                Payment.STATUS_SUCCESS, Payment.STATUS_PARTIAL_REFUND]):
            already = sum((r.amount for r in payment.refunds.exclude(status=Refund.STATUS_FAILED)), Decimal('0'))
            remaining = Decimal(payment.amount) - already
            if remaining > 0:
                Refund.objects.create(payment=payment, appointment=a, amount=remaining,
                                      reason=f'Cancelled by staff: {reason}'[:255], initiated_by=user)
                queued += remaining
        if queued:
            a.payment_status = Appointment.PAYMENT_REFUND_PENDING

    a.status = Appointment.STATUS_CANCELLED
    a.cancelled_at = timezone.now()
    a.cancelled_by = user
    a.cancelled_by_role = 'staff'
    a.cancellation_reason = reason
    a.slot_hold_expires_at = None
    a.save()
    a.payment_links.filter(status=PaymentLink.STATUS_ACTIVE).update(status=PaymentLink.STATUS_CANCELLED)
    RescheduleRequest.objects.filter(appointment=a, status=RescheduleRequest.STATUS_PENDING).update(
        status=RescheduleRequest.STATUS_EXPIRED, responded_at=timezone.now())
    AppointmentStatusHistory.objects.create(
        appointment=a, from_status=previous, to_status=a.status, changed_by=user,
        note=f'Cancelled by staff: {reason}' + (f' (refund of Rs {queued} queued)' if queued else ''))
    common.log(user, 'appointment.cancelled', 'Appointment', a.reference_number, reason, refund_queued=num(queued))
    if notify and previous != Appointment.STATUS_PENDING_PAYMENT:
        mail.appointment_cancelled(a, bool(queued))
    return detail(user, a.pk)


def set_remarks(user, appointment_id, remarks):
    try:
        a = Appointment.objects.get(pk=appointment_id)
    except Appointment.DoesNotExist:
        raise common.ServiceError("Appointment not found.", 404)
    a.staff_remarks = (remarks or '').strip()
    a.save(update_fields=['staff_remarks', 'updated_at'])
    common.log(user, 'appointment.remarks', 'Appointment', a.reference_number, 'Staff remarks updated')
    return {'staff_remarks': a.staff_remarks}


def options():
    return {
        'statuses': common.choices(Appointment.STATUS_CHOICES),
        'payment_statuses': common.choices(Appointment.PAYMENT_CHOICES),
        'visit_statuses': common.choices(Appointment.VISIT_CHOICES),
        'report_statuses': common.choices(Appointment.REPORT_CHOICES),
        'sources': common.choices(Appointment.SOURCE_CHOICES),
        'categories': [{'value': c.code, 'label': c.name} for c in ServiceCategory.objects.filter(active=True)],
        'vendors': [{'id': v.id, 'name': v.name} for v in
                    Vendor.objects.filter(approval_status=Vendor.APPROVAL_APPROVED).order_by('name')],
    }
