"""Customers, vendor logins and staff: list, create, edit. Only people with `manage_staff` may create staff."""
from django.db import transaction
from django.db.models import Count, Q

from Console import common
from Console.common import iso
from Core.models import Branch
from UserDetail.models import CustomerProfile, StaffProfile, User
from Vendor.models import Vendor, VendorBranch

CUSTOMER_FIELDS = ['date_of_birth', 'gender', 'customer_id', 'employee_id', 'policy_number', 'address_line',
                   'city', 'state', 'pincode', 'internal_notes']
CREATABLE_STAFF_ROLES = [StaffProfile.ROLE_MANAGER, StaffProfile.ROLE_EXECUTIVE]
PERMISSION_LABELS = [
    (StaffProfile.PERM_CUSTOMERS, 'Customers'), (StaffProfile.PERM_VENDORS, 'Vendors and tests'),
    (StaffProfile.PERM_APPOINTMENTS, 'Appointments'), (StaffProfile.PERM_FINANCE, 'Finance'),
    (StaffProfile.PERM_REPORT_FILES, 'Open report files'), (StaffProfile.PERM_REPORT_STATUS, 'See report status'),
    (StaffProfile.PERM_EVENTS, 'Events'), (StaffProfile.PERM_API_ACCESS, 'API access'),
    (StaffProfile.PERM_SETTINGS, 'Settings'), (StaffProfile.PERM_STAFF, 'Manage staff'),
]


def _row(u):
    data = {
        'id': u.id, 'user_id': u.user_id, 'name': u.full_name or '-', 'mobile': u.contact_number, 'email': u.email,
        'role': u.role, 'role_label': u.get_role_display(), 'active': u.is_active,
        'verified': u.is_mobile_verified, 'joined': iso(u.created_at), 'last_login': iso(u.last_login),
        'city': '', 'source': '', 'extra': '',
    }
    profile = getattr(u, 'customer_profile', None) if u.role == User.ROLE_CUSTOMER else None
    if profile:
        data.update(city=profile.city, source=profile.get_registration_source_display(),
                    verified_by_staff=profile.is_verified)
        data['extra'] = f"{getattr(u, 'bookings_count', 0)} bookings"
    if u.role == User.ROLE_VENDOR:
        vendor = getattr(u, 'vendor_account', None) or Vendor.objects.filter(user=u).first()
        if vendor:
            data.update(city=vendor.city, extra=vendor.name, vendor_id=vendor.id, source=vendor.get_source_display())
    if u.role == User.ROLE_STAFF:
        sp = getattr(u, 'staff_profile', None)
        if sp:
            data.update(staff_role=sp.staff_role, extra=sp.get_staff_role_display(), city=sp.branch.city if sp.branch else '')
    return data


def listing(params):
    qs = User.objects.all().annotate(bookings_count=Count('appointments', distinct=True))
    qs = qs.select_related('customer_profile', 'staff_profile', 'staff_profile__branch')
    if params.get('role'):
        qs = qs.filter(role=params['role'])
    active = common.flag(params, 'active')
    if active is not None:
        qs = qs.filter(is_active=active)
    verified = common.flag(params, 'verified')
    if verified is not None:
        qs = qs.filter(is_mobile_verified=verified)
    if params.get('source'):
        qs = qs.filter(customer_profile__registration_source=params['source'])
    if params.get('staff_role'):
        qs = qs.filter(staff_profile__staff_role=params['staff_role'])
    if params.get('city'):
        qs = qs.filter(Q(customer_profile__city__icontains=params['city']) | Q(vendor_account__city__icontains=params['city']))
    if params.get('branch'):
        qs = qs.filter(Q(customer_profile__branch_id=params['branch']) | Q(staff_profile__branch_id=params['branch']))
    if params.get('date_from'):
        qs = qs.filter(created_at__date__gte=common.parse_date(params['date_from']))
    if params.get('date_to'):
        qs = qs.filter(created_at__date__lte=common.parse_date(params['date_to']))
    if params.get('q'):
        q = params['q'].strip()
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(contact_number__icontains=q)
                       | Q(email__icontains=q) | Q(user_id__icontains=q) | Q(customer_profile__customer_id__icontains=q)
                       | Q(customer_profile__employee_id__icontains=q) | Q(customer_profile__policy_number__icontains=q))
    order = {'name': 'first_name', 'oldest': 'created_at', 'bookings': '-bookings_count'}.get(params.get('sort'), '-created_at')
    data = common.paginate(qs.order_by(order, 'id'), params, _row)
    counts = {r['role']: r['n'] for r in User.objects.values('role').annotate(n=Count('id'))}
    data['counts'] = counts
    return data


def detail(user_id):
    u = _get(user_id)
    data = _row(u)
    data.update(first_name=u.first_name, last_name=u.last_name)
    if u.role == User.ROLE_CUSTOMER and hasattr(u, 'customer_profile'):
        p = u.customer_profile
        data['profile'] = {
            'date_of_birth': p.date_of_birth.isoformat() if p.date_of_birth else '', 'gender': p.gender,
            'customer_id': p.customer_id, 'employee_id': p.employee_id, 'policy_number': p.policy_number,
            'address_line': p.address_line, 'city': p.city, 'state': p.state, 'pincode': p.pincode,
            'branch': p.branch_id, 'internal_notes': p.internal_notes, 'is_verified': p.is_verified,
        }
        from Appointment.models import Appointment
        data['recent'] = [{
            'id': a.id, 'reference': a.reference_number, 'vendor': a.vendor.name, 'date': a.scheduled_date.isoformat(),
            'status_label': a.get_status_display(), 'total': float(a.total_amount)}
            for a in Appointment.objects.filter(customer=u).select_related('vendor').order_by('-created_at')[:8]]
    if u.role == User.ROLE_STAFF and hasattr(u, 'staff_profile'):
        sp = u.staff_profile
        data['profile'] = {
            'staff_role': sp.staff_role, 'employee_code': sp.employee_code, 'designation': sp.designation,
            'department': sp.department, 'branch': sp.branch_id, 'permissions': sp.permissions,
            'custom_permissions': sp.custom_permissions, 'has_password': u.has_usable_password(),
        }
    return data


def _get(user_id):
    try:
        return User.objects.select_related('customer_profile', 'staff_profile').get(pk=user_id)
    except User.DoesNotExist:
        raise common.ServiceError("User not found.", 404)


def _new_user(data, role):
    mobile = common.clean_mobile(data.get('mobile'))
    if User.objects.filter(contact_number=mobile).exists():
        raise common.ServiceError("A user with this mobile number already exists.")
    first = (data.get('first_name') or '').strip()
    if not first:
        raise common.ServiceError("First name is required.")
    user = User(contact_number=mobile, first_name=first, last_name=(data.get('last_name') or '').strip(),
                email=(data.get('email') or '').strip(), role=role)
    user.set_unusable_password()
    return user


def _apply_password(user, password):
    """Sets the admin login password. Empty means leave it alone (staff then use the OTP login)."""
    password = password or ''
    if not password:
        return False
    from UserDetail.services import validate_new_password
    try:
        validate_new_password(password, user)
    except common.ServiceError as ex:
        raise common.ServiceError(ex.message)
    user.set_password(password)
    return True


@transaction.atomic
def create_customer(actor, data):
    user = _new_user(data, User.ROLE_CUSTOMER)
    common.save_clean(user, exclude=['password'])
    profile = CustomerProfile(user=user, created_by=actor, registration_source=CustomerProfile.SOURCE_STAFF,
                              is_verified=True, verified_by=actor)
    clean = {k: (data.get(k) or None if k == 'date_of_birth' else data.get(k, '')) for k in CUSTOMER_FIELDS if k in data}
    if clean.get('date_of_birth'):
        clean['date_of_birth'] = common.parse_date(clean['date_of_birth'], 'date of birth')
    common.apply_fields(profile, clean, CUSTOMER_FIELDS)
    if data.get('branch'):
        profile.branch = Branch.objects.filter(pk=data['branch']).first()
    common.save_clean(profile, exclude=['user'])
    common.log(actor, 'customer.create', 'User', user.user_id, f"Customer {user.full_name} created")
    return detail(user.id)


@transaction.atomic
def create_vendor_login(actor, data):
    """Vendor with its owner login. Staff created vendors are approved immediately."""
    from Console.services import vendors
    return vendors.create(actor, data)


@transaction.atomic
def create_staff(actor, data):
    if not common.has_permission(actor, StaffProfile.PERM_STAFF):
        raise common.ServiceError("Only an admin can add staff members.", 403)
    role = data.get('staff_role')
    if role not in CREATABLE_STAFF_ROLES:
        raise common.ServiceError("Choose Manager or Executive.")
    user = _new_user(data, User.ROLE_STAFF)
    _apply_password(user, data.get('password'))
    common.save_clean(user, exclude=['password'])
    profile = StaffProfile(user=user, staff_role=role, custom_permissions=_clean_permissions(data.get('custom_permissions')))
    common.apply_fields(profile, data, ['employee_code', 'designation', 'department'])
    if data.get('branch'):
        profile.branch = Branch.objects.filter(pk=data['branch']).first()
    common.save_clean(profile, exclude=['user'])
    common.log(actor, 'staff.create', 'User', user.user_id, f"{role.title()} {user.full_name} created")
    return detail(user.id)


def _clean_permissions(raw):
    valid = {code for code, _ in PERMISSION_LABELS}
    return {k: bool(v) for k, v in (raw or {}).items() if k in valid}


@transaction.atomic
def update(actor, user_id, data):
    u = _get(user_id)
    if u.role == User.ROLE_STAFF and not common.has_permission(actor, StaffProfile.PERM_STAFF):
        raise common.ServiceError("Only an admin can edit staff members.", 403)
    if u.is_superuser and not actor.is_superuser:
        raise common.ServiceError("You cannot edit this account.", 403)
    common.apply_fields(u, data, ['first_name', 'last_name', 'email'])
    if data.get('mobile') and common.clean_mobile(data['mobile']) != u.contact_number:
        mobile = common.clean_mobile(data['mobile'])
        if User.objects.filter(contact_number=mobile).exclude(pk=u.pk).exists():
            raise common.ServiceError("Another user already has this mobile number.")
        u.contact_number = mobile
    password_changed = u.role == User.ROLE_STAFF and _apply_password(u, data.get('password'))
    common.save_clean(u, exclude=['password'])
    if password_changed:
        common.log(actor, 'staff.password_set', 'User', u.user_id, f"Admin login password set for {u.full_name}")
    if u.role == User.ROLE_CUSTOMER and hasattr(u, 'customer_profile'):
        p = u.customer_profile
        payload = dict(data)
        if 'date_of_birth' in payload:
            payload['date_of_birth'] = common.parse_date(payload['date_of_birth'], 'date of birth')
        common.apply_fields(p, payload, CUSTOMER_FIELDS)
        if 'branch' in data:
            p.branch = Branch.objects.filter(pk=data['branch']).first() if data['branch'] else None
        common.save_clean(p, exclude=['user'])
    if u.role == User.ROLE_STAFF and hasattr(u, 'staff_profile'):
        sp = u.staff_profile
        if data.get('staff_role') in CREATABLE_STAFF_ROLES and sp.staff_role != StaffProfile.ROLE_HOD:
            sp.staff_role = data['staff_role']
        common.apply_fields(sp, data, ['employee_code', 'designation', 'department'])
        if 'custom_permissions' in data:
            sp.custom_permissions = _clean_permissions(data['custom_permissions'])
        if 'branch' in data:
            sp.branch = Branch.objects.filter(pk=data['branch']).first() if data['branch'] else None
        common.save_clean(sp, exclude=['user'])
    common.log(actor, 'user.update', 'User', u.user_id, f"{u.full_name} updated")
    return detail(u.id)


def set_active(actor, user_id, active):
    u = _get(user_id)
    if u.pk == actor.pk:
        raise common.ServiceError("You cannot deactivate your own account.")
    if u.is_superuser or (u.role == User.ROLE_STAFF and not common.has_permission(actor, StaffProfile.PERM_STAFF)):
        raise common.ServiceError("You cannot change this account.", 403)
    u.is_active = active
    u.save(update_fields=['is_active'])
    common.log(actor, 'user.activate' if active else 'user.deactivate', 'User', u.user_id, u.full_name)
    return _row(u)


def verify_customer(actor, user_id):
    u = _get(user_id)
    if not hasattr(u, 'customer_profile'):
        raise common.ServiceError("This user is not a customer.")
    from django.utils import timezone
    p = u.customer_profile
    p.is_verified, p.verified_by, p.verified_at = True, actor, timezone.now()
    p.save()
    common.log(actor, 'customer.verify', 'User', u.user_id, u.full_name)
    return _row(u)


def options(actor):
    return {
        'roles': common.choices(User.ROLE_CHOICES),
        'sources': common.choices(CustomerProfile.SOURCE_CHOICES),
        'staff_roles': common.choices([(r, r.title()) for r in CREATABLE_STAFF_ROLES]),
        'permissions': common.choices(PERMISSION_LABELS),
        'role_defaults': {r: StaffProfile.ROLE_DEFAULT_PERMISSIONS[r] for r in CREATABLE_STAFF_ROLES},
        'branches': [{'id': b.id, 'name': b.name} for b in Branch.objects.filter(active=True)],
        'can_create_staff': common.has_permission(actor, StaffProfile.PERM_STAFF),
        'vendor_categories': common.choices(Vendor.CATEGORY_CHOICES),
    }
