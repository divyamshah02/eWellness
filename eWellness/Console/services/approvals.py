"""Everything a vendor or third party uploads waits here until staff approve it."""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from Catalog.models import VendorService
from Console import common
from Console.services import vendors
from DataSync.models import DataSyncBatch
from Vendor.models import Vendor


def summary():
    return {
        'tests': VendorService.objects.filter(Q(status=VendorService.STATUS_PENDING) | ~Q(pending_changes={})).count(),
        'vendors': Vendor.objects.filter(approval_status=Vendor.APPROVAL_PENDING).count(),
        'batches': DataSyncBatch.objects.filter(status=DataSyncBatch.STATUS_PENDING).count(),
    }


PRICE_LABELS = {'mrp': 'MRP', 'vendor_price': 'vendor rate'}


def _short(value, size=40):
    try:
        text = format(Decimal(str(value)).normalize(), 'f')
    except InvalidOperation:
        text = str(value)
    return text if len(text) <= size else text[:size - 1] + '...'


def _test_entry(s):
    is_new = s.status == VendorService.STATUS_PENDING
    if is_new and s.is_group:
        detail = 'Consultation with doctors. Each doctor is priced and approved separately'
    elif is_new:
        detail = f"MRP {_short(s.mrp)} and vendor rate {_short(s.vendor_price)}, before GST"
        if s.parent_id:
            about = ', '.join(p for p in (s.doctor_qualification,
                                          f"{s.doctor_experience_years} yrs" if s.doctor_experience_years else '') if p)
            detail = f"{about + '. ' if about else ''}{detail}"
    else:
        changes = [f"{PRICE_LABELS.get(k, k.replace('_', ' '))}: {_short(getattr(s, k, ''))} to {_short(v)}"
                   for k, v in s.pending_changes.items() if k != 'customer_price']
        detail = '; '.join(changes)
    return {
        'kind': 'test', 'id': s.id, 'title': s.display_name, 'subtitle': s.vendor.name,
        'tag': ('New doctor' if s.parent_id else 'New consultation' if s.is_group else 'New test') if is_new
        else 'Edit to a live test', 'detail': detail,
        'at': s.pending_changes_at or s.updated_at,
    }


def _vendor_entry(v):
    where = ', '.join(p for p in (v.get_category_display(), v.city) if p)
    return {
        'kind': 'vendor', 'id': v.id, 'title': v.name, 'subtitle': where, 'tag': 'New vendor',
        'detail': f"Sent via {v.get_source_display()}" + (f" ({v.partner_name})" if v.partner_name else ''),
        'at': v.created_at,
    }


def _batch_entry(b):
    source = (b.token.partner_name or b.token.name) if b.token else common.person_name(b.submitted_by)
    waiting = b.pending_count or b.total_records
    return {
        'kind': 'batch', 'id': b.id, 'title': b.batch_ref, 'subtitle': source or b.get_channel_display(),
        'tag': 'Upload batch', 'detail': f"{waiting} record(s) waiting, {b.get_data_type_display().lower()}",
        'at': b.created_at,
    }


def pending_queue(limit=10):
    """Newest first mix of everything waiting for a decision, shown on the dashboard."""
    tests = (VendorService.objects.filter(Q(status=VendorService.STATUS_PENDING) | ~Q(pending_changes={}))
             .select_related('vendor', 'parent').order_by('-updated_at')[:limit])
    new_vendors = Vendor.objects.filter(approval_status=Vendor.APPROVAL_PENDING).order_by('-created_at')[:limit]
    batches = (DataSyncBatch.objects.filter(status=DataSyncBatch.STATUS_PENDING)
               .select_related('token', 'submitted_by').order_by('-created_at')[:limit])
    entries = [_test_entry(s) for s in tests] + [_vendor_entry(v) for v in new_vendors] + [_batch_entry(b) for b in batches]
    entries.sort(key=lambda e: e['at'], reverse=True)
    counts = summary()
    for entry in entries:
        entry['at'] = common.iso(entry['at'])
    return {'total': sum(counts.values()), 'counts': counts, 'items': entries[:limit]}


def _batch_row(b):
    return {
        'id': b.id, 'ref': b.batch_ref, 'channel': b.channel, 'channel_label': b.get_channel_display(),
        'type': b.data_type, 'type_label': b.get_data_type_display(),
        'source': (b.token.partner_name or b.token.name) if b.token else common.person_name(b.submitted_by),
        'vendor_id': b.vendor_id, 'vendor': b.vendor.name if b.vendor else '',
        'total': b.total_records, 'created': b.created_count, 'updated': b.updated_count, 'failed': b.failed_count,
        'pending': b.pending_count, 'status': b.status, 'status_label': b.get_status_display(),
        'auto_approved': b.auto_approved, 'at': common.iso(b.created_at),
        'reviewed_by': common.person_name(b.reviewed_by), 'reviewed_at': common.iso(b.reviewed_at),
    }


def batch_listing(params):
    qs = DataSyncBatch.objects.select_related('token', 'vendor', 'submitted_by', 'reviewed_by')
    for field in ('status', 'channel', 'data_type'):
        if params.get(field):
            qs = qs.filter(**{field: params[field]})
    if params.get('vendor'):
        qs = qs.filter(vendor_id=params['vendor'])
    if params.get('date_from'):
        qs = qs.filter(created_at__date__gte=common.parse_date(params['date_from']))
    if params.get('date_to'):
        qs = qs.filter(created_at__date__lte=common.parse_date(params['date_to']))
    if params.get('q'):
        qs = qs.filter(Q(batch_ref__icontains=params['q']) | Q(vendor__name__icontains=params['q'])
                       | Q(token__partner_name__icontains=params['q']))
    return common.paginate(qs.order_by('-created_at'), params, _batch_row)


def _get_batch(batch_id):
    try:
        return DataSyncBatch.objects.select_related('token', 'vendor', 'submitted_by', 'reviewed_by').get(pk=batch_id)
    except DataSyncBatch.DoesNotExist:
        raise common.ServiceError("Upload batch not found.", 404)


def batch_detail(batch_id):
    batch = _get_batch(batch_id)
    data = _batch_row(batch)
    data['errors'] = batch.errors[:50] if isinstance(batch.errors, list) else []
    data['review_notes'] = batch.review_notes
    items = []
    for item in batch.items.select_related('service', 'service__vendor', 'vendor'):
        entry = {'id': item.id, 'action': item.action, 'payload': item.payload}
        if item.service:
            s = item.service
            entry.update(kind='test', name=s.name, vendor=s.vendor.name, status=s.status, has_pending=bool(s.pending_changes),
                         service_id=s.id, vendor_price=float(s.vendor_price), customer_price=float(s.customer_price),
                         pending_changes=s.pending_changes)
        elif item.vendor:
            v = item.vendor
            entry.update(kind='vendor', name=v.name, vendor=v.name, status=v.approval_status, vendor_id=v.id,
                         has_pending=False)
        items.append(entry)
    data['items'] = items
    return data


@transaction.atomic
def review_batch(actor, batch_id, approve, reason=''):
    batch = _get_batch(batch_id)
    if batch.status not in (DataSyncBatch.STATUS_PENDING, DataSyncBatch.STATUS_PARTIAL):
        raise common.ServiceError("This batch has already been reviewed.")
    if not approve and not reason.strip():
        raise common.ServiceError("Please give a reason for rejecting this upload.")
    handled = 0
    for item in batch.items.select_related('service', 'vendor'):
        if item.service and (item.service.status == VendorService.STATUS_PENDING or item.service.pending_changes):
            vendors.review_service(actor, item.service_id, approve, reason)
            handled += 1
        elif item.vendor and item.vendor.approval_status == Vendor.APPROVAL_PENDING:
            vendors.review(actor, item.vendor_id, approve, reason)
            handled += 1
    batch.status = DataSyncBatch.STATUS_APPROVED if approve else DataSyncBatch.STATUS_REJECTED
    batch.reviewed_by, batch.reviewed_at = actor, timezone.now()
    batch.review_notes = reason.strip()[:255]
    batch.pending_count = 0
    batch.save()
    common.log(actor, 'batch.approve' if approve else 'batch.reject', 'DataSyncBatch', batch.batch_ref,
               f"{handled} record(s)")
    return _batch_row(batch)


@transaction.atomic
def bulk_review(actor, kind, ids, approve, reason=''):
    """Approve or reject several tests or vendors from the queue in one go."""
    if not ids:
        raise common.ServiceError("Select at least one record.")
    for pk in ids:
        if kind == 'tests':
            vendors.review_service(actor, pk, approve, reason)
        elif kind == 'vendors':
            vendors.review(actor, pk, approve, reason)
        else:
            raise common.ServiceError("Unknown approval type.")
    return {'handled': len(ids)}
