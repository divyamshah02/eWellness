"""Staff event management: CRUD, registrations, booking on behalf of a customer, and the accounts view.

Money rules
- Paid event: the customer pays through a payment link / gateway. `Event.price` is the per-person amount;
  GST is either already inside it (`price_includes_gst`) or added on top. What the customer paid is split into
  base + GST for accounts.
- Free event: the customer pays nothing but the company may owe the vendor a fixed fee. That creates a payable
  `EventExpense` (a simple internal invoice for the accounts team) automatically.
"""
import csv
import io
from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.html import escape

from Console import common
from Console.common import iso, num
from Console.services import booking
from Events.models import Event, EventExpense, EventRegistration
from Notification import services as mail
from Payment import services as payment_services
from Payment.models import PaymentLink
from utils.exceptions import ServiceError
from Vendor.models import Vendor

EDITABLE = (
    'title', 'event_type', 'mode', 'short_description', 'description', 'speaker_name', 'speaker_bio',
    'venue_name', 'venue_address', 'city', 'meeting_link',
)
TWO = Decimal('0.01')


def _flag(value):
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def _aware(value, label):
    parsed = parse_datetime(str(value or '').strip())
    if not parsed:
        raise ServiceError(f'Please enter a valid {label}.')
    return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed


def _event(event_id):
    event = Event.objects.select_related('vendor').filter(pk=event_id, active=True).first()
    if not event:
        raise ServiceError('That event could not be found.', 404)
    return event


def _split(total, rate):
    """(base, gst) of an amount that already includes GST."""
    total = common.money(total)
    rate = Decimal(rate or 0)
    base = (total * 100 / (100 + rate)).quantize(TWO) if rate else total
    return base, total - base


def options():
    vendors = Vendor.objects.filter(active=True, approval_status='approved').order_by('name').values('id', 'name', 'city')
    return {
        'types': common.choices(Event.TYPE_CHOICES),
        'modes': common.choices(Event.MODE_CHOICES),
        'statuses': common.choices(Event.STATUS_CHOICES),
        'registration_statuses': common.choices(EventRegistration.STATUS_CHOICES),
        'vendors': [{'id': v['id'], 'name': v['name'], 'city': v['city']} for v in vendors],
    }


# ------------------------------------------------------------------ events

def _paid_totals(event):
    rows = event.registrations.filter(payment_status=EventRegistration.PAYMENT_PAID)
    agg = rows.aggregate(total=Sum('amount'), people=Sum('participants'), count=Count('id'))
    total = common.money(agg['total'])
    base, gst = _split(total, event.gst_percent)
    return {'total': total, 'base': base, 'gst': gst, 'people': agg['people'] or 0, 'count': agg['count'] or 0}


def serialize(event, detail=False):
    start = timezone.localtime(event.start_datetime)
    paid = _paid_totals(event)
    data = {
        'id': event.id, 'code': event.event_code, 'title': event.title, 'event_type': event.event_type,
        'event_type_label': event.get_event_type_display(), 'mode': event.mode, 'mode_label': event.get_mode_display(),
        'status': event.status, 'status_label': event.get_status_display(),
        'start': iso(event.start_datetime), 'end': iso(event.end_datetime),
        'when_label': f"{start:%a, %d %b %Y} at {start:%I:%M %p}".replace(' 0', ' '),
        'city': event.city, 'venue_name': event.venue_name,
        'vendor_id': event.vendor_id, 'vendor_name': event.vendor.name if event.vendor else '',
        'capacity': event.capacity, 'registered': event.registered_count, 'seats_left': event.seats_left,
        'is_paid': event.is_paid, 'price': num(event.price), 'gst_percent': num(event.gst_percent),
        'price_includes_gst': event.price_includes_gst, 'payable_amount': num(event.payable_amount),
        'vendor_cost_per_participant': num(event.vendor_cost_per_participant),
        'vendor_fixed_cost': num(event.vendor_fixed_cost),
        'collected': num(paid['total']),
        'open_for_registration': event.is_open_for_registration,
    }
    if detail:
        data.update({
            'short_description': event.short_description, 'description': event.description,
            'speaker_name': event.speaker_name, 'speaker_bio': event.speaker_bio,
            'venue_address': event.venue_address, 'meeting_link': event.meeting_link,
            'registration_deadline': iso(event.registration_deadline),
            'allow_waitlist': event.allow_waitlist, 'track_attendance': event.track_attendance,
            'accounts': accounts_for(event),
        })
    return data


def listing(params):
    qs = Event.objects.filter(active=True).select_related('vendor')
    query = (params.get('q') or '').strip()
    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(event_code__icontains=query) | Q(city__icontains=query)
                       | Q(speaker_name__icontains=query) | Q(vendor__name__icontains=query))
    for field in ('status', 'event_type', 'mode'):
        if params.get(field):
            qs = qs.filter(**{field: params[field]})
    paid = common.flag(params, 'is_paid')
    if paid is not None:
        qs = qs.filter(is_paid=paid)
    if params.get('vendor_id', '').isdigit():
        qs = qs.filter(vendor_id=int(params['vendor_id']))
    start, end = common.parse_date(params.get('date_from')), common.parse_date(params.get('date_to'))
    if start:
        qs = qs.filter(start_datetime__date__gte=start)
    if end:
        qs = qs.filter(start_datetime__date__lte=end)
    if params.get('when') == 'upcoming':
        qs = qs.filter(end_datetime__gte=timezone.now()).order_by('start_datetime')
    elif params.get('when') == 'past':
        qs = qs.filter(end_datetime__lt=timezone.now())
    return common.paginate(qs, params, serialize)


def detail(event_id):
    return serialize(_event(event_id), detail=True)


@transaction.atomic
def save(staff, data, event_id=None):
    event = _event(event_id) if event_id else Event(created_by=staff)
    common.apply_fields(event, data, EDITABLE)
    if not (event.title or '').strip():
        raise ServiceError('Please enter an event title.')

    if 'start_datetime' in data or not event.pk:
        event.start_datetime = _aware(data.get('start_datetime'), 'start date and time')
    if 'end_datetime' in data or not event.pk:
        event.end_datetime = _aware(data.get('end_datetime'), 'end date and time')
    if event.end_datetime <= event.start_datetime:
        raise ServiceError('The event must end after it starts.')
    if 'registration_deadline' in data:
        event.registration_deadline = _aware(data['registration_deadline'], 'registration deadline') \
            if data['registration_deadline'] else None

    vendor_id = data.get('vendor_id', event.vendor_id)
    event.vendor = Vendor.objects.filter(pk=vendor_id).first() if vendor_id else None
    capacity = data.get('capacity', event.capacity)
    event.capacity = int(capacity) if str(capacity or '').isdigit() and int(capacity) > 0 else None
    for flag_name in ('allow_waitlist', 'track_attendance', 'price_includes_gst'):
        if flag_name in data:
            setattr(event, flag_name, _flag(data[flag_name]))

    event.is_paid = _flag(data.get('is_paid', event.is_paid))
    event.price = common.dec(data.get('price', event.price)) if event.is_paid else Decimal('0')
    event.gst_percent = common.dec(data.get('gst_percent', event.gst_percent))
    event.vendor_cost_per_participant = common.dec(data.get('vendor_cost_per_participant', event.vendor_cost_per_participant))
    event.vendor_fixed_cost = common.dec(data.get('vendor_fixed_cost', event.vendor_fixed_cost)) if not event.is_paid else Decimal('0')
    if event.is_paid and event.price <= 0:
        raise ServiceError('A paid event needs a price greater than zero.')
    if not 0 <= event.gst_percent <= 40:
        raise ServiceError('GST must be between 0 and 40 percent.')
    if (event.vendor_fixed_cost or event.vendor_cost_per_participant) and not event.vendor:
        raise ServiceError('Choose the vendor that will be paid for this event.')

    if not event.pk:
        event.status = Event.STATUS_DRAFT
    common.save_clean(event, exclude=['event_code', 'banner', 'created_by'])
    _sync_free_expense(staff, event)
    common.log(staff, 'event_saved' if event_id else 'event_created', 'Event', event.pk, event.title)
    return serialize(event, detail=True)


def set_status(staff, event_id, status):
    event = _event(event_id)
    if status not in dict(Event.STATUS_CHOICES):
        raise ServiceError('Choose a valid status.')
    if event.status == status:
        return serialize(event, detail=True)
    event.status = status
    event.save(update_fields=['status', 'updated_at'])
    if status == Event.STATUS_CANCELLED:
        for reg in event.registrations.filter(status__in=EventRegistration.COUNTED_STATUSES + (EventRegistration.STATUS_WAITLISTED,)):
            reg.status = EventRegistration.STATUS_CANCELLED
            reg.cancelled_at = timezone.now()
            reg.cancellation_reason = 'Event cancelled'
            reg.save(update_fields=['status', 'cancelled_at', 'cancellation_reason', 'updated_at'])
        PaymentLink.objects.filter(event_registration__event=event, status=PaymentLink.STATUS_ACTIVE).update(
            status=PaymentLink.STATUS_CANCELLED)
    common.log(staff, 'event_status', 'Event', event.pk, f'{event.title} set to {status}')
    return serialize(event, detail=True)


def delete(staff, event_id):
    event = _event(event_id)
    if event.registrations.filter(payment_status=EventRegistration.PAYMENT_PAID).exists():
        raise ServiceError('This event has paid registrations. Cancel it instead of deleting it.')
    event.active = False
    event.status = Event.STATUS_CANCELLED
    event.save(update_fields=['active', 'status', 'updated_at'])
    common.log(staff, 'event_deleted', 'Event', event.pk, event.title)
    return {'deleted': True}


# ------------------------------------------------------------------ registrations

def serialize_registration(reg):
    customer = reg.customer
    return {
        'id': reg.id, 'ref': reg.registration_ref, 'status': reg.status, 'status_label': reg.get_status_display(),
        'payment_status': reg.payment_status, 'payment_label': reg.get_payment_status_display(),
        'participants': reg.participants, 'amount': num(reg.amount), 'created': iso(reg.created_at),
        'customer_id': customer.id, 'customer_name': customer.full_name or customer.contact_number,
        'mobile': customer.contact_number, 'email': customer.email,
        'booked_by': common.person_name(reg.registered_by) if reg.registered_by_id and reg.registered_by_id != customer.id else '',
        'attended_at': iso(reg.attended_at), 'notes': reg.notes,
    }


def registrations(event_id, params):
    event = _event(event_id)
    qs = event.registrations.select_related('customer', 'registered_by')
    if params.get('status'):
        qs = qs.filter(status=params['status'])
    if params.get('payment_status'):
        qs = qs.filter(payment_status=params['payment_status'])
    query = (params.get('q') or '').strip()
    if query:
        qs = qs.filter(Q(customer__first_name__icontains=query) | Q(customer__last_name__icontains=query)
                       | Q(customer__contact_number__icontains=query) | Q(registration_ref__icontains=query))
    result = common.paginate(qs, params, serialize_registration)
    result['event'] = serialize(event)
    return result


def _pay_url(link, origin):
    return f'{origin}/pay/{link.token}/'


def _link_payload(reg, link, origin):
    return {
        'registration': serialize_registration(reg),
        'pay_url': _pay_url(link, origin) if link else '',
        'expires_at': iso(link.expires_at) if link else None,
        'sent_via': (link.sent_via if link else []) or [],
        'email_enabled': mail.email_ready(),
    }


@transaction.atomic
def register_customer(staff, event_id, customer_id, participants, origin, notes=''):
    """Staff registers a customer. Free: confirmed straight away. Paid: payment link to share with the customer."""
    event = Event.objects.select_for_update().filter(pk=event_id, active=True).first()
    if not event:
        raise ServiceError('That event could not be found.', 404)
    customer = booking._customer(customer_id)
    try:
        people = int(participants or 1)
    except (TypeError, ValueError):
        raise ServiceError('Please enter a valid number of participants.')
    if not 1 <= people <= 10:
        raise ServiceError('You can register between 1 and 10 participants at a time.')
    if event.status != Event.STATUS_PUBLISHED:
        raise ServiceError('Only published events can take registrations.')
    if event.end_datetime <= timezone.now() or (event.registration_deadline and event.registration_deadline < timezone.now()):
        raise ServiceError('Registration for this event has closed.')
    if event.registrations.filter(customer=customer).exclude(status=EventRegistration.STATUS_CANCELLED).exists():
        raise ServiceError('This customer is already registered for the event.')

    waitlisted = event.seats_left is not None and people > event.seats_left
    if waitlisted and not event.allow_waitlist:
        raise ServiceError(f'Only {event.seats_left} seat(s) left for this event.')

    reg = EventRegistration(event=event, customer=customer, registered_by=staff, participants=people, notes=(notes or '')[:255])
    link = None
    if waitlisted:
        reg.status = EventRegistration.STATUS_WAITLISTED
        reg.payment_status = EventRegistration.PAYMENT_UNPAID if event.is_paid else EventRegistration.PAYMENT_NA
        reg.save()
    elif event.is_paid:
        reg.status = EventRegistration.STATUS_PENDING_PAYMENT
        reg.payment_status = EventRegistration.PAYMENT_UNPAID
        reg.amount = (event.payable_amount * people).quantize(TWO)
        reg.save()
        link = PaymentLink.objects.create(
            purpose=PaymentLink.PURPOSE_EVENT, customer=customer, event_registration=reg, amount=reg.amount, created_by=staff)
    else:
        reg.status = EventRegistration.STATUS_REGISTERED
        reg.payment_status = EventRegistration.PAYMENT_NA
        reg.save()
        mail.event_registered(reg)
    common.log(staff, 'event_registration_created', 'EventRegistration', reg.pk,
               f'{reg.registration_ref} for {customer.contact_number} on {event.title}')
    return _link_payload(reg, link, origin)


def send_link(staff, registration_id, origin):
    reg = EventRegistration.objects.select_related('event', 'customer').filter(pk=registration_id).first()
    if not reg:
        raise ServiceError('Registration not found.', 404)
    link = reg.payment_links.filter(status=PaymentLink.STATUS_ACTIVE).order_by('-created_at').first()
    if reg.status != EventRegistration.STATUS_PENDING_PAYMENT or not link or not link.is_usable:
        raise ServiceError('This payment link is no longer active. Please register the customer again.')
    if not reg.customer.email:
        raise ServiceError('This customer has no email address on file, so the link can only be copied for now.')

    event, url = reg.event, _pay_url(link, origin)
    when = timezone.localtime(event.start_datetime)
    subject = f'Complete your registration for {event.title}'
    body = (f'Hi {reg.customer.first_name or "there"}, please pay Rs {reg.amount} to confirm your seat for '
            f'{event.title} on {when:%d %b %Y} at {when:%I:%M %p}. Pay here: {url} (valid until '
            f'{timezone.localtime(link.expires_at):%d %b %Y, %I:%M %p}).')
    html = (f'<p>Hi {escape(reg.customer.first_name or "there")},</p><p>Please pay <b>Rs {reg.amount}</b> to confirm your '
            f'seat for <b>{escape(event.title)}</b> on {when:%d %b %Y} at {when:%I:%M %p}.</p>'
            f'<p><a href="{escape(url)}">Pay securely</a></p><p>This link is valid until '
            f'{timezone.localtime(link.expires_at):%d %b %Y, %I:%M %p}.</p>')
    delivery = mail.send_now(reg.customer.email, subject, html, body)
    link.sent_via = sorted(set(link.sent_via or []) | {'email'})
    link.sent_at = timezone.now()
    link.save(update_fields=['sent_via', 'sent_at', 'updated_at'])
    common.log(staff, 'event_link_sent', 'EventRegistration', reg.pk, f'Payment link emailed to {reg.customer.email}')
    result = _link_payload(reg, link, origin)
    result['delivered'] = bool(delivery) and getattr(delivery, 'status', 'sent') != 'skipped'
    return result


def registration_status(registration_id):
    reg = EventRegistration.objects.select_related('customer', 'registered_by', 'event').filter(pk=registration_id).first()
    if not reg:
        raise ServiceError('Registration not found.', 404)
    link = reg.payment_links.order_by('-created_at').first()
    state = payment_services.link_state(link) if link else 'none'
    reg.refresh_from_db()
    return {'state': 'pending' if state == 'ready' else state, 'registration': serialize_registration(reg)}


@transaction.atomic
def cancel_registration(staff, registration_id, reason, refunded=False):
    reg = EventRegistration.objects.select_related('event').filter(pk=registration_id).first()
    if not reg or reg.status == EventRegistration.STATUS_CANCELLED:
        raise ServiceError('This registration is already cancelled or could not be found.')
    reg.status = EventRegistration.STATUS_CANCELLED
    reg.cancelled_at = timezone.now()
    reg.cancellation_reason = (reason or 'Cancelled by staff')[:255]
    if refunded and reg.payment_status == EventRegistration.PAYMENT_PAID:
        reg.payment_status = EventRegistration.PAYMENT_REFUNDED
    reg.save()
    PaymentLink.objects.filter(event_registration=reg, status=PaymentLink.STATUS_ACTIVE).update(status=PaymentLink.STATUS_CANCELLED)
    common.log(staff, 'event_registration_cancelled', 'EventRegistration', reg.pk, reg.cancellation_reason)
    return serialize_registration(reg)


def mark_attendance(staff, registration_id, attended):
    reg = EventRegistration.objects.select_related('customer', 'registered_by').filter(pk=registration_id).first()
    if not reg or reg.status not in (EventRegistration.STATUS_REGISTERED, EventRegistration.STATUS_ATTENDED,
                                     EventRegistration.STATUS_NO_SHOW):
        raise ServiceError('Attendance can only be marked for confirmed registrations.')
    reg.status = EventRegistration.STATUS_ATTENDED if attended else EventRegistration.STATUS_NO_SHOW
    reg.attended_at = timezone.now() if attended else None
    reg.save(update_fields=['status', 'attended_at', 'updated_at'])
    common.log(staff, 'event_attendance', 'EventRegistration', reg.pk, reg.status)
    return serialize_registration(reg)


# ------------------------------------------------------------------ accounts

def _expense_amounts(base, gst_percent):
    base = common.money(base)
    gst = (base * Decimal(gst_percent or 0) / 100).quantize(TWO)
    return base, gst, base + gst


def _invoice_no(expense):
    return f'EVX-{expense.pk:05d}'


def serialize_expense(expense):
    return {
        'id': expense.id, 'invoice_no': _invoice_no(expense), 'event_id': expense.event_id,
        'event_title': expense.event.title, 'event_code': expense.event.event_code,
        'vendor_id': expense.vendor_id, 'vendor_name': expense.vendor.name,
        'description': expense.description, 'base_amount': num(expense.base_amount),
        'gst_percent': num(expense.gst_percent), 'gst_amount': num(expense.gst_amount),
        'total_amount': num(expense.total_amount), 'vendor_invoice_number': expense.vendor_invoice_number,
        'vendor_invoice_date': iso(expense.vendor_invoice_date), 'status': expense.status,
        'status_label': expense.get_status_display(), 'created': iso(expense.created_at),
    }


def _sync_free_expense(staff, event):
    """A free event with a vendor fee always has exactly one payable record until it is settled."""
    if event.is_paid or not event.vendor_id or event.vendor_fixed_cost <= 0:
        return
    base, gst, total = _expense_amounts(event.vendor_fixed_cost, event.gst_percent)
    expense = event.expenses.filter(description='Fixed vendor fee (free event)').first()
    if expense and expense.status == EventExpense.STATUS_PAID:
        return
    if not expense:
        expense = EventExpense(event=event, created_by=staff, description='Fixed vendor fee (free event)')
    expense.vendor = event.vendor
    expense.base_amount, expense.gst_percent, expense.gst_amount, expense.total_amount = base, event.gst_percent, gst, total
    expense.save()


def accounts_for(event):
    paid = _paid_totals(event)
    expenses = list(event.expenses.select_related('vendor', 'event'))
    owed = sum((e.total_amount for e in expenses if e.status == EventExpense.STATUS_UNPAID), Decimal('0'))
    settled = sum((e.total_amount for e in expenses if e.status == EventExpense.STATUS_PAID), Decimal('0'))
    expected_cost = (event.vendor_cost_per_participant * paid['people']).quantize(TWO) if event.is_paid else event.vendor_fixed_cost
    return {
        'kind': 'paid' if event.is_paid else 'free',
        'paid_registrations': paid['count'], 'paid_participants': paid['people'],
        'collected_total': num(paid['total']), 'collected_base': num(paid['base']), 'collected_gst': num(paid['gst']),
        'vendor_cost_expected': num(expected_cost),
        'expense_payable': num(owed), 'expense_settled': num(settled),
        'net_before_gst': num(paid['base'] - Decimal(expected_cost or 0)),
        'expenses': [serialize_expense(e) for e in expenses],
    }


def accounts(params):
    qs = Event.objects.filter(active=True).exclude(status=Event.STATUS_DRAFT).select_related('vendor')
    start, end = common.parse_date(params.get('date_from')), common.parse_date(params.get('date_to'))
    if start:
        qs = qs.filter(start_datetime__date__gte=start)
    if end:
        qs = qs.filter(start_datetime__date__lte=end)
    paid = common.flag(params, 'is_paid')
    if paid is not None:
        qs = qs.filter(is_paid=paid)
    rows, totals = [], {k: Decimal('0') for k in ('collected_total', 'collected_base', 'collected_gst', 'expense_payable', 'expense_settled')}
    for event in qs.order_by('-start_datetime')[:300]:
        acc = accounts_for(event)
        rows.append({'id': event.id, 'code': event.event_code, 'title': event.title, 'start': iso(event.start_datetime),
                     'vendor_name': event.vendor.name if event.vendor else '', **{k: v for k, v in acc.items() if k != 'expenses'}})
        for key in totals:
            totals[key] += Decimal(str(acc[key]))
    return {'rows': rows, 'totals': {k: float(v.quantize(TWO)) for k, v in totals.items()}}


def accounts_csv(params):
    data = accounts(params)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(['Event code', 'Event', 'Date', 'Type', 'Vendor', 'Paid registrations', 'Participants',
                     'Collected (incl GST)', 'Base', 'GST', 'Expected vendor cost', 'Expense payable', 'Expense settled'])
    for r in data['rows']:
        writer.writerow([r['code'], r['title'], (r['start'] or '')[:10], r['kind'], r['vendor_name'], r['paid_registrations'],
                         r['paid_participants'], r['collected_total'], r['collected_base'], r['collected_gst'],
                         r['vendor_cost_expected'], r['expense_payable'], r['expense_settled']])
    return out.getvalue()


@transaction.atomic
def create_expense(staff, event_id, data):
    """Accounts raises a payable for a vendor of an event (for example the per-participant fee after a paid event)."""
    event = _event(event_id)
    vendor = Vendor.objects.filter(pk=data.get('vendor_id') or event.vendor_id).first()
    if not vendor:
        raise ServiceError('Choose the vendor this payable is for.')
    base = common.dec(data.get('base_amount'))
    if base <= 0:
        raise ServiceError('Please enter an amount greater than zero.')
    rate = common.dec(data.get('gst_percent', event.gst_percent))
    base, gst, total = _expense_amounts(base, rate)
    expense = EventExpense(
        event=event, vendor=vendor, description=(data.get('description') or 'Event vendor fee')[:255], base_amount=base,
        gst_percent=rate, gst_amount=gst, total_amount=total, created_by=staff,
        vendor_invoice_number=(data.get('vendor_invoice_number') or '')[:60],
        vendor_invoice_date=common.parse_date(data.get('vendor_invoice_date')))
    expense.save()
    common.log(staff, 'event_expense_created', 'EventExpense', expense.pk, f'{_invoice_no(expense)} {total}')
    return serialize_expense(expense)


def mark_expense_paid(staff, expense_id):
    expense = EventExpense.objects.select_related('event', 'vendor').filter(pk=expense_id).first()
    if not expense:
        raise ServiceError('Payable not found.', 404)
    if expense.status == EventExpense.STATUS_PAID:
        raise ServiceError('This payable is already marked as paid.')
    expense.status = EventExpense.STATUS_PAID
    expense.save(update_fields=['status', 'updated_at'])
    common.log(staff, 'event_expense_paid', 'EventExpense', expense.pk, _invoice_no(expense))
    return serialize_expense(expense)


def invoice_html(expense_id):
    """A simple printable internal invoice for the accounts team."""
    expense = EventExpense.objects.select_related('event', 'vendor').filter(pk=expense_id).first()
    if not expense:
        raise ServiceError('Payable not found.', 404)
    event, vendor = expense.event, expense.vendor
    start = timezone.localtime(event.start_datetime)
    row = lambda label, value: f'<tr><th>{escape(label)}</th><td>{escape(str(value))}</td></tr>'  # noqa: E731
    return (
        '<!doctype html><html><head><meta charset="utf-8"><title>' + escape(_invoice_no(expense)) + '</title>'
        '<style>body{font-family:Arial,sans-serif;max-width:720px;margin:32px auto;color:#1c2333}'
        'h1{font-size:22px;margin:0}table{width:100%;border-collapse:collapse;margin-top:16px}'
        'th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #e4e7ee;font-size:14px}th{width:38%;color:#5b6478}'
        '.total td,.total th{font-weight:700;font-size:16px}.tag{display:inline-block;padding:2px 10px;border-radius:99px;'
        'background:#eef0fb;font-size:12px}@media print{button{display:none}}</style></head><body>'
        f'<h1>Event payable {escape(_invoice_no(expense))}</h1><p><span class="tag">{escape(expense.get_status_display())}</span>'
        f' &nbsp; Raised {timezone.localtime(expense.created_at):%d %b %Y}</p><table>'
        + row('Event', f'{event.title} ({event.event_code})') + row('Event date', f'{start:%d %b %Y, %I:%M %p}')
        + row('Event type', f'{event.get_event_type_display()} - {"Paid by customers" if event.is_paid else "Free for customers"}')
        + row('Vendor', vendor.name) + row('Vendor invoice no.', expense.vendor_invoice_number or '-')
        + row('Description', expense.description or '-') + row('Base amount', f'Rs {expense.base_amount}')
        + row(f'GST @ {expense.gst_percent}%', f'Rs {expense.gst_amount}')
        + f'<tr class="total"><th>Total payable</th><td>Rs {expense.total_amount}</td></tr></table>'
        '<p><button onclick="window.print()">Print</button></p></body></html>')
