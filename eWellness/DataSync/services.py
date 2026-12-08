"""Business rules behind the public push API.

What an external party may and may not do:
  * Third party keys create and update only the vendors they own (matched by their own `external_id`).
  * Vendor keys touch only their own vendor's tests. Nothing else is reachable.
  * New vendors and new tests wait in the staff Approvals queue (unless auto approval is on for the key
    or the platform). Price and name changes to a live test also wait; the live price never moves silently.
  * Identity and bank fields of an approved vendor are locked: they can be set while the vendor is
    still pending, never changed through the API afterwards.
  * Third parties cannot create login accounts. Staff attach the vendor login when approving.
Each row is saved in its own transaction, so one bad row never blocks the good ones, and every push is
recorded as a batch staff can review.
"""
from collections import namedtuple
from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from Catalog.models import TestCategory, VendorService, VendorServicePriceHistory
from Console import common
from Console.services import vendors as console_vendors
from Core.models import PlatformSetting, ServiceCategory
from DataSync import schemas
from DataSync.api_auth import ApiError
from DataSync.models import APIAccessToken, DataSyncBatch, DataSyncItem
from utils.exceptions import ServiceError
from Vendor.models import Vendor, VendorBranch

Outcome = namedtuple('Outcome', 'action approval vendor service payload')

APPROVAL_LIVE = 'live'
APPROVAL_PENDING = 'pending_approval'
APPROVAL_CHANGES_PENDING = 'changes_pending_approval'
LOCKED_MESSAGE = ('This field cannot be changed through the API after the vendor is approved. '
                  'Contact E-Wellness support to change it.')
MASKED_FIELDS = ('bank_account_number', 'upi_id')


# ------------------------------------------------------------------ small helpers
def _iso(value):
    return common.iso(value)


def _money(value):
    return f"{Decimal(value or 0):.2f}"


def _same(current, new):
    if isinstance(new, Decimal):
        try:
            return Decimal(str(current)) == new
        except (InvalidOperation, TypeError):
            return False
    if isinstance(new, bool):
        return bool(current) == new
    if isinstance(new, list):
        return list(current or []) == new
    if isinstance(new, str):
        return (current or '') == new
    return current == new


def _audit_payload(data):
    """What staff see on a batch. Bank details are masked and decimals made JSON friendly."""
    out = {}
    for key, value in data.items():
        if key in MASKED_FIELDS and value:
            value = '****' + str(value)[-4:]
        out[key] = str(value) if isinstance(value, Decimal) else value
    return out


def _row_error(field, code, message):
    return schemas.RowErrors([{'field': field, 'code': code, 'message': message}])


def _auto_approve(token, platform_flag):
    return platform_flag if token.auto_approve_override is None else bool(token.auto_approve_override)


def _paginate(queryset, page, size, serialize):
    paginator = Paginator(queryset, size)
    page_obj = paginator.get_page(page)
    meta = {'page': page_obj.number, 'page_size': size, 'total': paginator.count, 'pages': paginator.num_pages}
    return [serialize(obj) for obj in page_obj.object_list], meta


# ------------------------------------------------------------------ serialisers
def vendor_json(vendor):
    return {
        'external_id': vendor.external_id, 'reference': vendor.vendor_code, 'name': vendor.name,
        'category': vendor.category, 'city': vendor.city, 'status': vendor.approval_status,
        'rejection_reason': vendor.rejection_reason or None, 'active': vendor.active,
        'service_categories': sorted(c.code for c in vendor.service_categories.all()),
        'created_at': _iso(vendor.created_at), 'updated_at': _iso(vendor.updated_at),
        'approved_at': _iso(vendor.approved_at),
    }


def service_json(service):
    pending = {k: v for k, v in (service.pending_changes or {}).items() if k != 'customer_price'}
    return {
        'external_id': service.external_id, 'name': service.name, 'service_type': service.service_type,
        'code': service.code, 'service_category': service.service_category.code,
        'test_category': service.category.slug if service.category else None,
        'mrp': _money(service.mrp), 'vendor_price': _money(service.vendor_price),
        'gst_percent': _money(service.gst_percent),
        'customer_total_incl_gst': _money(service.payable_amount),
        'vendor_payable_incl_gst': _money(service.vendor_payable_amount),
        'status': service.status, 'rejection_reason': service.rejection_reason or None,
        'live': bool(service.is_live and service.vendor.approval_status == Vendor.APPROVAL_APPROVED),
        'active': service.active, 'pending_changes': pending or None,
        'created_at': _iso(service.created_at), 'updated_at': _iso(service.updated_at),
    }


def batch_json(batch):
    return {
        'reference': batch.batch_ref, 'type': batch.data_type, 'status': batch.status,
        'review_required': batch.status in (DataSyncBatch.STATUS_PENDING, DataSyncBatch.STATUS_PARTIAL),
        'received': batch.total_records, 'created': batch.created_count, 'updated': batch.updated_count,
        'rejected': batch.failed_count, 'awaiting_approval': batch.pending_count,
        'vendor_external_id': batch.vendor.external_id if batch.vendor and batch.vendor.external_id else None,
        'created_at': _iso(batch.created_at), 'reviewed_at': _iso(batch.reviewed_at),
        'review_notes': batch.review_notes or None,
    }


# ------------------------------------------------------------------ row processing engine
def _external_label(row):
    value = row.get('external_id') if isinstance(row, dict) else None
    return str(value) if isinstance(value, (str, int)) and not isinstance(value, bool) else None


def _run_rows(token, rows, batch, handler):
    """Save each row in its own transaction and record the batch. Returns the response data."""
    results, counts, seen, problems = [], {'created': 0, 'updated': 0, 'unchanged': 0, 'rejected': 0, 'awaiting': 0}, set(), []
    for index, row in enumerate(rows):
        label = _external_label(row)
        entry = {'index': index, 'external_id': label}
        try:
            if label and label in seen:
                raise _row_error('external_id', 'duplicate_in_request', 'The same external_id appears twice in this request.')
            with transaction.atomic():
                outcome = handler(row)
                if outcome.action != 'unchanged':
                    DataSyncItem.objects.create(batch=batch, vendor=outcome.vendor, service=outcome.service,
                                                action=outcome.action, payload=outcome.payload)
            if label:
                seen.add(label)
            counts[outcome.action] += 1
            if outcome.action != 'unchanged' and outcome.approval != APPROVAL_LIVE:
                counts['awaiting'] += 1
            entry.update(status=outcome.action, approval=outcome.approval)
        except schemas.RowErrors as ex:
            errors = ex.errors
        except ServiceError as ex:
            errors = [{'field': None, 'code': 'validation_error', 'message': ex.message}]
        except IntegrityError:
            errors = [{'field': 'external_id', 'code': 'conflict', 'message': 'This record was changed by another request. Send it again.'}]
        else:
            errors = None
        if errors:
            counts['rejected'] += 1
            entry.update(status='rejected', approval=None, errors=errors)
            first = errors[0]
            problems.append(f"Row {index + 1}{' (' + label + ')' if label else ''}: "
                            f"{(first['field'] + ': ') if first.get('field') else ''}{first['message']}")
        results.append(entry)

    accepted = counts['created'] + counts['updated'] + counts['unchanged']
    summary = {'received': len(rows), 'created': counts['created'], 'updated': counts['updated'],
               'unchanged': counts['unchanged'], 'rejected': counts['rejected'], 'awaiting_approval': counts['awaiting']}
    if counts['created'] + counts['updated'] + counts['rejected'] == 0:
        batch.delete()
        return {'batch': {'reference': None, 'status': 'no_changes', 'review_required': False},
                'summary': summary, 'results': results}
    batch.total_records, batch.created_count, batch.updated_count = len(rows), counts['created'], counts['updated']
    batch.failed_count, batch.pending_count = counts['rejected'], counts['awaiting']
    batch.errors = problems[:50]
    if accepted == 0:
        batch.status = DataSyncBatch.STATUS_FAILED
    elif counts['awaiting'] == 0:
        batch.status, batch.auto_approved = DataSyncBatch.STATUS_AUTO, True
    else:
        batch.status = DataSyncBatch.STATUS_PENDING
    batch.save()
    common.log(None, f'api.push.{batch.data_type}', 'DataSyncBatch', batch.batch_ref,
               f"{token.name}: {counts['created']} new, {counts['updated']} updated, {counts['rejected']} rejected")
    return {
        'batch': {'reference': batch.batch_ref, 'status': batch.status,
                  'review_required': batch.status == DataSyncBatch.STATUS_PENDING},
        'summary': summary,
        'results': results,
    }


def _new_batch(token, data_type, vendor=None):
    channel = DataSyncBatch.CHANNEL_PARTNER_API if token.kind == APIAccessToken.KIND_PARTNER else DataSyncBatch.CHANNEL_VENDOR_API
    return DataSyncBatch.objects.create(channel=channel, data_type=data_type, token=token, vendor=vendor)


# ------------------------------------------------------------------ push vendors (third party keys)
def _resolve_service_categories(codes):
    found = {c.code: c for c in ServiceCategory.objects.catalog().filter(code__in=codes, active=True)}
    missing = [c for c in codes if c not in found]
    if missing:
        raise _row_error('service_categories', 'unknown_service_category',
                         'Unknown service type code(s): ' + ', '.join(missing) + '. See GET /api/v1/reference/.')
    return [found[c] for c in codes]


def push_vendors(token, rows):
    if not isinstance(rows, list) or not rows:
        raise ApiError(400, 'invalid_body', "Send a non-empty 'vendors' array.")
    if len(rows) > schemas.MAX_VENDORS_PER_REQUEST:
        raise ApiError(400, 'too_many_items', f'Send at most {schemas.MAX_VENDORS_PER_REQUEST} vendors per request.')
    auto = _auto_approve(token, PlatformSetting.get_solo().auto_approve_partner_vendors)
    batch = _new_batch(token, DataSyncBatch.TYPE_VENDORS)

    def handle(row):
        data = schemas.validate_vendor(row)
        categories = _resolve_service_categories(data.pop('service_categories'))
        vendor = (Vendor.objects.select_for_update()
                  .filter(partner_name=token.partner_name, external_id=data['external_id']).first())
        return _update_vendor(vendor, data, categories, auto) if vendor else _create_vendor(token, data, categories, auto)

    return _run_rows(token, rows, batch, handle)


def _create_vendor(token, data, categories, auto):
    vendor = Vendor(approval_status=Vendor.APPROVAL_APPROVED if auto else Vendor.APPROVAL_PENDING,
                    source=Vendor.SOURCE_PARTNER_API, partner_name=token.partner_name,
                    approved_at=timezone.now() if auto else None)
    console_vendors._apply_vendor(vendor, data)
    common.save_clean(vendor, exclude=['user', 'vendor_code'])
    vendor.service_categories.set(categories)
    VendorBranch.objects.create(vendor=vendor, name='Main branch', is_main=True, city=vendor.city, state=vendor.state,
                                pincode=vendor.pincode, address_line1=vendor.address_line1,
                                contact_number=vendor.contact_number, email=vendor.email)
    common.log(None, 'api.vendor.create', 'Vendor', vendor.vendor_code, f"{vendor.name} via {token.partner_name}")
    approval = APPROVAL_LIVE if auto else APPROVAL_PENDING
    return Outcome('created', approval, vendor, None, _audit_payload(data))


def _update_vendor(vendor, data, categories, auto):
    if not vendor.active:
        raise _row_error(None, 'vendor_inactive', 'This vendor was deactivated by E-Wellness. Contact support.')
    approved = vendor.approval_status == Vendor.APPROVAL_APPROVED
    if approved:
        locked = [name for name in schemas.LOCKED_VENDOR_FIELDS if name in data and not _same(getattr(vendor, name), data[name])]
        if locked:
            raise schemas.RowErrors([{'field': name, 'code': 'locked_field', 'message': LOCKED_MESSAGE} for name in locked])
    changed = {k: v for k, v in data.items() if k != 'external_id' and not _same(getattr(vendor, k), v)}
    categories_changed = {c.pk for c in categories} != {c.pk for c in vendor.service_categories.all()}
    if not changed and not categories_changed:
        return Outcome('unchanged', _vendor_approval(vendor), vendor, None, {})
    console_vendors._apply_vendor(vendor, {k: v for k, v in data.items() if k in changed or k == 'external_id'})
    if not approved:
        vendor.approval_status = Vendor.APPROVAL_APPROVED if auto else Vendor.APPROVAL_PENDING
        vendor.rejection_reason = ''
        vendor.approved_at = timezone.now() if auto else None
    common.save_clean(vendor, exclude=['user', 'vendor_code'])
    if categories_changed:
        vendor.service_categories.set(categories)
    common.log(None, 'api.vendor.update', 'Vendor', vendor.vendor_code, f"{vendor.name} via {vendor.partner_name}")
    return Outcome('updated', _vendor_approval(vendor), vendor, None, _audit_payload(changed))


def _vendor_approval(vendor):
    return APPROVAL_LIVE if vendor.approval_status == Vendor.APPROVAL_APPROVED else APPROVAL_PENDING


# ------------------------------------------------------------------ push tests (vendor and third party keys)
def _vendor_for_services(token, vendor_external_id):
    if token.kind == APIAccessToken.KIND_VENDOR:
        if vendor_external_id:
            raise ApiError(400, 'unexpected_field', "'vendor_external_id' is only for third party keys. A vendor key is tied to one vendor.")
        return token.vendor
    if not vendor_external_id or not isinstance(vendor_external_id, str):
        raise ApiError(400, 'missing_vendor', "Send 'vendor_external_id' with the id you gave the vendor.")
    vendor = Vendor.objects.filter(partner_name=token.partner_name, external_id=vendor_external_id).first()
    if not vendor:
        raise ApiError(404, 'vendor_not_found', 'No vendor with this external id was found for your account.')
    return vendor


def push_services(token, rows, vendor_external_id=None):
    if not isinstance(rows, list) or not rows:
        raise ApiError(400, 'invalid_body', "Send a non-empty 'services' array.")
    if len(rows) > schemas.MAX_SERVICES_PER_REQUEST:
        raise ApiError(400, 'too_many_items', f'Send at most {schemas.MAX_SERVICES_PER_REQUEST} tests per request.')
    vendor = _vendor_for_services(token, vendor_external_id)
    if not vendor.active:
        raise ApiError(409, 'vendor_inactive', 'This vendor was deactivated by E-Wellness. Contact support.')
    if vendor.approval_status == Vendor.APPROVAL_REJECTED:
        raise ApiError(409, 'vendor_rejected', 'This vendor was rejected. Update the vendor first.')
    config = PlatformSetting.get_solo()
    auto = _auto_approve(token, config.auto_approve_vendor_data)
    live_allowed = auto and vendor.approval_status == Vendor.APPROVAL_APPROVED
    source = VendorService.SOURCE_PARTNER_API if token.kind == APIAccessToken.KIND_PARTNER else VendorService.SOURCE_VENDOR_API
    offered = {c.code: c for c in vendor.service_categories.filter(active=True)}
    test_cache = {}
    batch = _new_batch(token, DataSyncBatch.TYPE_SERVICES, vendor)

    def test_category(value):
        key = value.lower()
        if key not in test_cache:
            test_cache[key] = TestCategory.objects.filter(active=True).filter(Q(slug__iexact=value) | Q(name__iexact=value)).first()
        if not test_cache[key]:
            raise _row_error('test_category', 'unknown_test_category', f"Unknown test group '{value}'. See GET /api/v1/reference/.")
        return test_cache[key]

    def handle(row):
        data = schemas.validate_service(row)
        service = (VendorService.objects.select_for_update(of=('self',)).select_related('service_category', 'category')
                   .filter(vendor=vendor, external_id=data['external_id']).first())
        code = data.pop('service_category', None)
        group_value = data.pop('test_category', None)
        category = None
        if code:
            category = offered.get(code)
            if not category:
                raise _row_error('service_category', 'not_offered_by_vendor',
                                 f"This vendor does not offer service type '{code}'. Allowed: {', '.join(sorted(offered)) or 'none'}.")
        elif not service:
            if len(offered) == 1:
                category = next(iter(offered.values()))
            else:
                raise _row_error('service_category', 'required', 'Required because this vendor offers more than one service type.')
        group = test_category(group_value) if group_value else None
        return (_update_service(service, data, category, group, live_allowed, config) if service
                else _create_service(vendor, data, category, group, live_allowed, source, config))

    return _run_rows(token, rows, batch, handle)


SERVICE_COPY_FIELDS = ('external_id', 'name', 'service_type', 'code', 'description', 'includes', 'preparation_instructions',
                       'sample_type', 'fasting_required', 'report_tat_hours', 'home_collection_available',
                       'duration_minutes', 'mrp', 'vendor_price', 'gst_percent')
PRICE_GATED_FIELDS = ('name', 'mrp', 'vendor_price', 'gst_percent')


def _create_service(vendor, data, category, group, live, source, config):
    service = VendorService(vendor=vendor, service_category=category, category=group, submitted_via=source,
                            status=VendorService.STATUS_APPROVED if live else VendorService.STATUS_PENDING,
                            reviewed_at=timezone.now() if live else None)
    for name in SERVICE_COPY_FIELDS:
        if name in data:
            setattr(service, name, data[name])
    if 'gst_percent' not in data:
        service.gst_percent = config.default_gst_rate
    if 'active' in data:
        service.active = data['active']
    common.save_clean(service, exclude=['customer_price', 'branch', 'master_test'])
    VendorServicePriceHistory.objects.create(
        service=service, new_vendor_price=service.vendor_price, new_customer_price=service.customer_price,
        reason='Created through the API')
    common.log(None, 'api.service.create', 'VendorService', service.id, f"{service.name} for {vendor.name}")
    return Outcome('created', APPROVAL_LIVE if live else APPROVAL_PENDING, None, service, _audit_payload(data))


def _update_service(service, data, category, group, live, config):
    price_changes = {k: data[k] for k in PRICE_GATED_FIELDS if k in data and not _same(getattr(service, k), data[k])}
    direct = {k: data[k] for k in SERVICE_COPY_FIELDS
              if k in data and k not in PRICE_GATED_FIELDS and k != 'external_id' and not _same(getattr(service, k), data[k])}
    category_changed = category is not None and category.pk != service.service_category_id
    group_changed = group is not None and (not service.category_id or group.pk != service.category_id)
    active_changed = 'active' in data and data['active'] != service.active
    resubmit = service.status == VendorService.STATUS_REJECTED and bool(price_changes or direct or category_changed or group_changed)
    if not (price_changes or direct or category_changed or group_changed or active_changed):
        return Outcome('unchanged', _service_approval(service), None, service, {})

    old_vendor, old_customer = service.vendor_price, service.customer_price
    hold = bool(price_changes) and service.status == VendorService.STATUS_APPROVED and not live
    for name, value in direct.items():
        setattr(service, name, value)
    if category_changed:
        service.service_category = category
    if group_changed:
        service.category = group
    if active_changed:
        service.active = data['active']
    if hold:
        pending = {k: str(v) if isinstance(v, Decimal) else v for k, v in price_changes.items()}
        if 'mrp' in price_changes:
            pending['customer_price'] = str(price_changes['mrp'])
        service.pending_changes, service.pending_changes_at = pending, timezone.now()
    else:
        for name, value in price_changes.items():
            setattr(service, name, value)
        if service.status != VendorService.STATUS_APPROVED and (price_changes or resubmit or direct):
            service.status = VendorService.STATUS_APPROVED if live else VendorService.STATUS_PENDING
            service.rejection_reason = ''
    common.save_clean(service, exclude=['customer_price', 'branch', 'master_test'])
    if not hold and (old_vendor, old_customer) != (service.vendor_price, service.customer_price):
        VendorServicePriceHistory.objects.create(
            service=service, old_vendor_price=old_vendor, new_vendor_price=service.vendor_price,
            old_customer_price=old_customer, new_customer_price=service.customer_price, reason='Updated through the API')
    common.log(None, 'api.service.update', 'VendorService', service.id, service.name)
    changed = {**price_changes, **direct}
    return Outcome('updated', APPROVAL_CHANGES_PENDING if hold else _service_approval(service), None, service,
                   _audit_payload(changed))


def _service_approval(service):
    if service.pending_changes:
        return APPROVAL_CHANGES_PENDING
    return APPROVAL_LIVE if service.status == VendorService.STATUS_APPROVED else APPROVAL_PENDING


# ------------------------------------------------------------------ read endpoints
def _owned_vendors(token):
    if token.kind != APIAccessToken.KIND_PARTNER:
        raise ApiError(403, 'wrong_key_type', 'This endpoint is only available to third party keys.')
    return Vendor.objects.filter(partner_name=token.partner_name).exclude(external_id='')


def list_vendors(token, status, page, size):
    queryset = _owned_vendors(token).prefetch_related('service_categories').order_by('external_id')
    if status:
        if status not in dict(Vendor.APPROVAL_CHOICES):
            raise ApiError(400, 'invalid_parameter', 'status must be pending, approved or rejected.')
        queryset = queryset.filter(approval_status=status)
    return _paginate(queryset, page, size, vendor_json)


def get_vendor(token, external_id):
    vendor = _owned_vendors(token).prefetch_related('service_categories').filter(external_id=external_id).first()
    if not vendor:
        raise ApiError(404, 'vendor_not_found', 'No vendor with this external id was found for your account.')
    data = vendor_json(vendor)
    counts = vendor.services.aggregate(
        live=Count('id', filter=Q(status=VendorService.STATUS_APPROVED, active=True)),
        pending=Count('id', filter=Q(status=VendorService.STATUS_PENDING) | ~Q(pending_changes={})))
    data['tests'] = {'live': counts['live'], 'awaiting_approval': counts['pending']}
    return data


def list_services(token, vendor_external_id, status, page, size):
    vendor = _vendor_for_services(token, vendor_external_id)
    queryset = (VendorService.objects.filter(vendor=vendor).exclude(external_id='')
                .select_related('service_category', 'category', 'vendor').order_by('external_id'))
    if status:
        if status not in dict(VendorService.STATUS_CHOICES):
            raise ApiError(400, 'invalid_parameter', 'status must be pending, approved or rejected.')
        queryset = queryset.filter(status=status)
    return _paginate(queryset, page, size, service_json)


def _owned_batches(token):
    if token.kind == APIAccessToken.KIND_PARTNER:
        return DataSyncBatch.objects.filter(channel=DataSyncBatch.CHANNEL_PARTNER_API, token__partner_name=token.partner_name)
    return DataSyncBatch.objects.filter(channel=DataSyncBatch.CHANNEL_VENDOR_API, vendor=token.vendor)


def list_batches(token, page, size):
    return _paginate(_owned_batches(token).select_related('vendor').order_by('-created_at'), page, size, batch_json)


def get_batch(token, reference):
    batch = _owned_batches(token).select_related('vendor').filter(batch_ref=reference).first()
    if not batch:
        raise ApiError(404, 'batch_not_found', 'No upload with this reference was found for your account.')
    data = batch_json(batch)
    data['errors'] = batch.errors if isinstance(batch.errors, list) else []
    items = []
    for item in batch.items.select_related('vendor', 'service')[:1000]:
        if item.vendor:
            items.append({'type': 'vendor', 'external_id': item.vendor.external_id, 'action': item.action,
                          'status': item.vendor.approval_status})
        elif item.service:
            items.append({'type': 'test', 'external_id': item.service.external_id, 'action': item.action,
                          'status': item.service.status, 'has_pending_changes': bool(item.service.pending_changes)})
    data['items'] = items
    return data


def reference():
    return {
        'vendor_categories': common.choices(Vendor.CATEGORY_CHOICES),
        'service_categories': [{'code': c.code, 'name': c.name} for c in ServiceCategory.objects.catalog().filter(active=True).order_by('display_order', 'name')],
        'test_categories': [{'slug': c.slug, 'name': c.name} for c in TestCategory.objects.filter(active=True).order_by('display_order', 'name')],
        'service_types': common.choices(VendorService.TYPE_CHOICES),
        'limits': {'max_vendors_per_request': schemas.MAX_VENDORS_PER_REQUEST,
                   'max_tests_per_request': schemas.MAX_SERVICES_PER_REQUEST,
                   'max_body_megabytes': schemas.MAX_BODY_BYTES // (1024 * 1024),
                   'max_price': str(schemas.MAX_PRICE)},
        'default_gst_percent': _money(PlatformSetting.get_solo().default_gst_rate),
    }


def ping(token):
    config = PlatformSetting.get_solo()
    data = {
        'key': {'name': token.name, 'type': token.kind, 'prefix': token.token_prefix, 'scopes': token.scopes,
                'expires_at': _iso(token.expires_at), 'rate_limit_per_minute': token.rate_limit_per_minute,
                'ip_restricted': bool(token.allowed_ips)},
        'approval': {'tests': 'automatic' if _auto_approve(token, config.auto_approve_vendor_data) else 'manual'},
        'server_time': _iso(timezone.now()),
    }
    if token.kind == APIAccessToken.KIND_PARTNER:
        data['partner_name'] = token.partner_name
        data['approval']['vendors'] = 'automatic' if _auto_approve(token, config.auto_approve_partner_vendors) else 'manual'
    else:
        vendor = token.vendor
        data['vendor'] = {'reference': vendor.vendor_code, 'name': vendor.name, 'status': vendor.approval_status,
                          'service_categories': sorted(c.code for c in vendor.service_categories.filter(active=True))}
    return data
