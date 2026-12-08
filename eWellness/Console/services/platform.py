"""Settings, branches, service categories and the audit trail."""
from decimal import Decimal

from django.db import models

from Console import common
from Core.models import ActivityLog, Branch, PlatformSetting, ServiceCategory

GROUPS = [
    ('Vendor data approval', ['auto_approve_vendor_data', 'auto_approve_partner_vendors']),
    ('Booking and rescheduling', [
        'allow_multiple_services_per_appointment', 'allow_customer_reschedule',
        'customer_reschedule_needs_vendor_approval', 'allow_vendor_reschedule',
        'vendor_reschedule_needs_customer_confirmation', 'reschedule_cutoff_enabled', 'reschedule_cutoff_hours',
        'max_reschedules_per_appointment', 'slot_hold_minutes']),
    ('Cancellation and refunds', [
        'allow_customer_cancellation', 'cancellation_cutoff_enabled', 'cancellation_cutoff_hours',
        'cancellation_charge_enabled', 'cancellation_charge_type', 'cancellation_charge_value',
        'no_show_refund_percent', 'payment_link_expiry_hours']),
    ('Sign in and accounts', [
        'allow_self_registration', 'require_verification_for_self_registered', 'otp_expiry_minutes',
        'otp_max_attempts', 'passcode_max_attempts', 'passcode_lock_minutes']),
    ('Search', ['nearby_search_radius_km', 'max_search_radius_km']),
    ('Pricing and reports', ['default_gst_rate', 'auto_release_reports']),
    ('Support contacts', ['support_phone', 'support_whatsapp', 'support_email']),
]
SKIP = {'id', 'updated_at', 'updated_by', 'require_vendor_acceptance'}

LABELS = {
    'allow_customer_reschedule': 'Let customers reschedule',
    'customer_reschedule_needs_vendor_approval': 'Customer reschedules need care center approval',
    'allow_vendor_reschedule': 'Let care centers reschedule appointments',
    'vendor_reschedule_needs_customer_confirmation': 'Care center reschedules need customer confirmation',
    'reschedule_cutoff_enabled': 'Use a reschedule cutoff',
    'reschedule_cutoff_hours': 'Reschedule cutoff hours',
    'allow_customer_cancellation': 'Let customers cancel appointments',
    'cancellation_cutoff_enabled': 'Use a cancellation cutoff',
    'cancellation_cutoff_hours': 'Cancellation cutoff hours',
    'cancellation_charge_enabled': 'Charge for cancellations',
    'cancellation_charge_type': 'Cancellation charge type',
    'cancellation_charge_value': 'Cancellation charge (percentage or Rs)',
    'auto_approve_vendor_data': 'Auto approve care center tests and prices',
    'auto_approve_partner_vendors': 'Auto approve care centers pushed by partners',
}

# Inputs that only matter while their switch is on. The page greys them out when the switch is off.
DEPENDS_ON = {
    'reschedule_cutoff_hours': 'reschedule_cutoff_enabled',
    'cancellation_cutoff_hours': 'cancellation_cutoff_enabled',
    'cancellation_charge_type': 'cancellation_charge_enabled',
    'cancellation_charge_value': 'cancellation_charge_enabled',
    'customer_reschedule_needs_vendor_approval': 'allow_customer_reschedule',
    'vendor_reschedule_needs_customer_confirmation': 'allow_vendor_reschedule',
}


def _fields():
    return {f.name: f for f in PlatformSetting._meta.fields if f.name not in SKIP}


def _kind(field):
    if field.choices:
        return 'choice'
    if isinstance(field, models.BooleanField):
        return 'bool'
    if isinstance(field, models.DecimalField):
        return 'decimal'
    if isinstance(field, models.IntegerField):
        return 'int'
    return 'text'


def get_settings():
    setting = PlatformSetting.get_solo()
    fields = _fields()
    listed = {name for _, names in GROUPS for name in names}
    groups = list(GROUPS) + [('Other', [n for n in fields if n not in listed])]
    out = []
    for title, names in groups:
        items = []
        for name in names:
            f = fields.get(name)
            if not f:
                continue
            value = getattr(setting, name)
            item = {
                'name': name, 'kind': _kind(f), 'label': LABELS.get(name) or name.replace('_', ' ').capitalize(),
                'help': f.help_text, 'value': float(value) if isinstance(value, Decimal) else value,
                'depends_on': DEPENDS_ON.get(name, ''),
            }
            if f.choices:
                item['choices'] = [{'value': v, 'label': l} for v, l in f.choices]
            items.append(item)
        if items:
            out.append({'title': title, 'items': items})
    return {'groups': out, 'updated_at': common.iso(setting.updated_at),
            'updated_by': common.person_name(setting.updated_by)}


def update_settings(actor, data):
    setting = PlatformSetting.get_solo()
    fields = _fields()
    changed = []
    for name, value in data.items():
        f = fields.get(name)
        if not f:
            continue
        kind = _kind(f)
        if kind == 'choice':
            value = (value or '').strip()
            if value not in {v for v, _ in f.choices}:
                raise common.ServiceError(f"Choose a valid option for {LABELS.get(name, name.replace('_', ' '))}.")
        elif kind == 'bool':
            value = bool(value)
        elif kind == 'decimal':
            value = common.dec(value)
        elif kind == 'int':
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise common.ServiceError(f"{name.replace('_', ' ').capitalize()} must be a whole number.")
            if value < 0:
                raise common.ServiceError(f"{name.replace('_', ' ').capitalize()} cannot be negative.")
        else:
            value = (value or '').strip()
        if getattr(setting, name) != value:
            changed.append(name)
            setattr(setting, name, value)
    if setting.cancellation_charge_type == PlatformSetting.CHARGE_PERCENT and setting.cancellation_charge_value > 100:
        raise common.ServiceError('A cancellation charge percentage cannot be more than 100.')
    setting.updated_by = actor
    common.save_clean(setting, exclude=['updated_by'])
    if changed:
        common.log(actor, 'settings.update', 'PlatformSetting', 1, ', '.join(changed), fields=changed)
    return get_settings()


# ---- branches
BRANCH_FIELDS = ['name', 'code', 'region', 'address', 'city', 'state', 'pincode', 'contact_number', 'email',
                 'is_head_office']


def _branch_json(b):
    return {'id': b.id, 'active': b.active, **{f: getattr(b, f) for f in BRANCH_FIELDS}}


def branch_listing():
    rows = [_branch_json(b) for b in Branch.objects.order_by('-is_head_office', 'name')]
    return {'rows': rows, 'total': len(rows), 'page': 1, 'pages': 1}


def save_branch(actor, data, branch_id=None):
    branch = Branch.objects.filter(pk=branch_id).first() if branch_id else Branch()
    if branch_id and not branch:
        raise common.ServiceError("Branch not found.", 404)
    common.apply_fields(branch, data, BRANCH_FIELDS)
    if 'active' in data:
        branch.active = bool(data['active'])
    common.save_clean(branch)
    common.log(actor, 'branch.save', 'Branch', branch.id, branch.name)
    return _branch_json(branch)


# ---- service categories
def category_listing():
    rows = [{'id': c.id, 'code': c.code, 'name': c.name, 'short_description': c.short_description,
             'is_bookable': c.is_bookable, 'display_order': c.display_order, 'active': c.active}
            for c in ServiceCategory.objects.order_by('display_order', 'name')]
    return {'rows': rows, 'total': len(rows), 'page': 1, 'pages': 1}


def save_category(actor, category_id, data):
    try:
        category = ServiceCategory.objects.get(pk=category_id)
    except ServiceCategory.DoesNotExist:
        raise common.ServiceError("Category not found.", 404)
    common.apply_fields(category, data, ['name', 'short_description'])
    for key in ('is_bookable', 'active'):
        if key in data:
            setattr(category, key, bool(data[key]))
    if 'display_order' in data:
        category.display_order = int(data['display_order'] or 0)
    common.save_clean(category)
    common.log(actor, 'category.save', 'ServiceCategory', category.id, category.name)
    return category_listing()


# ---- activity log
def activity(params):
    qs = ActivityLog.objects.select_related('user')
    if params.get('action'):
        qs = qs.filter(action__icontains=params['action'])
    if params.get('role'):
        qs = qs.filter(role=params['role'])
    if params.get('date_from'):
        qs = qs.filter(created_at__date__gte=common.parse_date(params['date_from']))
    if params.get('date_to'):
        qs = qs.filter(created_at__date__lte=common.parse_date(params['date_to']))
    if params.get('q'):
        qs = qs.filter(models.Q(description__icontains=params['q']) | models.Q(entity_id__icontains=params['q'])
                       | models.Q(user__first_name__icontains=params['q']))
    return common.paginate(qs.order_by('-created_at'), params, lambda a: {
        'id': a.id, 'at': common.iso(a.created_at), 'who': common.person_name(a.user), 'role': a.role,
        'action': a.action, 'entity': f"{a.entity_type} {a.entity_id}".strip(), 'description': a.description,
        'ip': a.ip_address})
