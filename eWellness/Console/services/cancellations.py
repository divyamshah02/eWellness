"""Cancelled bookings and the refunds customers are waiting for."""
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from Appointment.models import Appointment, AppointmentStatusHistory
from Console import common
from Console.common import num
from Payment import refunds
from Payment.models import Refund

CANCELLED_BY_LABELS = {'customer': 'Customer', 'vendor': 'Care center', 'staff': 'Staff'}
STATES = [('pending', 'Refund pending'), ('completed', 'Refund completed'), ('none', 'No refund due')]


def _queryset():
    return (Appointment.objects.filter(status=Appointment.STATUS_CANCELLED)
            .filter(Q(amount_paid__gt=0) | Q(refunds__isnull=False)).distinct()
            .select_related('customer', 'vendor', 'service_category', 'cancelled_by')
            .prefetch_related('refunds')
            .annotate(pending_refunds=Count('refunds', filter=Q(refunds__status=Refund.STATUS_PENDING), distinct=True),
                      completed_refunds=Count('refunds', filter=Q(refunds__status=Refund.STATUS_PROCESSED), distinct=True)))


def _filter(params):
    qs = _queryset()
    state = params.get('state')
    if state == 'pending':
        qs = qs.filter(pending_refunds__gt=0)
    elif state == 'completed':
        qs = qs.filter(pending_refunds=0, completed_refunds__gt=0)
    elif state == 'none':
        qs = qs.filter(pending_refunds=0, completed_refunds=0)
    if params.get('cancelled_by'):
        qs = qs.filter(cancelled_by_role=params['cancelled_by'])
    if params.get('date_from'):
        qs = qs.filter(cancelled_at__date__gte=common.parse_date(params['date_from']))
    if params.get('date_to'):
        qs = qs.filter(cancelled_at__date__lte=common.parse_date(params['date_to']))
    if params.get('q'):
        q = params['q'].strip()
        qs = qs.filter(
            Q(reference_number__icontains=q) | Q(patient_name__icontains=q) | Q(customer__first_name__icontains=q)
            | Q(customer__last_name__icontains=q) | Q(customer__contact_number__icontains=q) | Q(vendor__name__icontains=q))
    # Refunds waiting for staff come first, then the newest cancellations.
    return qs.order_by('-pending_refunds', '-cancelled_at', '-id')


def _row(a):
    summary = refunds.refund_summary(a)
    done = [r for r in a.refunds.all() if r.status == Refund.STATUS_PROCESSED]
    last = max(done, key=lambda r: r.processed_at or r.created_at) if done else None
    return {
        'id': a.id, 'reference': a.reference_number,
        'customer': a.customer.full_name or a.customer.contact_number, 'customer_mobile': a.customer.contact_number,
        'vendor': a.vendor.name, 'category': a.service_category.name,
        'visit_date': a.scheduled_date.isoformat(), 'visit_time': a.start_time.strftime('%I:%M %p').lstrip('0'),
        'cancelled_at': common.iso(a.cancelled_at), 'cancelled_by_role': a.cancelled_by_role or 'staff',
        'cancelled_by': CANCELLED_BY_LABELS.get(a.cancelled_by_role, 'Staff'),
        'cancelled_by_name': common.person_name(a.cancelled_by), 'reason': a.cancellation_reason,
        'paid': num(a.amount_paid), 'charge': num(summary['charge']), 'refund_amount': num(summary['amount']),
        'pending_amount': num(summary['pending_amount']), 'state': summary['state'], 'state_label': summary['label'],
        'refund_ref': summary['refund_ref'], 'transaction_ref': summary['reference'],
        'completed_at': common.iso(summary['completed_at']),
        'completed_by': common.person_name(last.processed_by) if last else '',
    }


def listing(params):
    return common.paginate(_filter(params), params, _row)


def summary():
    pending = Refund.objects.filter(status=Refund.STATUS_PENDING).aggregate(total=Sum('amount'), count=Count('appointment', distinct=True))
    month_start = timezone.localdate().replace(day=1)
    completed = Refund.objects.filter(status=Refund.STATUS_PROCESSED, processed_at__date__gte=month_start).aggregate(total=Sum('amount'))
    cancelled = Appointment.objects.filter(status=Appointment.STATUS_CANCELLED, cancelled_at__date__gte=month_start)
    charges = cancelled.aggregate(total=Sum('cancellation_charge'))
    return {
        'pending_count': pending['count'] or 0, 'pending_amount': num(pending['total'] or Decimal('0')),
        'completed_month_amount': num(completed['total'] or Decimal('0')),
        'cancelled_month': cancelled.count(), 'charges_month': num(charges['total'] or Decimal('0')),
    }


@transaction.atomic
def complete_refund(actor, appointment_id, reference=''):
    appointment = Appointment.objects.select_for_update().filter(pk=appointment_id, status=Appointment.STATUS_CANCELLED).first()
    if not appointment:
        raise common.ServiceError('Cancelled appointment not found.', 404)
    amount = refunds.complete_refunds(appointment, actor, reference)
    note = f'Refund of Rs {amount} marked completed' + (f' (ref {reference.strip()[:100]})' if (reference or '').strip() else '')
    AppointmentStatusHistory.objects.create(
        appointment=appointment, from_status=appointment.status, to_status=appointment.status, changed_by=actor, note=note)
    common.log(actor, 'refund.completed', 'Appointment', appointment.reference_number, note, amount=num(amount))
    fresh = _queryset().get(pk=appointment.pk)
    return _row(fresh)
