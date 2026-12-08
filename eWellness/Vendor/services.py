import os
from datetime import date as date_cls, datetime, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from Appointment import services as appt
from Appointment.models import Appointment, AppointmentItem, RescheduleRequest, SlotBlock, VendorAvailability, WEEKDAY_CHOICES
from Catalog.models import TestCategory, VendorService, VendorServicePriceHistory
from Core.models import ActivityLog, PlatformSetting
from Finance.models import VendorPayout
from Medical.models import MedicalDocument
from utils.exceptions import ServiceError
from Notification import services as notification_services

PAGE_SIZE = 12
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {'.pdf', '.jpg', '.jpeg', '.png', '.webp'}
SENSITIVE_FIELDS = ('name', 'vendor_price', 'mrp', 'gst_percent', 'price_includes_gst')

VISIT_LABELS = {'pending': 'Visit pending', 'visited': 'Visited', 'not_visited': 'Not visited'}
REPORT_LABELS = {
    'not_applicable': 'No report', 'pending': 'Report pending', 'uploaded': 'Report submitted', 'released': 'Report released',
}
PAYOUT_TONES = {'draft': 'is-info', 'approved': 'is-info', 'paid': 'is-good', 'on_hold': 'is-warn', 'cancelled': 'is-bad'}


# ------------------------------------------------------------------ helpers

def get_vendor(user):
    vendor = getattr(user, 'vendor', None)
    if not vendor:
        raise ServiceError('No partner profile is linked to this login. Please contact support.', 403)
    return vendor


def _amt(value):
    return float(Decimal(value or 0).quantize(Decimal('0.01')))


def _parse_date(value):
    try:
        return date_cls.fromisoformat(value) if value else None
    except ValueError:
        raise ServiceError('Invalid date filter.')


def _page(queryset, params, size=PAGE_SIZE):
    try:
        page = max(int(params.get('page', 1)), 1)
    except (TypeError, ValueError):
        page = 1
    total = queryset.count()
    pages = max((total + size - 1) // size, 1)
    page = min(page, pages)
    start = (page - 1) * size
    return list(queryset[start:start + size]), {'page': page, 'pages': pages, 'total': total}


def _time_label(value):
    return value.strftime('%I:%M %p').lstrip('0') if value else ''


def _log(user, action, entity, entity_id, description):
    ActivityLog.objects.create(
        user=user, role=user.role, action=action, entity_type=entity, entity_id=str(entity_id), description=description)


# ------------------------------------------------------------------ appointments

def _vendor_appointments(vendor):
    return (Appointment.objects.filter(vendor=vendor)
            .exclude(status__in=[Appointment.STATUS_PENDING_PAYMENT, Appointment.STATUS_EXPIRED])
            .exclude(status=Appointment.STATUS_CANCELLED, amount_paid=0)
            .select_related('customer', 'service_category').prefetch_related('items', 'reschedules'))


CANCELLED_BY_VENDOR_VIEW = {'customer': 'the customer', 'vendor': 'your care center', 'staff': 'our team'}


def _cancellation_info(a):
    """Shown to the care center: who cancelled and why. No refund details, that is between us and the customer."""
    if a.status != Appointment.STATUS_CANCELLED:
        return None
    return {
        'by_label': CANCELLED_BY_VENDOR_VIEW.get(a.cancelled_by_role, 'our team'), 'reason': a.cancellation_reason,
        'at': timezone.localtime(a.cancelled_at).strftime('%d %b %Y, %I:%M %p') if a.cancelled_at else '',
    }


def _customer_request_ids():
    return RescheduleRequest.objects.filter(
        status=RescheduleRequest.STATUS_PENDING, requested_by_role='customer').values('appointment_id')


def _pending_change(a):
    if a.status != Appointment.STATUS_RESCHEDULE_PENDING:
        return None
    return next((r for r in a.reschedules.all() if r.status == RescheduleRequest.STATUS_PENDING), None)


def _is_customer_request_open(appointment):
    pending = appt.pending_reschedule(appointment) if appointment.status == Appointment.STATUS_RESCHEDULE_PENDING else None
    return bool(pending and pending.requested_by_role != 'vendor')


def _change_row(r):
    if not r:
        return None
    return {
        'is_counter': r.is_counter,
        'by': 'vendor' if r.requested_by_role == 'vendor' else 'customer',
        'old_date': r.old_date.strftime('%a, %d %b'), 'old_time': _time_label(r.old_start_time),
        'new_date': r.new_date.strftime('%a, %d %b'), 'new_time': _time_label(r.new_start_time),
        'reason': r.reason,
    }


def _tab_filter(tab, today):
    upcoming = Appointment.UPCOMING_STATUSES
    return {
        'new': Q(status=Appointment.STATUS_AWAITING_VENDOR) | Q(pk__in=_customer_request_ids()),
        'today': Q(scheduled_date=today, status__in=upcoming),
        'upcoming': Q(scheduled_date__gte=today, status__in=upcoming),
        'to_mark': Q(status=Appointment.STATUS_CONFIRMED, scheduled_date__lte=today),
        'reports': Q(visit_status=Appointment.VISIT_VISITED, report_status=Appointment.REPORT_PENDING),
        'completed': Q(status=Appointment.STATUS_COMPLETED),
        'cancelled': Q(status__in=[Appointment.STATUS_CANCELLED, Appointment.STATUS_NO_SHOW]),
        'all': Q(),
    }.get(tab, Q())


def _appointment_row(a):
    change = _change_row(_pending_change(a))
    if a.status == Appointment.STATUS_AWAITING_VENDOR:
        action = 'Approve this booking'
    elif change and change['by'] == 'customer':
        action = 'Approve or suggest another time' if change['is_counter'] else 'Approve new time'
    elif change:
        action = 'Waiting for customer'
    else:
        action = ''
    return {
        'change': change, 'action_label': action, 'cancellation': _cancellation_info(a),
        'needs_action': a.status == Appointment.STATUS_AWAITING_VENDOR or bool(change and change['by'] == 'customer'),
        'id': a.id, 'reference': a.reference_number, 'status': a.status, 'status_label': a.get_status_display(),
        'customer_name': a.customer.full_name or a.customer.contact_number,
        'patient_name': a.patient_name or a.customer.full_name,
        'date': a.scheduled_date.isoformat(), 'day': a.scheduled_date.strftime('%d'),
        'month': a.scheduled_date.strftime('%b'), 'weekday': a.scheduled_date.strftime('%a'),
        'time': _time_label(a.start_time), 'category': a.service_category.name,
        'services': [i.service_name for i in a.items.all()],
        'payable': _amt(a.vendor_payable_amount),
        'visit_status': a.visit_status, 'visit_label': VISIT_LABELS.get(a.visit_status, a.visit_status),
        'report_status': a.report_status, 'report_label': REPORT_LABELS.get(a.report_status, a.report_status),
    }


def appointment_counts(vendor):
    today = timezone.localdate()
    base = _vendor_appointments(vendor)
    return {tab: base.filter(_tab_filter(tab, today)).count()
            for tab in ('new', 'today', 'upcoming', 'to_mark', 'reports', 'completed', 'cancelled', 'all')}


def list_appointments(vendor, params):
    today = timezone.localdate()
    tab = params.get('tab', 'upcoming')
    queryset = _vendor_appointments(vendor).filter(_tab_filter(tab, today))

    query = (params.get('q') or '').strip()
    if query:
        queryset = queryset.filter(
            Q(reference_number__icontains=query) | Q(patient_name__icontains=query)
            | Q(customer__first_name__icontains=query) | Q(customer__contact_number__icontains=query)
            | Q(items__service_name__icontains=query)).distinct()
    category = params.get('category')
    if category:
        queryset = queryset.filter(service_category__code=category)
    start, end = _parse_date(params.get('date_from')), _parse_date(params.get('date_to'))
    if start:
        queryset = queryset.filter(scheduled_date__gte=start)
    if end:
        queryset = queryset.filter(scheduled_date__lte=end)

    descending = tab in ('completed', 'cancelled', 'all', 'reports')
    queryset = queryset.order_by(*(('-scheduled_date', '-start_time') if descending else ('scheduled_date', 'start_time')))
    rows, meta = _page(queryset, params)
    return {
        'tab': tab, 'counts': appointment_counts(vendor), 'appointments': [_appointment_row(a) for a in rows],
        'categories': [{'code': c.code, 'name': c.name} for c in vendor.service_categories.all()], **meta,
    }


def get_vendor_appointment(vendor, appointment_id):
    appointment = (
        Appointment.objects.filter(pk=appointment_id, vendor=vendor)
        .exclude(status__in=[Appointment.STATUS_PENDING_PAYMENT, Appointment.STATUS_EXPIRED])
        .select_related('customer', 'service_category').prefetch_related('items__service', 'history', 'documents', 'reschedules')
        .first())
    if not appointment:
        raise ServiceError('Appointment not found.', 404)
    return appointment


def _size_label(size):
    return f'{size / 1024:.0f} KB' if size < 1024 * 1024 else f'{size / (1024 * 1024):.1f} MB'


def _serialize_document(doc):
    return {
        'id': doc.id, 'type': doc.document_type, 'type_label': doc.get_document_type_display(),
        'title': doc.title or doc.original_filename, 'filename': doc.original_filename,
        'size': _size_label(doc.file_size), 'remarks': doc.remarks, 'status': doc.status,
        'status_label': doc.get_status_display(),
        'uploaded_at': timezone.localtime(doc.created_at).strftime('%d %b, %I:%M %p'),
        'is_image': doc.content_type.startswith('image/'),
        'is_pdf': doc.content_type == 'application/pdf' or doc.original_filename.lower().endswith('.pdf'),
    }


def serialize_vendor_appointment(appointment):
    config = PlatformSetting.get_solo()
    today = timezone.localdate()
    pending = appt.pending_reschedule(appointment)
    docs = [d for d in appointment.documents.all() if d.active]
    visited = appointment.visit_status == Appointment.VISIT_VISITED
    report_locked = appointment.report_status in (Appointment.REPORT_UPLOADED, Appointment.REPORT_RELEASED)
    can_reschedule = (
        config.allow_vendor_reschedule
        and (appointment.status in (Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_CONFIRMED)
             or _is_customer_request_open(appointment))
        and appointment.scheduled_date >= today)
    customer = appointment.customer
    taxable = min(sum((i.vendor_price * i.quantity for i in appointment.items.all()), Decimal('0')),
                  appointment.vendor_payable_amount)
    return {
        'id': appointment.id, 'reference': appointment.reference_number,
        'status': appointment.status, 'status_label': appointment.get_status_display(),
        'visit_status': appointment.visit_status, 'visit_label': VISIT_LABELS.get(appointment.visit_status, ''),
        'report_status': appointment.report_status, 'report_label': REPORT_LABELS.get(appointment.report_status, ''),
        'category': appointment.service_category.name,
        'date': appointment.scheduled_date.isoformat(), 'date_label': appointment.scheduled_date.strftime('%A, %d %B %Y'),
        'time': _time_label(appointment.start_time),
        'customer': {'name': customer.full_name or customer.contact_number, 'mobile': customer.contact_number},
        'patient': {
            'name': appointment.patient_name or customer.full_name, 'age': appointment.patient_age,
            'gender': appointment.patient_gender, 'mobile': appointment.patient_mobile or customer.contact_number,
        },
        'customer_notes': appointment.customer_notes,
        'items': [{
            'name': i.service_name, 'quantity': i.quantity, 'rate': _amt(i.vendor_price),
            'fasting': bool(i.service and i.service.fasting_required),
            'preparation': (i.service.preparation_instructions if i.service else ''),
        } for i in appointment.items.all()],
        'taxable': _amt(taxable), 'gst': _amt(appointment.vendor_payable_amount - taxable),
        'payable': _amt(appointment.vendor_payable_amount),
        'settled': bool(appointment.vendor_payout_id),
        'vendor_remarks': appointment.vendor_remarks,
        'reschedule_count': appointment.reschedule_count,
        'original': (f"{appointment.original_date:%d %b} at {_time_label(appointment.original_start_time)}"
                     if appointment.original_date else ''),
        'pending_reschedule': ({
        'date_label': pending.new_date.strftime('%a, %d %b'), 'time': _time_label(pending.new_start_time),
        'old_date_label': pending.old_date.strftime('%a, %d %b'), 'old_time': _time_label(pending.old_start_time),
        'by': 'vendor' if pending.requested_by_role == 'vendor' else 'customer',
        'is_counter': pending.is_counter,
        'reason': pending.reason,
        } if pending else None),
        'documents': [_serialize_document(d) for d in docs],
        'cancellation': _cancellation_info(appointment),
        'timeline': [{
            'label': dict(Appointment.STATUS_CHOICES).get(h.to_status, h.to_status),
            'at': timezone.localtime(h.created_at).strftime('%d %b, %I:%M %p'), 'note': h.note,
        } for h in appointment.history.all()],
        'actions': {
            'can_accept': appointment.status == Appointment.STATUS_AWAITING_VENDOR,
        'can_answer_reschedule': bool(pending and pending.requested_by_role != 'vendor'
                                      and appointment.status == Appointment.STATUS_RESCHEDULE_PENDING),
            'can_mark_visit': appointment.status == Appointment.STATUS_CONFIRMED and appointment.scheduled_date <= today,
            'mark_visit_hint': ('' if appointment.scheduled_date <= today else 'Visit can be marked on the appointment day.'),
            'can_reschedule': can_reschedule,
            'can_upload': visited and not report_locked,
            'can_submit_report': visited and not report_locked,
            'report_locked': report_locked,
            'can_edit_notes': appointment.status not in (Appointment.STATUS_CANCELLED,),
        },
    }


@transaction.atomic
def accept_appointment(user, appointment):
    if appointment.status != Appointment.STATUS_AWAITING_VENDOR:
        raise ServiceError('This appointment is not waiting for acceptance.')
    previous = appointment.status
    appointment.status = Appointment.STATUS_CONFIRMED
    appointment.vendor_accepted_at = appointment.confirmed_at = timezone.now()
    appointment.save()
    appt._log_status(appointment, previous, appointment.status, user, 'Accepted by the partner')
    notification_services.booking_approved(appointment)
    return appointment


@transaction.atomic
def mark_visit(user, appointment, visited, reason='', remarks=''):
    if appointment.status != Appointment.STATUS_CONFIRMED:
        raise ServiceError('Only a confirmed appointment can be marked.')
    if appointment.scheduled_date > timezone.localdate():
        raise ServiceError('The visit can be marked on the day of the appointment.')
    previous = appointment.status
    now = timezone.now()
    appointment.visit_marked_at, appointment.visit_marked_by = now, user
    notes = []
    if remarks.strip():
        notes.append(remarks.strip())
    if visited:
        appointment.visit_status = Appointment.VISIT_VISITED
        appointment.status = Appointment.STATUS_COMPLETED
        appointment.report_status = Appointment.REPORT_PENDING
        note = 'Patient visited'
    else:
        appointment.visit_status = Appointment.VISIT_NOT_VISITED
        appointment.status = Appointment.STATUS_NO_SHOW
        appointment.report_status = Appointment.REPORT_NOT_APPLICABLE
        notes.append(f'Not visited: {reason.strip()}')
        note = f'Patient did not visit: {reason.strip()}'[:255]
    if notes:
        appointment.vendor_remarks = '\n'.join(filter(None, [appointment.vendor_remarks] + notes))
    appointment.save()
    appt._log_status(appointment, previous, appointment.status, user, note)
    _log(user, 'visit_marked', 'Appointment', appointment.pk, f'{appointment.reference_number}: {note}')
    notification_services.visit_marked(appointment, visited)
    return appointment


@transaction.atomic
def propose_reschedule(user, appointment, day, start_t, reason=''):
    config = PlatformSetting.get_solo()
    if not config.allow_vendor_reschedule:
        raise ServiceError('Rescheduling by care centers is switched off.')
    answering = _is_customer_request_open(appointment)
    if appointment.status not in (Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_CONFIRMED) and not answering:
        raise ServiceError('This appointment can no longer be rescheduled.')
    if day == appointment.scheduled_date and start_t == appointment.start_time:
        raise ServiceError('Please choose a different date or time.')
    appt._ensure_slot_open(appointment.vendor, day, start_t, exclude_appointment_id=appointment.pk)

    length = (datetime.combine(appointment.scheduled_date, appointment.end_time or appointment.start_time)
              - datetime.combine(appointment.scheduled_date, appointment.start_time))
    new_end = (datetime.combine(day, start_t) + (length if length.total_seconds() > 0 else timedelta(minutes=30))).time()
    appointment.reschedules.filter(status=RescheduleRequest.STATUS_PENDING).update(status=RescheduleRequest.STATUS_EXPIRED)
    needs_confirmation = config.vendor_reschedule_needs_customer_confirmation or answering

    proposal = RescheduleRequest.objects.create(
        appointment=appointment, requested_by=user, requested_by_role=user.role,
        old_date=appointment.scheduled_date, old_start_time=appointment.start_time,
        new_date=day, new_start_time=start_t, new_end_time=new_end, reason=reason[:255],
        status=RescheduleRequest.STATUS_PENDING if needs_confirmation else RescheduleRequest.STATUS_AUTO,
        responded_at=None if needs_confirmation else timezone.now())
    old_when = f'{proposal.old_date:%a, %d %b %Y} at {proposal.old_start_time:%I:%M %p}'
    previous = appointment.status
    if needs_confirmation:
        appointment.status = Appointment.STATUS_RESCHEDULE_PENDING
        note = f'Partner proposed {day:%d %b} {start_t:%I:%M %p}, waiting for customer'
    else:
        if appointment.reschedule_count == 0:
            appointment.original_date, appointment.original_start_time = appointment.scheduled_date, appointment.start_time
        appointment.scheduled_date, appointment.start_time, appointment.end_time = day, start_t, new_end
        appointment.reschedule_count += 1
        note = f'Partner rescheduled to {day:%d %b} {start_t:%I:%M %p}'
    appointment.save()
    appt._log_status(appointment, previous, appointment.status, user, note)
    if needs_confirmation:
        notification_services.reschedule_requested(appointment, proposal)
    else:
        notification_services.appointment_rescheduled(appointment, old_when)
    return appointment


@transaction.atomic
def respond_customer_reschedule(user, appointment, accept, reason=''):
    """Partner approves or declines a new time the customer asked for."""
    request_row = appt.pending_reschedule(appointment)
    if (not request_row or appointment.status != Appointment.STATUS_RESCHEDULE_PENDING
            or request_row.requested_by_role == 'vendor'):
        raise ServiceError('There is no customer request waiting for your answer.')
    if not accept and request_row.is_counter:
        raise ServiceError('The customer cannot make the earlier time. Approve this time or suggest another one.')
    if not accept and not reason.strip():
        raise ServiceError('Please add a short reason so the customer knows why.')
    return appt.resolve_pending_reschedule(user, appointment, request_row, accept, 'Partner', decline_reason=reason)


def save_remarks(user, appointment, remarks):
    appointment.vendor_remarks = remarks.strip()
    appointment.save(update_fields=['vendor_remarks', 'updated_at'])
    return appointment


@transaction.atomic
def upload_document(user, appointment, data):
    if appointment.visit_status != Appointment.VISIT_VISITED:
        raise ServiceError('Mark the visit first, then upload prescriptions and reports.')
    if appointment.report_status in (Appointment.REPORT_UPLOADED, Appointment.REPORT_RELEASED):
        raise ServiceError('The report is already submitted. Contact support to change it.')
    upload = data['file']
    extension = os.path.splitext(upload.name)[1].lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ServiceError('Upload a PDF or an image (JPG, PNG, WEBP).')
    if upload.size > MAX_UPLOAD_BYTES:
        raise ServiceError('Files must be smaller than 10 MB.')
    document = MedicalDocument.objects.create(
        appointment=appointment, customer=appointment.customer, vendor=appointment.vendor,
        document_type=data['document_type'], title=data.get('title', '')[:200], file=upload,
        original_filename=upload.name[:255], content_type=upload.content_type or '', file_size=upload.size,
        remarks=data.get('remarks', ''), uploaded_by=user)
    return document


def get_document(vendor, appointment_id, document_id):
    document = MedicalDocument.objects.filter(
        pk=document_id, appointment_id=appointment_id, vendor=vendor, active=True).first()
    if not document:
        raise ServiceError('Document not found.', 404)
    return document


def delete_document(vendor, appointment, document_id):
    document = get_document(vendor, appointment.pk, document_id)
    if appointment.report_status in (Appointment.REPORT_UPLOADED, Appointment.REPORT_RELEASED):
        raise ServiceError('The report is already submitted. Contact support to change it.')
    document.active = False
    document.save(update_fields=['active', 'updated_at'])


@transaction.atomic
def submit_report(user, appointment):
    if appointment.visit_status != Appointment.VISIT_VISITED:
        raise ServiceError('Mark the visit first.')
    if appointment.report_status in (Appointment.REPORT_UPLOADED, Appointment.REPORT_RELEASED):
        raise ServiceError('The report is already submitted.')
    reports = appointment.documents.filter(active=True, document_type=MedicalDocument.TYPE_REPORT)
    if not reports.exists():
        raise ServiceError('Upload at least one report file before submitting.')
    config = PlatformSetting.get_solo()
    now = timezone.now()
    appointment.report_submitted_at = now
    if config.auto_release_reports:
        appointment.report_status = Appointment.REPORT_RELEASED
        appointment.documents.filter(active=True).update(status=MedicalDocument.STATUS_RELEASED, released_at=now)
    else:
        appointment.report_status = Appointment.REPORT_UPLOADED
    appointment.save()
    appt._log_status(appointment, appointment.status, appointment.status, user, 'Report submitted by the partner')
    _log(user, 'report_submitted', 'Appointment', appointment.pk, f'{appointment.reference_number} report submitted')
    notification_services.report_ready(appointment, appointment.report_status == Appointment.REPORT_RELEASED)
    return appointment


# ------------------------------------------------------------------ dashboard

def build_dashboard(vendor):
    today = timezone.localdate()
    base = _vendor_appointments(vendor)
    first_of_month = today.replace(day=1)
    completed = base.filter(status=Appointment.STATUS_COMPLETED)
    unsettled = completed.filter(vendor_payout__isnull=True)
    earned = completed.filter(scheduled_date__gte=first_of_month).aggregate(t=Sum('vendor_payable_amount'))['t']
    paid = VendorPayout.objects.filter(vendor=vendor, status=VendorPayout.STATUS_PAID).aggregate(t=Sum('net_payable'))['t']

    counts = appointment_counts(vendor)
    week = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        day_qs = base.filter(scheduled_date=day)
        week.append({
            'label': day.strftime('%a'), 'date': day.isoformat(),
            'total': day_qs.exclude(status=Appointment.STATUS_CANCELLED).count(),
            'completed': day_qs.filter(status=Appointment.STATUS_COMPLETED).count(),
        })

    schedule = base.filter(scheduled_date=today, status__in=Appointment.UPCOMING_STATUSES + (Appointment.STATUS_COMPLETED,)).order_by('start_time')[:8]
    attention = base.filter(
        Q(status=Appointment.STATUS_AWAITING_VENDOR)
        | Q(pk__in=_customer_request_ids())
        | Q(status=Appointment.STATUS_CONFIRMED, scheduled_date__lt=today)
        | Q(visit_status=Appointment.VISIT_VISITED, report_status=Appointment.REPORT_PENDING)
    ).order_by('scheduled_date', 'start_time')[:6]

    def reason(a):
        if a.status == Appointment.STATUS_AWAITING_VENDOR:
            return 'Review and accept booking'
        if a.status == Appointment.STATUS_RESCHEDULE_PENDING:
            return 'Review the new time'
        if a.status == Appointment.STATUS_CONFIRMED:
            return 'Mark visit status'
        return 'Upload the report'

    services = VendorService.objects.filter(vendor=vendor)
    return {
        'vendor': {'name': vendor.name, 'code': vendor.vendor_code, 'category': vendor.get_category_display()},
        'stats': {
            'today': counts['today'], 'new': counts['new'], 'upcoming': counts['upcoming'],
            'reports_pending': counts['reports'], 'to_mark': counts['to_mark'],
            'earned_month': _amt(earned), 'unsettled': _amt(unsettled.aggregate(t=Sum('vendor_payable_amount'))['t']),
            'unsettled_count': unsettled.count(), 'paid_total': _amt(paid),
            'tests_live': services.filter(status='approved', active=True).count(),
            'tests_pending': services.filter(Q(status='pending') | ~Q(pending_changes={})).count(),
        },
        'week': week,
        'schedule': [_appointment_row(a) for a in schedule],
        'attention': [{**_appointment_row(a), 'reason': reason(a)} for a in attention],
        'approval_status': vendor.approval_status,
    }


# ------------------------------------------------------------------ tests / services

def doctor_info(s):
    """The doctor details carried by a child service, or None for an ordinary test or a group."""
    if not s.parent_id:
        return None
    return {
        'name': s.doctor_name or s.name, 'qualification': s.doctor_qualification,
        'experience_years': s.doctor_experience_years, 'registration_no': s.doctor_registration_no,
        'languages': s.doctor_languages,
    }


def _service_row(s):
    pending = s.pending_changes or {}
    return {
        'is_group': s.is_group, 'parent_id': s.parent_id, 'parent_name': s.parent.name if s.parent_id else '',
        'doctor': doctor_info(s), 'display_name': s.display_name,
        'id': s.id, 'name': s.name, 'code': s.code, 'service_type': s.service_type,
        'service_type_label': s.get_service_type_display(),
        'service_category': {'id': s.service_category_id, 'name': s.service_category.name},
        'category': {'id': s.category_id, 'name': s.category.name} if s.category else None,
        'description': s.description, 'includes': s.includes or [],
        'preparation_instructions': s.preparation_instructions, 'sample_type': s.sample_type,
        'fasting_required': s.fasting_required, 'home_collection_available': s.home_collection_available,
        'report_tat_hours': s.report_tat_hours, 'duration_minutes': s.duration_minutes,
        'mrp': _amt(s.mrp), 'vendor_price': _amt(s.vendor_price), 'gst_percent': _amt(s.gst_percent),
        'gst_amount': _amt(s.vendor_gst_amount), 'payable': _amt(s.vendor_payable_amount),
        'status': s.status, 'status_label': s.get_status_display(), 'active': s.active,
        'is_live': s.is_live, 'rejection_reason': s.rejection_reason,
        'pending_changes': {k: v for k, v in pending.items() if k != 'customer_price'},
        'updated_at': timezone.localtime(s.updated_at).strftime('%d %b %Y'),
    }


def service_options(vendor):
    categories = vendor.service_categories.filter(active=True)
    return {
        'service_categories': [{'id': c.id, 'name': c.name, 'code': c.code} for c in categories],
        'test_categories': [
            {'id': t.id, 'name': t.name, 'service_category_id': t.service_category_id}
            for t in TestCategory.objects.filter(active=True)],
        'types': [{'value': v, 'label': l} for v, l in VendorService.TYPE_CHOICES],
        'default_gst': _amt(PlatformSetting.get_solo().default_gst_rate),
        'auto_approve': PlatformSetting.get_solo().auto_approve_vendor_data,
    }


def list_services(vendor, params):
    queryset = VendorService.objects.filter(vendor=vendor).select_related('service_category', 'category', 'parent')
    base = queryset
    query = (params.get('q') or '').strip()
    if query:
        queryset = queryset.filter(
            Q(name__icontains=query) | Q(code__icontains=query) | Q(doctor_name__icontains=query)
            | Q(parent__name__icontains=query))
    status = params.get('status')
    if status == 'changes':
        queryset = queryset.exclude(pending_changes={})
    elif status == 'inactive':
        queryset = queryset.filter(active=False)
    elif status in ('approved', 'pending', 'rejected'):
        queryset = queryset.filter(status=status, active=True)
    if params.get('type'):
        queryset = queryset.filter(service_type=params['type'])
    if params.get('category'):
        queryset = queryset.filter(service_category__code=params['category'])
    ordering = {
        'name': 'name', 'price_low': 'vendor_price', 'price_high': '-vendor_price', 'recent': '-updated_at',
    }.get(params.get('sort'), 'name')
    # A doctor is shown inside their consultation, so the page is made of top level rows. A consultation
    # appears when it matches or when one of its doctors does, and always carries all of its doctors.
    matched = queryset
    top_ids = set(matched.filter(parent__isnull=True).values_list('id', flat=True))
    top_ids |= set(matched.filter(parent__isnull=False).values_list('parent_id', flat=True))
    rows, meta = _page(base.filter(id__in=top_ids).order_by(ordering), params)
    doctors_by_group = {}
    group_ids = [s.id for s in rows if s.is_group]
    if group_ids:
        for doctor in base.filter(parent_id__in=group_ids).order_by('doctor_name', 'name'):
            doctors_by_group.setdefault(doctor.parent_id, []).append(doctor)
    counts = {
        'all': base.count(),
        'approved': base.filter(status='approved', active=True).count(),
        'pending': base.filter(status='pending', active=True).count(),
        'rejected': base.filter(status='rejected', active=True).count(),
        'changes': base.exclude(pending_changes={}).count(),
        'inactive': base.filter(active=False).count(),
    }
    services = []
    for s in rows:
        row = _service_row(s)
        if s.is_group:
            row['doctors'] = [_service_row(d) for d in doctors_by_group.get(s.id, [])]
        services.append(row)
    return {'services': services, 'counts': counts, **meta}


def get_service(vendor, service_id):
    service = VendorService.objects.filter(pk=service_id, vendor=vendor).select_related(
        'service_category', 'category', 'parent').first()
    if not service:
        raise ServiceError('Test not found.', 404)
    return service


def _validated_categories(vendor, data):
    category = vendor.service_categories.filter(pk=data['service_category_id'], active=True).first()
    if not category:
        raise ServiceError('Choose one of the service types your centre offers.')
    test_category = None
    if data.get('category_id'):
        test_category = TestCategory.objects.filter(pk=data['category_id'], active=True).first()
        if not test_category:
            raise ServiceError('Choose a valid test group.')
    return category, test_category


def _record_price(service, old_vendor, old_customer, user, reason):
    if old_vendor != service.vendor_price or old_customer != service.customer_price:
        VendorServicePriceHistory.objects.create(
            service=service, old_vendor_price=old_vendor, new_vendor_price=service.vendor_price,
            old_customer_price=old_customer, new_customer_price=service.customer_price,
            changed_by=user, reason=reason)


def _own_group(vendor, group_id):
    group = VendorService.objects.filter(
        pk=group_id, vendor=vendor, is_group=True, parent__isnull=True).select_related('service_category', 'category').first()
    if not group:
        raise ServiceError('Choose one of your consultations to add this doctor to.')
    return group


def _doctor_fields(data):
    return {
        'doctor_name': data['doctor_name'].strip(), 'doctor_qualification': data['doctor_qualification'].strip(),
        'doctor_experience_years': data['doctor_experience_years'],
        'doctor_registration_no': data['doctor_registration_no'].strip(),
        'doctor_languages': data['doctor_languages'].strip(),
    }


@transaction.atomic
def create_service(user, vendor, data):
    parent = _own_group(vendor, data['parent_id']) if data['parent_id'] else None
    if parent:
        category, test_category = parent.service_category, parent.category
    else:
        category, test_category = _validated_categories(vendor, data)
    config = PlatformSetting.get_solo()
    service = VendorService(
        vendor=vendor, service_category=category, category=test_category, name=data['name'].strip(),
        parent=parent, is_group=data['is_group'], **(_doctor_fields(data) if parent else {}),
        service_type=data['service_type'], code=data['code'], description=data['description'],
        includes=[i.strip() for i in data['includes'] if i.strip()],
        preparation_instructions=data['preparation_instructions'], sample_type=data['sample_type'],
        fasting_required=data['fasting_required'], home_collection_available=data['home_collection_available'],
        report_tat_hours=data['report_tat_hours'], duration_minutes=data['duration_minutes'],
        mrp=data['mrp'], vendor_price=data['vendor_price'], gst_percent=data['gst_percent'],
        price_includes_gst=data['price_includes_gst'], submitted_via=VendorService.SOURCE_VENDOR_PORTAL,
        status=VendorService.STATUS_APPROVED if config.auto_approve_vendor_data else VendorService.STATUS_PENDING)
    service.save()
    _record_price(service, None, None, user, 'Created from the partner portal')
    _log(user, 'service_created', 'VendorService', service.pk, f'{service.name} created ({service.status})')
    return service


@transaction.atomic
def update_service(user, vendor, service, data):
    if service.parent_id and not data['parent_id']:
        raise ServiceError('A doctor always belongs to a consultation.')
    if service.parent_id and data['parent_id'] != service.parent_id:
        raise ServiceError('A doctor cannot be moved to another consultation. Add them there instead.')
    if service.is_group != data['is_group']:
        raise ServiceError('A consultation cannot be turned into a test, or the other way round.')
    config = PlatformSetting.get_solo()

    if service.parent_id:
        category, test_category = service.service_category, service.category
        for field, value in _doctor_fields(data).items():
            if field != 'doctor_name':
                setattr(service, field, value)
    else:
        category, test_category = _validated_categories(vendor, data)

    service.service_category, service.category = category, test_category
    service.service_type, service.code = data['service_type'], data['code']
    service.description, service.preparation_instructions = data['description'], data['preparation_instructions']
    service.includes = [i.strip() for i in data['includes'] if i.strip()]
    service.sample_type, service.fasting_required = data['sample_type'], data['fasting_required']
    service.home_collection_available = data['home_collection_available']
    service.report_tat_hours, service.duration_minutes = data['report_tat_hours'], data['duration_minutes']

    incoming = {
        'name': data['name'].strip(), 'mrp': data['mrp'], 'vendor_price': data['vendor_price'],
        'gst_percent': data['gst_percent'], 'price_includes_gst': data['price_includes_gst'],
    }
    if service.parent_id:
        incoming['doctor_name'] = data['doctor_name'].strip()
    changed = {k: v for k, v in incoming.items() if getattr(service, k) != v}
    hold_for_review = service.status == VendorService.STATUS_APPROVED and not config.auto_approve_vendor_data and changed

    old_vendor, old_customer = service.vendor_price, service.customer_price
    if hold_for_review:
        pending = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in changed.items()}
        if 'mrp' in changed:
            pending['customer_price'] = str(incoming['mrp'])
        service.pending_changes = pending
        service.pending_changes_at = timezone.now()
        note = 'changes sent for approval'
    else:
        for field, value in changed.items():
            setattr(service, field, value)
        if service.status != VendorService.STATUS_APPROVED:
            service.status = VendorService.STATUS_APPROVED if config.auto_approve_vendor_data else VendorService.STATUS_PENDING
            service.rejection_reason = ''
        note = 'updated'
    service.save()
    if service.is_group:
        service.doctors.update(service_category=category, category=test_category)
    if not hold_for_review:
        _record_price(service, old_vendor, old_customer, user, 'Edited from the partner portal')
    _log(user, 'service_updated', 'VendorService', service.pk, f'{service.name} {note}')
    return service, bool(hold_for_review)


def discard_pending_changes(user, service):
    if not service.pending_changes:
        raise ServiceError('There are no pending changes.')
    service.pending_changes, service.pending_changes_at = {}, None
    service.save()
    return service


def set_service_active(user, service, active):
    service.active = active
    service.save(update_fields=['active', 'updated_at'])
    _log(user, 'service_toggled', 'VendorService', service.pk, f'{service.name} {"activated" if active else "deactivated"}')
    return service


@transaction.atomic
def delete_service(user, service):
    name = service.name
    booked = service.appointment_items.exists() or (
        service.is_group and AppointmentItem.objects.filter(service__parent=service).exists())
    if booked:
        service.active = False
        service.save(update_fields=['active', 'updated_at'])
        _log(user, 'service_deactivated', 'VendorService', service.pk, f'{name} deactivated (has bookings)')
        return 'deactivated'
    _log(user, 'service_deleted', 'VendorService', service.pk, f'{name} deleted')
    service.delete()
    return 'deleted'


# ------------------------------------------------------------------ profile

def _mask(value):
    return f"{'*' * max(len(value) - 4, 0)}{value[-4:]}" if value else ''


def serialize_profile(vendor):
    return {
        'name': vendor.name, 'code': vendor.vendor_code, 'category': vendor.get_category_display(),
        'approval_status': vendor.approval_status, 'approval_label': vendor.get_approval_status_display(),
        'accreditations': vendor.accreditations, 'gst_number': vendor.gst_number, 'pan_number': vendor.pan_number,
        'registration_number': vendor.registration_number, 'tds_percent': _amt(vendor.tds_percent),
        'service_categories': [c.name for c in vendor.service_categories.all()],
        'description': vendor.description, 'website': vendor.website, 'email': vendor.email,
        'contact_number': vendor.contact_number, 'alternate_contact_number': vendor.alternate_contact_number,
        'contact_person_name': vendor.contact_person_name, 'contact_person_designation': vendor.contact_person_designation,
        'contact_person_phone': vendor.contact_person_phone, 'contact_person_email': vendor.contact_person_email,
        'address_line1': vendor.address_line1, 'address_line2': vendor.address_line2, 'landmark': vendor.landmark,
        'city': vendor.city, 'state': vendor.state, 'pincode': vendor.pincode,
        'facilities': vendor.facilities or [],
        'bank_account_name': vendor.bank_account_name, 'bank_name': vendor.bank_name,
        'bank_account_number': vendor.bank_account_number, 'bank_account_masked': _mask(vendor.bank_account_number),
        'bank_ifsc': vendor.bank_ifsc, 'upi_id': vendor.upi_id,
        'login_mobile': vendor.user.contact_number if vendor.user else '',
    }


def update_profile(user, vendor, data):
    for field in (
            'description', 'website', 'email', 'contact_number', 'alternate_contact_number', 'contact_person_name',
            'contact_person_designation', 'contact_person_phone', 'contact_person_email', 'address_line1',
            'address_line2', 'landmark', 'city', 'state', 'pincode', 'facilities', 'bank_account_name', 'bank_name',
            'bank_account_number', 'upi_id'):
        setattr(vendor, field, data[field])
    vendor.bank_ifsc = data['bank_ifsc'].upper()
    vendor.save()
    _log(user, 'vendor_profile_updated', 'Vendor', vendor.pk, f'{vendor.name} profile updated')
    return serialize_profile(vendor)


def serialize_availability(vendor):
    rows = {r.weekday: r for r in vendor.availability.filter(active=True)}
    days = []
    for weekday, label in WEEKDAY_CHOICES:
        row = rows.get(weekday)
        days.append({
            'weekday': weekday, 'label': label, 'enabled': bool(row),
            'start': (row.start_time if row else datetime.strptime('09:00', '%H:%M').time()).strftime('%H:%M'),
            'end': (row.end_time if row else datetime.strptime('18:00', '%H:%M').time()).strftime('%H:%M'),
            'break_start': row.break_start.strftime('%H:%M') if row and row.break_start else '',
            'break_end': row.break_end.strftime('%H:%M') if row and row.break_end else '',
            'slot_minutes': row.slot_duration_minutes if row else 30, 'capacity': row.capacity_per_slot if row else 3,
        })
    blocks = vendor.slot_blocks.filter(active=True, date__gte=timezone.localdate()).order_by('date')
    return {
        'configured': bool(rows), 'days': days,
        'blocks': [{
            'id': b.id, 'date': b.date.isoformat(), 'label': b.date.strftime('%a, %d %b %Y'),
            'window': (f'{_time_label(b.start_time)} - {_time_label(b.end_time)}' if b.start_time else 'Whole day'),
            'reason': b.reason,
        } for b in blocks],
    }


@transaction.atomic
def save_availability(user, vendor, days):
    enabled = [d for d in days if d['enabled']]
    if not enabled:
        raise ServiceError('Keep at least one working day switched on.')
    for d in enabled:
        if not d['start'] or not d['end'] or d['end'] <= d['start']:
            raise ServiceError('Closing time must be after opening time.')
        if bool(d['break_start']) != bool(d['break_end']) or (
                d['break_start'] and (d['break_end'] <= d['break_start'] or d['break_start'] < d['start'] or d['break_end'] > d['end'])):
            raise ServiceError('Check the break time. It must sit inside working hours.')
    vendor.availability.all().delete()
    VendorAvailability.objects.bulk_create([
        VendorAvailability(
            vendor=vendor, weekday=d['weekday'], start_time=d['start'], end_time=d['end'],
            break_start=d['break_start'], break_end=d['break_end'], slot_duration_minutes=d['slot_minutes'],
            capacity_per_slot=d['capacity'], managed_by='vendor')
        for d in enabled])
    _log(user, 'availability_updated', 'Vendor', vendor.pk, 'Weekly hours updated')
    return serialize_availability(vendor)


def add_block(user, vendor, data):
    if data['date'] < timezone.localdate():
        raise ServiceError('Choose today or a future date.')
    if bool(data['start_time']) != bool(data['end_time']) or (
            data['start_time'] and data['end_time'] <= data['start_time']):
        raise ServiceError('Give both a start and an end time, or leave both empty to block the whole day.')
    SlotBlock.objects.create(
        vendor=vendor, date=data['date'], start_time=data['start_time'], end_time=data['end_time'],
        reason=data['reason'], created_by=user)
    return serialize_availability(vendor)


def remove_block(vendor, block_id):
    block = SlotBlock.objects.filter(pk=block_id, vendor=vendor).first()
    if not block:
        raise ServiceError('Block not found.', 404)
    block.delete()
    return serialize_availability(vendor)


# ------------------------------------------------------------------ finance

def _earnings_qs(vendor):
    return Appointment.objects.filter(vendor=vendor, status=Appointment.STATUS_COMPLETED).select_related('customer').prefetch_related('items')


def finance_summary(vendor):
    today = timezone.localdate()
    earnings = _earnings_qs(vendor)
    unsettled = earnings.filter(vendor_payout__isnull=True)
    payouts = VendorPayout.objects.filter(vendor=vendor)

    def total(qs, field):
        return _amt(qs.aggregate(t=Sum(field))['t'])

    paid = payouts.filter(status=VendorPayout.STATUS_PAID)
    upcoming = Appointment.objects.filter(
        vendor=vendor, status__in=Appointment.UPCOMING_STATUSES, scheduled_date__gte=today)
    last = paid.order_by('-paid_at', '-period_to').first()
    return {
        'unsettled': total(unsettled, 'vendor_payable_amount'), 'unsettled_count': unsettled.count(),
        'in_process': total(payouts.filter(status__in=[VendorPayout.STATUS_DRAFT, VendorPayout.STATUS_APPROVED]), 'net_payable'),
        'on_hold': total(payouts.filter(status=VendorPayout.STATUS_ON_HOLD), 'net_payable'),
        'paid_total': total(paid, 'net_payable'),
        'paid_this_month': total(paid.filter(paid_at__year=today.year, paid_at__month=today.month), 'net_payable'),
        'upcoming_value': total(upcoming, 'vendor_payable_amount'), 'upcoming_count': upcoming.count(),
        'last_payout': {
            'ref': last.payout_ref, 'amount': _amt(last.net_payable),
            'date': timezone.localtime(last.paid_at).strftime('%d %b %Y') if last.paid_at else '',
        } if last else None,
        'bank_ready': bool(vendor.bank_account_number and vendor.bank_ifsc) or bool(vendor.upi_id),
    }


def _payout_row(p):
    return {
        'id': p.id, 'ref': p.payout_ref, 'status': p.status, 'status_label': p.get_status_display(),
        'tone': PAYOUT_TONES.get(p.status, ''),
        'period': f'{p.period_from:%d %b} - {p.period_to:%d %b %Y}',
        'appointments': p.appointments_count, 'gross': _amt(p.vendor_payable), 'event_expenses': _amt(p.event_expenses),
        'refund_adjustments': _amt(p.refund_adjustments), 'tds': _amt(p.tds_amount), 'net': _amt(p.net_payable),
        'paid_at': timezone.localtime(p.paid_at).strftime('%d %b %Y') if p.paid_at else '',
        'utr': p.utr_number, 'mode': p.payment_mode,
    }


def list_payouts(vendor, params):
    queryset = VendorPayout.objects.filter(vendor=vendor)
    status = params.get('status')
    if status:
        queryset = queryset.filter(status=status)
    start, end = _parse_date(params.get('date_from')), _parse_date(params.get('date_to'))
    if start:
        queryset = queryset.filter(period_to__gte=start)
    if end:
        queryset = queryset.filter(period_from__lte=end)
    query = (params.get('q') or '').strip()
    if query:
        queryset = queryset.filter(Q(payout_ref__icontains=query) | Q(utr_number__icontains=query))
    rows, meta = _page(queryset.order_by('-period_to', '-id'), params)
    return {'payouts': [_payout_row(p) for p in rows], 'statuses': [
        {'value': v, 'label': l} for v, l in VendorPayout.STATUS_CHOICES], **meta}


def payout_detail(vendor, payout_id):
    payout = VendorPayout.objects.filter(pk=payout_id, vendor=vendor).first()
    if not payout:
        raise ServiceError('Payout not found.', 404)
    appointments = payout.appointments.select_related('customer').prefetch_related('items').order_by('scheduled_date')
    return {**_payout_row(payout), 'notes': payout.notes, 'invoice_number': payout.vendor_invoice_number,
            'appointment_rows': [{**_appointment_row(a)} for a in appointments]}


def list_earnings(vendor, params):
    queryset = _earnings_qs(vendor)
    settlement = params.get('settlement')
    if settlement == 'settled':
        queryset = queryset.filter(vendor_payout__isnull=False)
    elif settlement == 'unsettled':
        queryset = queryset.filter(vendor_payout__isnull=True)
    start, end = _parse_date(params.get('date_from')), _parse_date(params.get('date_to'))
    if start:
        queryset = queryset.filter(scheduled_date__gte=start)
    if end:
        queryset = queryset.filter(scheduled_date__lte=end)
    query = (params.get('q') or '').strip()
    if query:
        queryset = queryset.filter(
            Q(reference_number__icontains=query) | Q(patient_name__icontains=query) | Q(items__service_name__icontains=query)).distinct()
    total = queryset.aggregate(t=Sum('vendor_payable_amount'))['t']
    rows, meta = _page(queryset.order_by('-scheduled_date', '-start_time'), params)
    return {
        'earnings': [{**_appointment_row(a), 'settled': bool(a.vendor_payout_id),
                      'payout_ref': a.vendor_payout.payout_ref if a.vendor_payout_id else ''} for a in rows],
        'filtered_total': _amt(total), **meta,
    }
