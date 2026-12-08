from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from Catalog.models import VendorService
from Core.models import ActivityLog, PlatformSetting, ServiceCategory
from Medical.models import DocumentAccessLog, MedicalDocument
from Customer.services import (
    get_session_location, haversine_km, nearby_vendors, serialize_appointment, serialize_service, serialize_vendor, _money)
from Payment.models import PaymentLink
from utils.exceptions import ServiceError
from utils.helpers import money
from Vendor.models import Vendor

from .models import Appointment, AppointmentItem, AppointmentStatusHistory, RescheduleRequest, SlotBlock, VendorAvailability

BOOKING_WINDOW_DAYS = 14
LEAD_MINUTES = 60
SLOT_HOLDING_STATUSES = [
    Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_CONFIRMED, Appointment.STATUS_RESCHEDULE_PENDING,
]

# Used when a vendor has not configured weekly hours yet: Mon-Sat, 9-6, lunch break 1-2.
DEFAULT_HOURS = {
    'start': time(9, 0), 'end': time(18, 0), 'break_start': time(13, 0), 'break_end': time(14, 0),
    'slot_minutes': 30, 'capacity': 3, 'weekdays': (0, 1, 2, 3, 4, 5),
}


# ------------------------------------------------------------------ catalog

def _live_vendor(vendor_id):
    vendor = Vendor.objects.filter(pk=vendor_id, active=True, approval_status='approved').first()
    if not vendor:
        raise ServiceError('This care center is not available right now.', 404)
    return vendor


def _live_services(vendor):
    return VendorService.objects.live().filter(vendor=vendor).select_related(
        'vendor', 'service_category', 'category', 'parent')


def _category_chips():
    return [
        {'code': c.code, 'name': c.name}
        for c in ServiceCategory.objects.catalog().filter(active=True).order_by('display_order', 'name')
    ]


def browse_vendors(request, query='', category_code=''):
    location = get_session_location(request)
    config = PlatformSetting.get_solo()
    if not location:
        return {'needs_location': True, 'location': None, 'vendors': [], 'categories': _category_chips()}

    origin = (location['lat'], location['lng'])
    vendors = nearby_vendors(origin, config.max_search_radius_km if query else config.nearby_search_radius_km,
                             category_code=category_code or None)
    query = (query or '').strip().lower()
    if query:
        matching_ids = set(
            VendorService.objects.live()
            .filter(Q(name__icontains=query) | Q(doctor_name__icontains=query) | Q(parent__name__icontains=query))
            .values_list('vendor_id', flat=True))
        vendors = [
            v for v in vendors
            if query in v.name.lower() or query in (v.landmark or '').lower() or v.id in matching_ids
        ]
    return {
        'needs_location': False,
        'location': location,
        'radius_km': config.nearby_search_radius_km,
        'vendors': [serialize_vendor(v, origin) for v in vendors],
        'categories': _category_chips(),
    }


def vendor_detail(request, vendor_id, query='', type_filter=''):
    vendor = _live_vendor(vendor_id)
    location = get_session_location(request)
    origin = (location['lat'], location['lng']) if location else None

    services = _live_services(vendor)
    if query:
        services = services.filter(
            Q(name__icontains=query) | Q(description__icontains=query) | Q(doctor_name__icontains=query)
            | Q(parent__name__icontains=query))
    if type_filter:
        services = services.filter(service_type=type_filter)
    services = services.order_by('-is_featured', 'display_order', 'name')

    vendor_data = serialize_vendor(vendor, origin)
    vendor_data.update({
        'address': ', '.join(p for p in [vendor.address_line1, vendor.address_line2, vendor.city, vendor.pincode] if p),
        'description': vendor.description,
        'latitude': float(vendor.latitude) if vendor.latitude is not None else None,
        'longitude': float(vendor.longitude) if vendor.longitude is not None else None,
        'contact_number': vendor.contact_number,
    })
    type_counts = {}
    for service_type, label in VendorService.TYPE_CHOICES:
        count = _live_services(vendor).filter(service_type=service_type).count()
        if count:
            type_counts[service_type] = {'label': label, 'count': count}

    config = PlatformSetting.get_solo()
    items = []
    for service in services[:200]:
        row = serialize_service(service, origin)
        row['description'] = service.description
        row['preparation'] = service.preparation_instructions
        row['includes'] = service.includes if isinstance(service.includes, list) else []
        items.append(row)
    return {
        'vendor': vendor_data,
        'services': items,
        'types': type_counts,
        'allow_multiple': config.allow_multiple_services_per_appointment,
    }


# ------------------------------------------------------------------ pricing

def build_quote(vendor, service_ids):
    ids = [int(i) for i in dict.fromkeys(service_ids or [])]
    if not ids:
        raise ServiceError('Please select at least one test or service.')
    services = list(_live_services(vendor).filter(pk__in=ids))
    if len(services) != len(ids):
        raise ServiceError('Some selected items are no longer available. Please review your selection.')

    config = PlatformSetting.get_solo()
    if len(services) > 1 and not config.allow_multiple_services_per_appointment:
        raise ServiceError('Only one service can be booked per appointment.')
    if len({s.service_category_id for s in services}) > 1:
        raise ServiceError('Please book one type of care at a time (for example tests and a consultation separately).')

    # base / gst / total are what the customer pays. vendor_taxable is our rate before GST,
    # vendor is that rate plus the vendor's GST, which is what we eventually pay the vendor.
    lines = []
    totals = {k: Decimal('0') for k in ('base', 'gst', 'total', 'vendor', 'vendor_taxable', 'mrp')}
    for service in services:
        base, gst, payable = service.base_amount, service.gst_amount, service.payable_amount
        lines.append({
            'service': service, 'id': service.id, 'name': service.display_name, 'vendor_price': Decimal(service.vendor_price),
            'base': base, 'gst_percent': service.gst_percent, 'gst': gst, 'total': payable,
            'markup': base - Decimal(service.vendor_price),
            'duration': service.duration_minutes, 'fasting': service.fasting_required,
            'preparation': service.preparation_instructions,
        })
        totals['base'] += base
        totals['gst'] += gst
        totals['total'] += payable
        totals['vendor_taxable'] += Decimal(service.vendor_price)
        totals['vendor'] += service.vendor_payable_amount
        totals['mrp'] += Decimal(service.mrp or 0) if service.mrp and service.mrp > base else base

    savings = max(totals['mrp'] - totals['base'], Decimal('0'))
    return {
        'lines': lines,
        'category': services[0].service_category,
        'branch': services[0].branch,
        'totals': totals,
        'savings': savings,
        'duration': sum(line['duration'] for line in lines),
        'fasting': any(line['fasting'] for line in lines),
        'preparation': [{'name': l['name'], 'text': l['preparation']} for l in lines if l['preparation']],
    }


def serialize_quote(quote):
    totals = quote['totals']
    return {
        'items': [{
            'id': l['id'], 'name': l['name'], 'price': _money(l['base']), 'fasting': l['fasting'],
        } for l in quote['lines']],
        'subtotal': _money(totals['base']),
        'gst': _money(totals['gst']),
        'total': _money(totals['total']),
        'savings': _money(quote['savings']) if quote['savings'] else 0,
        'fasting': quote['fasting'],
        'preparation': quote['preparation'],
        'duration_minutes': quote['duration'],
        'category': quote['category'].name,
    }


# ------------------------------------------------------------------ slots

def _availability_rows(vendor, day):
    rows = list(vendor.availability.filter(active=True, weekday=day.weekday()))
    if vendor.availability.filter(active=True).exists():
        return [
            {'start': r.start_time, 'end': r.end_time, 'break_start': r.break_start, 'break_end': r.break_end,
             'slot_minutes': r.slot_duration_minutes, 'capacity': r.capacity_per_slot}
            for r in rows
        ]
    if day.weekday() in DEFAULT_HOURS['weekdays']:
        return [{k: DEFAULT_HOURS[k] for k in ('start', 'end', 'break_start', 'break_end', 'slot_minutes', 'capacity')}]
    return []


def _booked_counts(vendor, day, exclude_appointment_id=None):
    now = timezone.now()
    held = Q(status__in=SLOT_HOLDING_STATUSES) | Q(status=Appointment.STATUS_PENDING_PAYMENT, slot_hold_expires_at__gt=now)
    queryset = Appointment.objects.filter(vendor=vendor, scheduled_date=day).filter(held)
    if exclude_appointment_id:
        queryset = queryset.exclude(pk=exclude_appointment_id)
    counts = {}
    for start in queryset.values_list('start_time', flat=True):
        counts[start] = counts.get(start, 0) + 1
    return counts


def _period(slot_time):
    if slot_time.hour < 12:
        return 'morning'
    return 'afternoon' if slot_time.hour < 16 else 'evening'


def slots_for_day(vendor, day, exclude_appointment_id=None):
    today = timezone.localdate()
    now = timezone.localtime()
    if day < today or day > today + timedelta(days=BOOKING_WINDOW_DAYS):
        return []

    blocks = list(SlotBlock.objects.filter(vendor=vendor, date=day, active=True))
    if any(b.start_time is None for b in blocks):
        return []

    booked = _booked_counts(vendor, day, exclude_appointment_id)
    slots = []
    for window in _availability_rows(vendor, day):
        step = timedelta(minutes=window['slot_minutes'])
        cursor = datetime.combine(day, window['start'])
        end = datetime.combine(day, window['end'])
        while cursor + step <= end:
            start_t, finish_t = cursor.time(), (cursor + step).time()
            cursor += step

            in_break = window['break_start'] and window['break_end'] and start_t < window['break_end'] and finish_t > window['break_start']
            in_block = any(b.start_time and b.end_time and start_t < b.end_time and finish_t > b.start_time for b in blocks)
            too_soon = day == today and datetime.combine(day, start_t) < now.replace(tzinfo=None) + timedelta(minutes=LEAD_MINUTES)
            if in_break or in_block or too_soon:
                continue
            left = window['capacity'] - booked.get(start_t, 0)
            slots.append({
                'time': start_t.strftime('%H:%M'),
                'label': start_t.strftime('%I:%M %p').lstrip('0'),
                'period': _period(start_t),
                'available': left > 0,
                'left': max(left, 0),
            })
    return sorted(slots, key=lambda s: s['time'])


def _lock_current_slot(slots, day, current):
    """When moving an existing appointment, its own time can never be picked again."""
    if current and day == current[0]:
        marker = current[1].strftime('%H:%M')
        for slot in slots:
            if slot['time'] == marker:
                slot.update(available=False, left=0, current=True)
    return slots


def build_schedule(vendor_id, selected_date=None, exclude_appointment_id=None):
    vendor = _live_vendor(vendor_id)
    today = timezone.localdate()
    current = None
    if exclude_appointment_id:
        current = Appointment.objects.filter(pk=exclude_appointment_id, vendor=vendor).values_list(
            'scheduled_date', 'start_time').first()
    days, first_open = [], None
    for offset in range(BOOKING_WINDOW_DAYS + 1):
        day = today + timedelta(days=offset)
        day_slots = _lock_current_slot(slots_for_day(vendor, day, exclude_appointment_id), day, current)
        open_count = sum(1 for s in day_slots if s['available'])
        days.append({
            'date': day.isoformat(), 'day': day.strftime('%d'), 'weekday': day.strftime('%a'),
            'month': day.strftime('%b'), 'is_today': offset == 0, 'open_slots': open_count,
        })
        if first_open is None and open_count:
            first_open = day

    chosen = selected_date or first_open or today
    return {
        'days': days,
        'selected_date': chosen.isoformat(),
        'slots': _lock_current_slot(slots_for_day(vendor, chosen, exclude_appointment_id), chosen, current),
    }


def _ensure_slot_open(vendor, day, start_t, exclude_appointment_id=None):
    for slot in slots_for_day(vendor, day, exclude_appointment_id):
        if slot['time'] == start_t.strftime('%H:%M'):
            if not slot['available']:
                raise ServiceError('That time slot was just taken. Please pick another slot.', 409)
            return
    raise ServiceError('That time slot is not available. Please pick another slot.', 409)


# ------------------------------------------------------------------ booking

def _log_status(appointment, from_status, to_status, user, note=''):
    AppointmentStatusHistory.objects.create(
        appointment=appointment, from_status=from_status, to_status=to_status, changed_by=user, note=note)


@transaction.atomic
def create_booking(user, data, booked_by=None, source=None, hold_minutes=None):
    """`user` is the customer. Staff booking on someone's behalf pass booked_by, source and a longer hold."""
    booked_by = booked_by or user
    vendor = _live_vendor(data['vendor_id'])
    quote = build_quote(vendor, data['service_ids'])

    day, start_t = data['date'], data['time']
    _ensure_slot_open(vendor, day, start_t)

    config = PlatformSetting.get_solo()
    totals = quote['totals']
    slot_minutes = max(quote['duration'], 30)
    end_t = (datetime.combine(day, start_t) + timedelta(minutes=slot_minutes)).time()
    hold_until = timezone.now() + timedelta(minutes=hold_minutes or config.slot_hold_minutes)

    appointment = Appointment.objects.create(
        customer=user, booked_by=booked_by, vendor=vendor, branch=quote['branch'], service_category=quote['category'],
        booking_source=source or Appointment.SOURCE_CUSTOMER,
        patient_name=data['patient_name'], patient_age=data.get('patient_age'), patient_gender=data.get('patient_gender', ''),
        patient_mobile=data.get('patient_mobile') or user.contact_number, customer_notes=data.get('notes', ''),
        customer_gst_number=data.get('gst_number', ''), customer_gst_address=data.get('gst_address', ''),
        scheduled_date=day, start_time=start_t, end_time=end_t,
        base_amount=money(totals['base']), gst_amount=money(totals['gst']), total_amount=money(totals['total']),
        vendor_payable_amount=money(totals['vendor']), markup_amount=money(totals['base'] - totals['vendor_taxable']),
        status=Appointment.STATUS_PENDING_PAYMENT, slot_hold_expires_at=hold_until,
    )
    AppointmentItem.objects.bulk_create([
        AppointmentItem(
            appointment=appointment, service=line['service'], service_name=line['name'], vendor_price=line['vendor_price'],
            base_amount=line['base'], gst_percent=line['gst_percent'], gst_amount=line['gst'], total_amount=line['total'],
            markup_amount=line['markup'])
        for line in quote['lines']
    ])
    _log_status(appointment, '', appointment.status, booked_by,
                'Booked from the customer app' if booked_by == user else 'Booked by staff on behalf of the customer')
    link = PaymentLink.objects.create(
        customer=user, appointment=appointment, amount=appointment.total_amount, created_by=booked_by, expires_at=hold_until)
    ActivityLog.objects.create(
        user=booked_by, role=booked_by.role, action='appointment_created', entity_type='Appointment',
        entity_id=str(appointment.pk), description=f'{appointment.reference_number} created, awaiting payment')
    return appointment, link


# ------------------------------------------------------------------ view models

def expire_if_hold_lapsed(appointment):
    if (appointment.status == Appointment.STATUS_PENDING_PAYMENT and appointment.slot_hold_expires_at
            and appointment.slot_hold_expires_at <= timezone.now()):
        appointment.status = Appointment.STATUS_EXPIRED
        appointment.save(update_fields=['status', 'updated_at'])
        _log_status(appointment, Appointment.STATUS_PENDING_PAYMENT, Appointment.STATUS_EXPIRED, None, 'Payment not completed in time')
    return appointment


def _reschedule_state(appointment, config):
    if not config.allow_customer_reschedule:
        return False, 'Rescheduling is not available.'
    if appointment.status not in (Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_CONFIRMED):
        return False, 'This appointment can no longer be rescheduled.'
    if appointment.visit_status == Appointment.VISIT_VISITED:
        return False, 'This visit has already been marked, so it can no longer be rescheduled.'
    if appointment.reschedule_count >= config.max_reschedules_per_appointment:
        return False, f'You can reschedule an appointment only {config.max_reschedules_per_appointment} times.'
    # With the cutoff switched off a customer can still reschedule after the start time, until the visit is marked.
    if config.reschedule_cutoff_enabled and appointment.starts_at - timedelta(hours=config.reschedule_cutoff_hours) <= timezone.now():
        return False, f'Rescheduling closes {config.reschedule_cutoff_hours} hours before the appointment.'
    return True, ''


CANCELLABLE_STATUSES = (
    Appointment.STATUS_PENDING_PAYMENT, Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_CONFIRMED,
    Appointment.STATUS_RESCHEDULE_PENDING,
)


def _cancellation_charge(paid, config):
    """The part of what the customer paid that is kept when they cancel. Zero while charges are switched off."""
    if not config.cancellation_charge_enabled or paid <= 0:
        return Decimal('0.00')
    value = Decimal(config.cancellation_charge_value or 0)
    charge = paid * value / 100 if config.cancellation_charge_type == PlatformSetting.CHARGE_PERCENT else value
    return min(max(charge, Decimal('0')), paid).quantize(Decimal('0.01'))


def cancellation_state(appointment, config=None):
    """Can the customer cancel now, and what happens to their money. Used for the preview and the real cancel."""
    config = config or PlatformSetting.get_solo()
    paid = max(Decimal(appointment.amount_paid or 0) - Decimal(appointment.amount_refunded or 0), Decimal('0'))
    charge = _cancellation_charge(paid, config)
    state = {'allowed': False, 'reason': '', 'paid': paid, 'charge': charge, 'refund': paid - charge}
    if appointment.status not in CANCELLABLE_STATUSES:
        state['reason'] = 'This appointment can no longer be cancelled.'
    elif not config.allow_customer_cancellation:
        state['reason'] = 'Cancelling online is not available. Please contact support.'
    elif appointment.visit_status == Appointment.VISIT_VISITED:
        state['reason'] = 'This visit has already been marked, so it can no longer be cancelled.'
    elif (config.cancellation_cutoff_enabled and appointment.status != Appointment.STATUS_PENDING_PAYMENT
          and appointment.starts_at - timedelta(hours=config.cancellation_cutoff_hours) <= timezone.now()):
        state['reason'] = f'Cancelling closes {config.cancellation_cutoff_hours} hours before the appointment.'
    else:
        state['allowed'] = True
    return state


@transaction.atomic
def cancel_by_customer(user, appointment_id, reason=''):
    """Cancels the booking for the customer, frees the slot and queues the refund (full unless a charge applies)."""
    from Notification import services as notification_services
    from Payment import refunds

    appointment = Appointment.objects.select_for_update().filter(pk=appointment_id, customer=user).first()
    if not appointment:
        raise ServiceError('Appointment not found.', 404)
    state = cancellation_state(appointment)
    if not state['allowed']:
        raise ServiceError(state['reason'], 400)

    reason = (reason or '').strip()[:255] or 'Cancelled by the customer'
    queued = refunds.queue_refund(appointment, state['refund'], f'Cancelled by customer: {reason}', user)
    previous = appointment.status
    appointment.status = Appointment.STATUS_CANCELLED
    appointment.cancelled_at = timezone.now()
    appointment.cancelled_by = user
    appointment.cancelled_by_role = 'customer'
    appointment.cancellation_reason = reason
    appointment.cancellation_charge = state['charge']
    appointment.slot_hold_expires_at = None
    if queued:
        appointment.payment_status = Appointment.PAYMENT_REFUND_PENDING
    appointment.save()
    appointment.payment_links.filter(status=PaymentLink.STATUS_ACTIVE).update(status=PaymentLink.STATUS_CANCELLED)
    appointment.reschedules.filter(status=RescheduleRequest.STATUS_PENDING).update(
        status=RescheduleRequest.STATUS_EXPIRED, responded_at=timezone.now())

    note = f'Cancelled by customer: {reason}'
    if state['charge'] > 0:
        note += f' (cancellation charge of Rs {state["charge"]} kept)'
    if queued:
        note += f' (refund of Rs {queued} queued)'
    _log_status(appointment, previous, appointment.status, user, note)
    if previous != Appointment.STATUS_PENDING_PAYMENT:
        notification_services.appointment_cancelled(appointment, bool(queued), queued)
    return appointment


def _file_size_label(size):
    if size >= 1024 * 1024:
        return f'{size / (1024 * 1024):.1f} MB'
    return f'{max(1, round(size / 1024))} KB'


def _serialize_customer_document(doc):
    content_type = doc.content_type or ''
    is_pdf = content_type == 'application/pdf' or doc.original_filename.lower().endswith('.pdf')
    return {
        'id': doc.id, 'type': doc.document_type, 'type_label': doc.get_document_type_display(),
        'title': doc.title or doc.original_filename or doc.get_document_type_display(),
        'filename': doc.original_filename, 'size': _file_size_label(doc.file_size), 'remarks': doc.remarks,
        'uploaded_at': timezone.localtime(doc.created_at).strftime('%d %b %Y, %I:%M %p'),
        'is_image': content_type.startswith('image/'), 'is_pdf': is_pdf,
    }


def get_customer_document(user, appointment_id, document_id, download=False, ip=None):
    """Only released, active files that belong to the signed-in customer are ever streamed."""
    document = MedicalDocument.objects.filter(
        pk=document_id, appointment_id=appointment_id, customer=user, active=True,
        status=MedicalDocument.STATUS_RELEASED).first()
    if not document:
        raise ServiceError('This file is not available.', 404)
    DocumentAccessLog.objects.create(
        document=document, user=user, role='customer', ip_address=ip,
        action=DocumentAccessLog.ACTION_DOWNLOAD if download else DocumentAccessLog.ACTION_VIEW)
    return document


CANCELLED_BY_LABELS = {'customer': 'You', 'vendor': 'The care center', 'staff': 'Our team'}


def serialize_cancellation(appointment):
    """Who cancelled, why, and where the customer's refund stands."""
    from Payment.refunds import refund_summary

    summary = refund_summary(appointment)
    return {
        'by': appointment.cancelled_by_role or 'staff',
        'by_label': CANCELLED_BY_LABELS.get(appointment.cancelled_by_role, 'Our team'),
        'reason': appointment.cancellation_reason,
        'at': timezone.localtime(appointment.cancelled_at).strftime('%d %b %Y, %I:%M %p') if appointment.cancelled_at else '',
        'paid': _money(appointment.amount_paid),
        'charge': _money(summary['charge']),
        'refund': {
            'state': summary['state'], 'label': summary['label'], 'amount': _money(summary['amount']),
            'reference': summary['reference'], 'refund_ref': summary['refund_ref'],
            'completed_at': (timezone.localtime(summary['completed_at']).strftime('%d %b %Y')
                             if summary['completed_at'] else ''),
        },
    }


def serialize_appointment_detail(appointment):
    config = PlatformSetting.get_solo()
    can_reschedule, reason = _reschedule_state(appointment, config)
    cancel = cancellation_state(appointment, config)
    vendor = appointment.vendor
    link = appointment.payment_links.filter(status=PaymentLink.STATUS_ACTIVE).order_by('-created_at').first()
    pay_url = f'/pay/{link.token}/?open_tab=true' if link and link.is_usable and appointment.status == Appointment.STATUS_PENDING_PAYMENT else ''
    proposal = pending_reschedule(appointment) if appointment.status == Appointment.STATUS_RESCHEDULE_PENDING else None
    return {
        'pending_reschedule': ({
            'date_label': proposal.new_date.strftime('%A, %d %B %Y'),
            'time': proposal.new_start_time.strftime('%I:%M %p').lstrip('0'),
            'reason': proposal.reason,
            'by': 'vendor' if proposal.requested_by_role == 'vendor' else 'customer',
            'is_counter': proposal.is_counter,
            'old_date_label': proposal.old_date.strftime('%A, %d %B %Y'),
            'old_time': proposal.old_start_time.strftime('%I:%M %p').lstrip('0'),
        } if proposal else None),
        'id': appointment.id,
        'reference': appointment.reference_number,
        'status': appointment.status,
        'status_label': appointment.get_status_display(),
        'payment_status': appointment.payment_status,
        'payment_status_label': appointment.get_payment_status_display(),
        'vendor': {
            'id': vendor.id, 'name': vendor.name, 'category_label': vendor.get_category_display(),
            'address': ', '.join(p for p in [vendor.address_line1, vendor.address_line2, vendor.city] if p),
            'phone': vendor.contact_number,
            'latitude': float(vendor.latitude) if vendor.latitude is not None else None,
            'longitude': float(vendor.longitude) if vendor.longitude is not None else None,
        },
        'category': appointment.service_category.name,
        'patient': {
            'name': appointment.patient_name, 'age': appointment.patient_age,
            'gender': appointment.patient_gender, 'mobile': appointment.patient_mobile,
        },
        'notes': appointment.customer_notes,
        'gst_claim': ({'number': appointment.customer_gst_number, 'address': appointment.customer_gst_address}
                      if appointment.customer_gst_number else None),
        'date': appointment.scheduled_date.isoformat(),
        'date_label': appointment.scheduled_date.strftime('%A, %d %B %Y'),
        'time': appointment.start_time.strftime('%I:%M %p').lstrip('0'),
        'items': [{'name': i.service_name, 'price': _money(i.base_amount)} for i in appointment.items.all()],
        'amounts': {
            'subtotal': _money(appointment.base_amount), 'gst': _money(appointment.gst_amount),
            'total': _money(appointment.total_amount), 'paid': _money(appointment.amount_paid),
        },
        'pay_url': pay_url,
        'can_reschedule': can_reschedule,
        'reschedule_blocked_reason': '' if can_reschedule else reason,
        'reschedule_count': appointment.reschedule_count,
        'can_cancel': cancel['allowed'],
        'cancel_blocked_reason': cancel['reason'] if appointment.status in CANCELLABLE_STATUSES and not cancel['allowed'] else '',
        'cancel_preview': {
            'paid': _money(cancel['paid']), 'charge': _money(cancel['charge']), 'refund': _money(cancel['refund']),
        } if cancel['allowed'] else None,
        'cancellation': serialize_cancellation(appointment) if appointment.status == Appointment.STATUS_CANCELLED else None,
        'fasting': any(i.service and i.service.fasting_required for i in appointment.items.all()),
        'report_status': appointment.report_status,
        'documents': [
            _serialize_customer_document(d) for d in
            appointment.documents.filter(active=True, status=MedicalDocument.STATUS_RELEASED).order_by('document_type', '-created_at')],
        'timeline': [{
            'status': h.to_status, 'label': dict(Appointment.STATUS_CHOICES).get(h.to_status, h.to_status),
            'at': timezone.localtime(h.created_at).strftime('%d %b, %I:%M %p'), 'note': h.note,
        } for h in appointment.history.all()],
        'support': {'phone': config.support_phone, 'whatsapp': config.support_whatsapp, 'email': config.support_email},
    }


def list_customer_appointments(user, bucket='upcoming'):
    """`upcoming` = needs action or is booked ahead, `past` = done or no longer active."""
    queryset = Appointment.objects.filter(customer=user).select_related('vendor', 'service_category')
    for appointment in queryset.filter(status=Appointment.STATUS_PENDING_PAYMENT):
        expire_if_hold_lapsed(appointment)
    today = timezone.localdate()
    if bucket == 'past':
        queryset = queryset.filter(
            Q(status__in=[Appointment.STATUS_COMPLETED, Appointment.STATUS_NO_SHOW, Appointment.STATUS_CANCELLED, Appointment.STATUS_EXPIRED])
            | (Q(status__in=Appointment.UPCOMING_STATUSES) & Q(scheduled_date__lt=today))
        ).order_by('-scheduled_date', '-start_time')
    else:
        queryset = queryset.filter(
            Q(status=Appointment.STATUS_PENDING_PAYMENT)
            | (Q(status__in=Appointment.UPCOMING_STATUSES) & Q(scheduled_date__gte=today))
        ).order_by('scheduled_date', 'start_time')
    results = []
    for appointment in queryset[:60]:
        item = serialize_appointment(appointment)
        item['category_label'] = appointment.vendor.get_category_display()
        item['total'] = _money(appointment.total_amount)
        item['payment_status_label'] = appointment.get_payment_status_display()
        results.append(item)
    return {'bucket': bucket, 'appointments': results}


def get_customer_appointment(user, appointment_id):
    appointment = (
        Appointment.objects.filter(pk=appointment_id, customer=user)
        .select_related('vendor', 'service_category').prefetch_related('items__service', 'history').first())
    if not appointment:
        raise ServiceError('Appointment not found.', 404)
    return expire_if_hold_lapsed(appointment)


@transaction.atomic
def reschedule(user, appointment, day, start_t, reason=''):
    proposal = pending_reschedule(appointment) if appointment.status == Appointment.STATUS_RESCHEDULE_PENDING else None
    if proposal and proposal.requested_by_role == 'vendor':
        # The partner cannot take the original time, so the customer suggests another one and the partner must approve it.
        return request_reschedule(user, appointment, day, start_t, reason, counter=True)
    config = PlatformSetting.get_solo()
    allowed, message = _reschedule_state(appointment, config)
    if not allowed:
        raise ServiceError(message, 400)
    if not config.customer_reschedule_needs_vendor_approval:
        return apply_reschedule(user, appointment, day, start_t, reason)
    return request_reschedule(user, appointment, day, start_t, reason)


def _slot_end(appointment, day, start_t):
    length = datetime.combine(appointment.scheduled_date, appointment.end_time or appointment.start_time) - datetime.combine(
        appointment.scheduled_date, appointment.start_time)
    return (datetime.combine(day, start_t) + (length if length.total_seconds() > 0 else timedelta(minutes=30))).time()


def request_reschedule(user, appointment, day, start_t, reason='', counter=False):
    """Customer asks for a new time. The old time stays booked until the partner approves.

    `counter` means the customer is answering a partner proposal with another time."""
    if day == appointment.scheduled_date and start_t == appointment.start_time:
        raise ServiceError('Please choose a different date or time.')
    _ensure_slot_open(appointment.vendor, day, start_t, exclude_appointment_id=appointment.pk)
    appointment.reschedules.filter(status=RescheduleRequest.STATUS_PENDING).update(status=RescheduleRequest.STATUS_EXPIRED)
    proposal = RescheduleRequest.objects.create(
        appointment=appointment, requested_by=user, requested_by_role=user.role,
        old_date=appointment.scheduled_date, old_start_time=appointment.start_time,
        new_date=day, new_start_time=start_t, new_end_time=_slot_end(appointment, day, start_t), reason=reason[:255],
        is_counter=counter, status=RescheduleRequest.STATUS_PENDING)
    previous = appointment.status
    appointment.status = Appointment.STATUS_RESCHEDULE_PENDING
    appointment.save()
    _log_status(appointment, previous, appointment.status, user,
                f'Customer suggested {day:%d %b} {start_t:%I:%M %p} instead, waiting for the care center' if counter
                else f'Customer asked for {day:%d %b} {start_t:%I:%M %p}, waiting for the care center')
    from Notification import services as notification_services
    notification_services.reschedule_requested(appointment, proposal)
    return appointment


def apply_reschedule(user, appointment, day, start_t, reason=''):
    """Moves the visit. Customer rules (cutoff, max reschedules) are checked by the caller; staff skip them."""
    if day == appointment.scheduled_date and start_t == appointment.start_time:
        raise ServiceError('Please choose a different date or time.')
    _ensure_slot_open(appointment.vendor, day, start_t, exclude_appointment_id=appointment.pk)

    length = datetime.combine(appointment.scheduled_date, appointment.end_time or appointment.start_time) - datetime.combine(
        appointment.scheduled_date, appointment.start_time)
    new_end = (datetime.combine(day, start_t) + (length if length.total_seconds() > 0 else timedelta(minutes=30))).time()

    RescheduleRequest.objects.create(
        appointment=appointment, requested_by=user, requested_by_role=user.role,
        old_date=appointment.scheduled_date, old_start_time=appointment.start_time,
        new_date=day, new_start_time=start_t, new_end_time=new_end, reason=reason[:255],
        status=RescheduleRequest.STATUS_AUTO, responded_at=timezone.now())
    if appointment.reschedule_count == 0:
        appointment.original_date, appointment.original_start_time = appointment.scheduled_date, appointment.start_time
    appointment.scheduled_date, appointment.start_time, appointment.end_time = day, start_t, new_end
    appointment.reschedule_count += 1
    appointment.save()
    _log_status(appointment, appointment.status, appointment.status, user, f'Rescheduled to {day:%d %b} {start_t:%I:%M %p}')
    return appointment


def pending_reschedule(appointment):
    return appointment.reschedules.filter(status=RescheduleRequest.STATUS_PENDING).order_by('-created_at').first()


def resolve_pending_reschedule(user, appointment, request_row, accept, who, decline_reason=''):
    """Applies or drops a pending time change. `who` is the side answering: 'Customer' or 'Partner'."""
    if accept:
        _ensure_slot_open(appointment.vendor, request_row.new_date, request_row.new_start_time, exclude_appointment_id=appointment.pk)
        if appointment.reschedule_count == 0:
            appointment.original_date, appointment.original_start_time = appointment.scheduled_date, appointment.start_time
        appointment.scheduled_date = request_row.new_date
        appointment.start_time = request_row.new_start_time
        appointment.end_time = request_row.new_end_time
        appointment.reschedule_count += 1
        request_row.status = RescheduleRequest.STATUS_ACCEPTED
        note = f'{who} accepted the new time: {request_row.new_date:%d %b} {request_row.new_start_time:%I:%M %p}'
        appointment.status = Appointment.STATUS_CONFIRMED
        now = timezone.now()
        appointment.confirmed_at = appointment.confirmed_at or now
        if request_row.requested_by_role == 'vendor' or who == 'Partner':
            appointment.vendor_accepted_at = appointment.vendor_accepted_at or now
    else:
        request_row.status = RescheduleRequest.STATUS_REJECTED
        note = f'{who} kept the original time' + (f': {decline_reason.strip()}' if decline_reason.strip() else '')
        appointment.status = Appointment.STATUS_CONFIRMED if appointment.confirmed_at else Appointment.STATUS_AWAITING_VENDOR
    request_row.responded_at = timezone.now()
    request_row.save()
    appointment.save()
    _log_status(appointment, Appointment.STATUS_RESCHEDULE_PENDING, appointment.status, user, note[:255])
    from Notification import services as notification_services
    notification_services.reschedule_answered(appointment, request_row, accept, decline_reason)
    return appointment


@transaction.atomic
def respond_reschedule(user, appointment, accept):
    """Customer answers a new time proposed by the partner, or withdraws their own request."""
    request_row = pending_reschedule(appointment)
    if not request_row or appointment.status != Appointment.STATUS_RESCHEDULE_PENDING:
        raise ServiceError('There is no new time waiting for your answer.')
    if request_row.requested_by_role == 'vendor' and not accept:
        raise ServiceError('The original time is no longer available. Accept the new time or suggest another one.')
    if request_row.requested_by_role != 'vendor':
        if accept:
            raise ServiceError('This request is waiting for the care center to approve it.')
        if request_row.is_counter:
            raise ServiceError('The original time is no longer available, so this request cannot be withdrawn. Please wait for the care center.')
        request_row.status = RescheduleRequest.STATUS_EXPIRED
        request_row.responded_at = timezone.now()
        request_row.save()
        appointment.status = Appointment.STATUS_CONFIRMED if appointment.confirmed_at else Appointment.STATUS_AWAITING_VENDOR
        appointment.save()
        _log_status(appointment, Appointment.STATUS_RESCHEDULE_PENDING, appointment.status, user, 'Customer withdrew the new time request')
        return appointment
    return resolve_pending_reschedule(user, appointment, request_row, accept, 'Customer')


def distance_to_vendor(request, vendor):
    location = get_session_location(request)
    if not location or vendor.latitude is None:
        return None
    return round(haversine_km(location['lat'], location['lng'], float(vendor.latitude), float(vendor.longitude)), 1)
