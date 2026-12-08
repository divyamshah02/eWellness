"""Refund bookkeeping shared by customer cancellation, the staff console and the customer account page.

A refund is first queued as `pending`. Staff pay it back to the customer and then mark it completed, which is the
only place that moves money figures on the payment and the appointment."""
from decimal import Decimal

from django.utils import timezone

from utils.exceptions import ServiceError

from .models import Payment, Refund

ZERO = Decimal('0.00')

REFUND_STATUS_LABELS = {
    'pending': 'Refund pending',
    'processed': 'Refund completed',
    'failed': 'Refund failed',
}


def _committed(payment):
    """Amount of this payment already refunded or waiting to be refunded."""
    return sum((r.amount for r in payment.refunds.exclude(status=Refund.STATUS_FAILED)), ZERO)


def queue_refund(appointment, amount, reason, user=None):
    """Creates pending refunds against the successful payments of this booking. Returns the amount queued."""
    left = Decimal(amount or 0)
    queued = ZERO
    if left <= 0:
        return queued
    payments = Payment.objects.select_for_update().filter(
        appointment=appointment, status__in=[Payment.STATUS_SUCCESS, Payment.STATUS_PARTIAL_REFUND]).order_by('created_at')
    for payment in payments:
        if left <= 0:
            break
        take = min(Decimal(payment.amount) - _committed(payment), left)
        if take > 0:
            Refund.objects.create(payment=payment, appointment=appointment, amount=take, reason=reason[:255], initiated_by=user)
            queued += take
            left -= take
    return queued


def complete_refunds(appointment, user, reference=''):
    """Marks every pending refund of the appointment as paid back to the customer. Returns the amount completed."""
    from Appointment.models import Appointment

    pending = list(appointment.refunds.select_for_update().filter(status=Refund.STATUS_PENDING))
    if not pending:
        raise ServiceError('There is no pending refund for this appointment.', 400)
    now = timezone.now()
    total = ZERO
    for refund in pending:
        refund.status = Refund.STATUS_PROCESSED
        refund.processed_at = now
        refund.processed_by = user
        refund.reference = (reference or '').strip()[:100]
        refund.save(update_fields=['status', 'processed_at', 'processed_by', 'reference', 'updated_at'])
        payment = Payment.objects.select_for_update().get(pk=refund.payment_id)
        payment.refunded_amount = Decimal(payment.refunded_amount or 0) + refund.amount
        payment.status = Payment.STATUS_REFUNDED if payment.refunded_amount >= payment.amount else Payment.STATUS_PARTIAL_REFUND
        payment.save(update_fields=['refunded_amount', 'status', 'updated_at'])
        total += refund.amount
    appointment.amount_refunded = Decimal(appointment.amount_refunded or 0) + total
    appointment.payment_status = Appointment.PAYMENT_REFUNDED
    appointment.save(update_fields=['amount_refunded', 'payment_status', 'updated_at'])
    return total


def refund_summary(appointment):
    """What the customer, care center and staff pages show about the money of a cancelled booking.

    `state` is none (nothing was paid or nothing is owed back), pending, completed or failed."""
    rows = list(appointment.refunds.all())
    pending = sum((r.amount for r in rows if r.status == Refund.STATUS_PENDING), ZERO)
    done = [r for r in rows if r.status == Refund.STATUS_PROCESSED]
    completed = sum((r.amount for r in done), ZERO)
    failed = any(r.status == Refund.STATUS_FAILED for r in rows) and not pending and not completed
    state = 'pending' if pending > 0 else 'completed' if completed > 0 else 'failed' if failed else 'none'
    last = max(done, key=lambda r: r.processed_at or r.created_at) if done else None
    return {
        'state': state,
        'label': {'pending': 'Refund pending', 'completed': 'Refund completed', 'failed': 'Refund failed'}.get(state, 'No refund due'),
        'pending_amount': pending, 'completed_amount': completed,
        'amount': pending + completed,
        'charge': Decimal(appointment.cancellation_charge or 0),
        'reference': last.reference if last else '',
        'completed_at': last.processed_at if last else None,
        'refund_ref': (rows[0].refund_ref if rows else ''),
    }
