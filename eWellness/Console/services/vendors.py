"""Vendors, their tests and prices, and their API access."""
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from Catalog.models import TestCategory, VendorService, VendorServicePriceHistory
from Console import common
import json
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

from django.conf import settings

from Console.common import num
from Core.models import PlatformSetting, ServiceCategory
from DataSync.models import APIAccessToken
from UserDetail.models import User
from Vendor.models import Vendor, VendorBranch

VENDOR_FIELDS = [
    'name', 'legal_name', 'category', 'description', 'website', 'gst_registered', 'gst_number', 'pan_number',
    'registration_number', 'email', 'contact_number', 'alternate_contact_number', 'contact_person_name',
    'contact_person_designation', 'contact_person_phone', 'contact_person_email', 'address_line1', 'address_line2',
    'landmark', 'city', 'state', 'pincode', 'latitude', 'longitude', 'is_ipd_hospital', 'accreditations', 'bank_account_name', 'bank_name',
    'bank_account_number', 'bank_ifsc', 'upi_id', 'tds_percent', 'internal_notes', 'partner_name', 'external_id',
]
SERVICE_FIELDS = [
    'name', 'code', 'description', 'preparation_instructions', 'sample_type', 'fasting_required', 'report_tat_hours',
    'home_collection_available', 'duration_minutes', 'mrp', 'vendor_price', 'markup_type', 'markup_value',
    'customer_price', 'gst_percent', 'price_includes_gst', 'service_type', 'is_featured',
]
PRICE_FIELDS = ['mrp', 'vendor_price', 'markup_type', 'markup_value', 'customer_price', 'gst_percent', 'price_includes_gst']
SCOPES = [
    (APIAccessToken.SCOPE_PUSH_SERVICES, 'Push tests and prices'),
    (APIAccessToken.SCOPE_PUSH_VENDORS, 'Push vendors'),
    (APIAccessToken.SCOPE_READ_APPOINTMENTS, 'Read appointments'),
]


# ------------------------------------------------------------------ vendors
def _vendor_row(v):
    return {
        'id': v.id, 'code': v.vendor_code, 'name': v.name, 'category': v.category,
        'category_label': v.get_category_display(), 'city': v.city, 'contact': v.contact_number or v.email,
        'approval': v.approval_status, 'approval_label': v.get_approval_status_display(), 'source': v.source,
        'source_label': v.get_source_display(), 'partner_name': v.partner_name, 'active': v.active,
        'tests_live': getattr(v, 'live_tests', 0), 'tests_pending': getattr(v, 'pending_tests', 0),
        'bookings': getattr(v, 'bookings', 0), 'created_at': common.iso(v.created_at),
    }


def listing(params):
    qs = Vendor.objects.annotate(
        live_tests=Count('services', filter=Q(services__status=VendorService.STATUS_APPROVED, services__active=True,
                                              services__is_group=False), distinct=True),
        pending_tests=Count('services', filter=Q(services__status=VendorService.STATUS_PENDING), distinct=True),
        bookings=Count('appointments', distinct=True))
    for field, key in (('approval_status', 'approval'), ('category', 'category'), ('source', 'source'),
                       ('partner_name', 'partner')):
        if params.get(key):
            qs = qs.filter(**{field: params[key]})
    active = common.flag(params, 'active')
    if active is not None:
        qs = qs.filter(active=active)
    if params.get('service_category'):
        qs = qs.filter(service_categories__code=params['service_category'])
    if params.get('city'):
        qs = qs.filter(city__icontains=params['city'])
    if params.get('q'):
        q = params['q'].strip()
        qs = qs.filter(Q(name__icontains=q) | Q(vendor_code__icontains=q) | Q(contact_number__icontains=q)
                       | Q(email__icontains=q) | Q(gst_number__icontains=q))
    data = common.paginate(qs.order_by('-created_at', 'id'), params, _vendor_row)
    data['counts'] = {r['approval_status']: r['n'] for r in Vendor.objects.values('approval_status').annotate(n=Count('id'))}
    return data


def _get(vendor_id):
    try:
        return Vendor.objects.select_related('user').get(pk=vendor_id)
    except Vendor.DoesNotExist:
        raise common.ServiceError("Vendor not found.", 404)


def detail(vendor_id):
    v = _get(vendor_id)
    data = _vendor_row(v)
    data.update({f: (str(getattr(v, f)) if f == 'tds_percent' else getattr(v, f)) for f in VENDOR_FIELDS})
    data['latitude'] = float(v.latitude) if v.latitude is not None else ''
    data['longitude'] = float(v.longitude) if v.longitude is not None else ''
    data.update({
        'service_category_ids': list(v.service_categories.values_list('id', flat=True)),
        'login_mobile': v.user.contact_number if v.user else '',
        'rejection_reason': v.rejection_reason,
        'branches': [{'id': b.id, 'name': b.name, 'city': b.city, 'is_main': b.is_main} for b in v.branches.all()],
        'tokens': [_token_json(t) for t in APIAccessToken.objects.filter(vendor=v).order_by('-created_at')],
    })
    return data


def geocode(address):
    """Look an address up with Google so staff do not have to type coordinates by hand."""
    address = (address or '').strip()
    if len(address) < 5:
        raise common.ServiceError("Enter the address, city and pincode first.")
    if not settings.GOOGLE_MAPS_API_KEY:
        raise common.ServiceError("GOOGLE_MAPS_API_KEY is not set in settings.py. Type the coordinates manually.")
    url = 'https://maps.googleapis.com/maps/api/geocode/json?' + urllib.parse.urlencode(
        {'address': address, 'region': 'in', 'key': settings.GOOGLE_MAPS_API_KEY})
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            result = json.loads(response.read().decode())
    except Exception:
        raise common.ServiceError("Could not reach the geocoding service. Try again.", 502)
    if result.get('status') != 'OK' or not result.get('results'):
        raise common.ServiceError("No location found for this address. Add more detail or type the coordinates.")
    top = result['results'][0]
    point = top['geometry']['location']
    return {'latitude': round(point['lat'], 6), 'longitude': round(point['lng'], 6),
            'formatted_address': top.get('formatted_address', '')}


@transaction.atomic
def create(actor, data, source=None):
    if not (data.get('name') or '').strip():
        raise common.ServiceError("Vendor name is required.")
    vendor = Vendor(approval_status=Vendor.APPROVAL_APPROVED, source=source or Vendor.SOURCE_STAFF,
                    approved_by=actor, approved_at=timezone.now())
    _apply_vendor(vendor, data)
    owner_mobile = data.get('login_mobile')
    if owner_mobile:
        mobile = common.clean_mobile(owner_mobile)
        if User.objects.filter(contact_number=mobile).exists():
            raise common.ServiceError("A user with the login mobile number already exists.")
        owner = User(contact_number=mobile, role=User.ROLE_VENDOR, first_name=vendor.name[:150],
                     email=vendor.email)
        owner.set_unusable_password()
        common.save_clean(owner, exclude=['password'])
        vendor.user = owner
    common.save_clean(vendor, exclude=['user', 'vendor_code'])
    _set_categories(vendor, data.get('service_category_ids'))
    VendorBranch.objects.create(vendor=vendor, name='Main branch', is_main=True, city=vendor.city, state=vendor.state,
                                pincode=vendor.pincode, address_line1=vendor.address_line1,
                                contact_number=vendor.contact_number, email=vendor.email)
    common.log(actor, 'vendor.create', 'Vendor', vendor.vendor_code, vendor.name)
    return detail(vendor.id)


def _apply_vendor(vendor, data):
    payload = dict(data)
    if 'tds_percent' in payload:
        payload['tds_percent'] = common.dec(payload['tds_percent'])
    if 'gst_registered' in payload:
        payload['gst_registered'] = bool(payload['gst_registered'])
    for key, low, high in (('latitude', -90, 90), ('longitude', -180, 180)):
        if key in payload:
            raw = str(payload[key] if payload[key] is not None else '').strip()
            if not raw:
                payload[key] = None
                continue
            try:
                value = Decimal(raw).quantize(Decimal('0.000001'))
            except (InvalidOperation, ValueError):
                raise common.ServiceError(f"Enter a valid {key}.")
            if not (low <= value <= high):
                raise common.ServiceError(f"The {key} must be between {low} and {high}.")
            payload[key] = value
    for key in ('gst_number', 'pan_number', 'bank_ifsc'):
        if key in payload:
            payload[key] = (payload[key] or '').upper()
    common.apply_fields(vendor, payload, VENDOR_FIELDS)


def _set_categories(vendor, ids):
    if ids is not None:
        vendor.service_categories.set(ServiceCategory.objects.catalog().filter(pk__in=ids))


@transaction.atomic
def update(actor, vendor_id, data):
    vendor = _get(vendor_id)
    _apply_vendor(vendor, data)
    if 'active' in data:
        vendor.active = bool(data['active'])
    common.save_clean(vendor, exclude=['user', 'vendor_code'])
    _set_categories(vendor, data.get('service_category_ids'))
    common.log(actor, 'vendor.update', 'Vendor', vendor.vendor_code, vendor.name)
    return detail(vendor.id)


@transaction.atomic
def review(actor, vendor_id, approve, reason=''):
    vendor = _get(vendor_id)
    if approve:
        vendor.approval_status, vendor.rejection_reason = Vendor.APPROVAL_APPROVED, ''
        vendor.approved_by, vendor.approved_at = actor, timezone.now()
    else:
        if not reason.strip():
            raise common.ServiceError("Please give a reason for rejecting this vendor.")
        vendor.approval_status, vendor.rejection_reason = Vendor.APPROVAL_REJECTED, reason.strip()[:255]
    vendor.save()
    common.log(actor, 'vendor.approve' if approve else 'vendor.reject', 'Vendor', vendor.vendor_code, vendor.name)
    return _vendor_row(vendor)


# ------------------------------------------------------------------ tests / services
def _service_row(s):
    return {
        'id': s.id, 'name': s.display_name, 'code': s.code, 'vendor_id': s.vendor_id, 'vendor': s.vendor.name,
        'is_group': s.is_group, 'parent_id': s.parent_id,
        'doctor': ({
            'name': s.doctor_name or s.name, 'qualification': s.doctor_qualification,
            'experience_years': s.doctor_experience_years, 'registration_no': s.doctor_registration_no,
            'languages': s.doctor_languages,
        } if s.parent_id else None),
        'type': s.service_type, 'type_label': s.get_service_type_display(),
        'category': s.service_category.name if s.service_category else '',
        'test_category': s.category.name if s.category else '',
        'mrp': num(s.mrp), 'vendor_price': num(s.vendor_price), 'customer_price': num(s.customer_price),
        'gst_percent': float(s.gst_percent), 'status': s.status, 'status_label': s.get_status_display(),
        'active': s.active, 'has_pending': bool(s.pending_changes), 'source': s.submitted_via,
        'source_label': s.get_submitted_via_display(), 'updated_at': common.iso(s.updated_at),
    }


def service_listing(params):
    qs = VendorService.objects.select_related('vendor', 'service_category', 'category', 'parent')
    vendor_ids = common.csv_ints(params.get('vendor'))
    if vendor_ids:
        qs = qs.filter(vendor_id__in=vendor_ids)
    for field, key in (('status', 'status'), ('service_type', 'type'), ('service_category__code', 'category'),
                       ('submitted_via', 'source')):
        if params.get(key):
            qs = qs.filter(**{field: params[key]})
    if common.flag(params, 'needs_review'):
        qs = qs.filter(Q(status=VendorService.STATUS_PENDING) | ~Q(pending_changes={}))
    pending = common.flag(params, 'has_pending')
    if pending is True:
        qs = qs.exclude(pending_changes={})
    elif pending is False:
        qs = qs.filter(pending_changes={})
    active = common.flag(params, 'active')
    if active is not None:
        qs = qs.filter(active=active)
    if params.get('q'):
        q = params['q'].strip()
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q) | Q(vendor__name__icontains=q))
    return common.paginate(qs.order_by('vendor__name', 'name'), params, _service_row)


def _get_service(service_id):
    try:
        return VendorService.objects.select_related('vendor', 'service_category', 'category', 'parent').get(pk=service_id)
    except VendorService.DoesNotExist:
        raise common.ServiceError("Test not found.", 404)


def service_detail(service_id):
    s = _get_service(service_id)
    data = _service_row(s)
    for field in SERVICE_FIELDS:
        value = getattr(s, field)
        data[field] = str(value) if isinstance(value, Decimal) else value
    data.update({
        'service_category_id': s.service_category_id, 'test_category_id': s.category_id,
        'pending_changes': s.pending_changes, 'rejection_reason': s.rejection_reason,
        'pricing': {
            'customer_base': num(s.base_amount), 'customer_gst': num(s.gst_amount), 'customer_total': num(s.payable_amount),
            'vendor_rate': num(s.vendor_price), 'vendor_gst': num(s.vendor_gst_amount), 'vendor_payable': num(s.vendor_payable_amount),
            'platform_share': num(s.base_amount - Decimal(s.vendor_price)),
            'net_gst': num(s.gst_amount - s.vendor_gst_amount),
            'vendor_gst_registered': s.vendor.gst_registered,
        },
        'history': [{
            'old_vendor_price': num(h.old_vendor_price) if h.old_vendor_price is not None else None,
            'new_vendor_price': num(h.new_vendor_price), 'new_customer_price': num(h.new_customer_price),
            'reason': h.reason, 'at': common.iso(h.created_at), 'by': common.person_name(h.changed_by),
        } for h in s.price_history.select_related('changed_by').order_by('-created_at')[:10]],
    })
    return data


def _normalise(data):
    out = dict(data)
    for key in ('mrp', 'vendor_price', 'markup_value', 'customer_price', 'gst_percent'):
        if key in out:
            out[key] = common.dec(out[key])
    for key in ('fasting_required', 'home_collection_available', 'price_includes_gst', 'is_featured'):
        if key in out:
            out[key] = bool(out[key])
    for key in ('report_tat_hours', 'duration_minutes'):
        if key in out:
            out[key] = int(out[key]) if out[key] not in (None, '') else (None if key == 'report_tat_hours' else 30)
    return out


def _require_pricing(service):
    """MRP is the price the customer pays before GST, so it must exist and cover what we pay the vendor."""
    if not service.mrp or service.mrp <= 0:
        raise common.ServiceError("MRP is required. It is the price the customer pays before GST.")
    if Decimal(service.vendor_price or 0) > service.mrp:
        raise common.ServiceError("The vendor price cannot be higher than the MRP.")


def _record_price(service, actor, old_vendor, old_customer, reason):
    VendorServicePriceHistory.objects.create(
        service=service, old_vendor_price=old_vendor, new_vendor_price=service.vendor_price,
        old_customer_price=old_customer, new_customer_price=service.customer_price, changed_by=actor, reason=reason)


@transaction.atomic
def create_service(actor, data):
    vendor = _get(data.get('vendor_id'))
    if not (data.get('name') or '').strip():
        raise common.ServiceError("Test name is required.")
    data = _normalise(data)
    service = VendorService(vendor=vendor, status=VendorService.STATUS_APPROVED, submitted_via=VendorService.SOURCE_STAFF,
                            reviewed_by=actor, reviewed_at=timezone.now())
    common.apply_fields(service, data, SERVICE_FIELDS)
    _require_pricing(service)
    if not service.gst_percent and 'gst_percent' not in data:
        service.gst_percent = PlatformSetting.get_solo().default_gst_rate
    if data.get('service_category_id'):
        service.service_category = ServiceCategory.objects.filter(pk=data['service_category_id']).first()
    elif vendor.service_categories.exists():
        service.service_category = vendor.service_categories.first()
    if data.get('test_category_id'):
        service.category = TestCategory.objects.filter(pk=data['test_category_id']).first()
    common.save_clean(service, exclude=['customer_price', 'branch', 'master_test'])
    _record_price(service, actor, None, None, 'Added by staff')
    common.log(actor, 'service.create', 'VendorService', service.id, f"{service.name} for {vendor.name}")
    return service_detail(service.id)


@transaction.atomic
def update_service(actor, service_id, data):
    service = _get_service(service_id)
    old_vendor, old_customer = service.vendor_price, service.customer_price
    data = _normalise(data)
    common.apply_fields(service, data, SERVICE_FIELDS)
    _require_pricing(service)
    if 'service_category_id' in data:
        service.service_category = ServiceCategory.objects.filter(pk=data['service_category_id']).first()
    if 'test_category_id' in data:
        service.category = TestCategory.objects.filter(pk=data['test_category_id']).first()
    if 'active' in data:
        service.active = bool(data['active'])
    common.save_clean(service, exclude=['customer_price', 'branch', 'master_test'])
    if (old_vendor, old_customer) != (service.vendor_price, service.customer_price):
        _record_price(service, actor, old_vendor, old_customer, data.get('reason') or 'Edited by staff')
    common.log(actor, 'service.update', 'VendorService', service.id, service.name)
    return service_detail(service.id)


@transaction.atomic
def review_service(actor, service_id, approve, reason=''):
    service = _get_service(service_id)
    if approve:
        old_vendor, old_customer = service.vendor_price, service.customer_price
        if service.pending_changes:
            service.apply_pending_changes(actor)
        else:
            service.status, service.rejection_reason = VendorService.STATUS_APPROVED, ''
            service.reviewed_by, service.reviewed_at = actor, timezone.now()
            service.save()
        if (old_vendor, old_customer) != (service.vendor_price, service.customer_price):
            _record_price(service, actor, old_vendor, old_customer, 'Approved vendor update')
    else:
        if not reason.strip():
            raise common.ServiceError("Please give a reason for rejecting.")
        if service.pending_changes:
            service.pending_changes, service.pending_changes_at = {}, None
        else:
            service.status = VendorService.STATUS_REJECTED
        service.rejection_reason = reason.strip()[:255]
        service.reviewed_by, service.reviewed_at = actor, timezone.now()
        service.save()
    common.log(actor, 'service.approve' if approve else 'service.reject', 'VendorService', service.id, service.name)
    return _service_row(service)


# ------------------------------------------------------------------ API access
def _token_json(t):
    return {
        'id': t.id, 'name': t.name, 'kind': t.kind, 'prefix': t.token_prefix, 'vendor_id': t.vendor_id,
        'vendor': t.vendor.name if t.vendor else '', 'partner_name': t.partner_name, 'scopes': t.scopes,
        'rate_limit': t.rate_limit_per_minute, 'allowed_ips': t.allowed_ips, 'expires_at': common.iso(t.expires_at),
        'auto_approve_override': t.auto_approve_override, 'last_used_at': common.iso(t.last_used_at),
        'last_used_ip': t.last_used_ip, 'total_requests': t.total_requests, 'revoked': bool(t.revoked_at),
        'valid': t.is_valid, 'created_at': common.iso(t.created_at),
    }


def token_listing(params):
    qs = APIAccessToken.objects.select_related('vendor')
    if params.get('kind'):
        qs = qs.filter(kind=params['kind'])
    if params.get('vendor'):
        qs = qs.filter(vendor_id=params['vendor'])
    return common.paginate(qs.order_by('-created_at'), params, _token_json)


def issue_token(actor, data):
    kind = data.get('kind')
    name = (data.get('name') or '').strip()
    if kind not in (APIAccessToken.KIND_VENDOR, APIAccessToken.KIND_PARTNER) or not name:
        raise common.ServiceError("Give the key a name.")
    scopes = [s for s in data.get('scopes', []) if s in dict(SCOPES)]
    kwargs = {'kind': kind, 'name': name, 'scopes': scopes, 'created_by': actor,
              'rate_limit_per_minute': int(data.get('rate_limit') or 60),
              'allowed_ips': [ip.strip() for ip in str(data.get('allowed_ips') or '').replace('\n', ',').split(',') if ip.strip()],
              'notes': (data.get('notes') or '').strip()}
    if kind == APIAccessToken.KIND_VENDOR:
        kwargs['vendor'] = _get(data.get('vendor_id'))
        kwargs['scopes'] = scopes or [APIAccessToken.SCOPE_PUSH_SERVICES]
    else:
        partner = (data.get('partner_name') or '').strip()
        if not partner:
            raise common.ServiceError("Third party name is required.")
        kwargs['partner_name'] = partner
        kwargs['scopes'] = scopes or [APIAccessToken.SCOPE_PUSH_VENDORS, APIAccessToken.SCOPE_PUSH_SERVICES]
    if data.get('expires_on'):
        kwargs['expires_at'] = timezone.make_aware(
            timezone.datetime.combine(common.parse_date(data['expires_on']), timezone.datetime.max.time().replace(microsecond=0)))
    override = data.get('auto_approve_override')
    kwargs['auto_approve_override'] = None if override in (None, '', 'default') else bool(override)
    result = APIAccessToken.issue(**kwargs)
    token, raw = result if isinstance(result, tuple) else (result, getattr(result, 'raw_token', ''))
    common.log(actor, 'api.token.issue', 'APIAccessToken', token.id, f"{token.name} ({kind})")
    return {**_token_json(token), 'raw_token': raw}


def revoke_token(actor, token_id):
    try:
        token = APIAccessToken.objects.select_related('vendor').get(pk=token_id)
    except APIAccessToken.DoesNotExist:
        raise common.ServiceError("API key not found.", 404)
    token.revoke(actor)
    common.log(actor, 'api.token.revoke', 'APIAccessToken', token.id, token.name)
    return _token_json(token)


def options():
    return {
        'approvals': common.choices(Vendor.APPROVAL_CHOICES),
        'categories': common.choices(Vendor.CATEGORY_CHOICES),
        'sources': common.choices(Vendor.SOURCE_CHOICES),
        'service_categories': [{'id': c.id, 'code': c.code, 'name': c.name} for c in ServiceCategory.objects.catalog().filter(active=True)],
        'test_categories': [{'id': c.id, 'name': c.name} for c in TestCategory.objects.filter(active=True)],
        'service_statuses': common.choices(VendorService.STATUS_CHOICES),
        'service_types': common.choices(VendorService.TYPE_CHOICES),
        'service_sources': common.choices(VendorService.SOURCE_CHOICES),
        'markup_types': common.choices(VendorService.MARKUP_CHOICES),
        'scopes': common.choices(SCOPES),
        'vendors': [{'id': v.id, 'name': v.name} for v in Vendor.objects.order_by('name')],
        'default_gst': float(PlatformSetting.get_solo().default_gst_rate),
    }
