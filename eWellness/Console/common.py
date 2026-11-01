"""Small helpers shared by every staff console service."""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.utils import timezone

from Core.models import ActivityLog
from utils.exceptions import ServiceError

PAGE_SIZE = 20
TWO_PLACES = Decimal('0.01')


def dec(value, default='0'):
    try:
        return Decimal(str(value if value not in (None, '') else default))
    except (InvalidOperation, ValueError):
        raise ServiceError("Please enter a valid amount.")


def money(value):
    """Decimal rounded to paise."""
    return Decimal(value or 0).quantize(TWO_PLACES)


def num(value):
    """JSON friendly number."""
    return float(money(value))


def parse_date(value, label='date'):
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], '%Y-%m-%d').date()
    except ValueError:
        raise ServiceError(f"Please enter a valid {label}.")


def parse_time(value, label='time'):
    if not value:
        raise ServiceError(f"Please choose a {label}.")
    if hasattr(value, 'hour'):
        return value
    for fmt in ('%H:%M', '%H:%M:%S'):
        try:
            return datetime.strptime(str(value).strip(), fmt).time()
        except ValueError:
            continue
    raise ServiceError(f"Please enter a valid {label}.")


def iso(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return timezone.localtime(value).isoformat() if timezone.is_aware(value) else value.isoformat()
    return value.isoformat()


def csv_ints(value):
    out = []
    for part in str(value or '').split(','):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return out


def flag(params, name):
    value = params.get(name)
    if value in (None, '', 'all'):
        return None
    return str(value).lower() in ('1', 'true', 'yes', 'on')


def default_period(params, days=30):
    end = parse_date(params.get('date_to')) or timezone.localdate()
    start = parse_date(params.get('date_from')) or (end - timedelta(days=days - 1))
    if start > end:
        raise ServiceError("'From' date cannot be after 'To' date.")
    return start, end


def paginate(queryset, params, serialize, size=PAGE_SIZE):
    try:
        page_no = max(int(params.get('page') or 1), 1)
    except ValueError:
        page_no = 1
    try:
        size = min(max(int(params.get('page_size') or size), 1), 200)
    except ValueError:
        pass
    paginator = Paginator(queryset, size)
    try:
        page = paginator.page(page_no)
    except EmptyPage:
        page = paginator.page(paginator.num_pages)
    return {
        'rows': [serialize(obj) for obj in page.object_list],
        'page': page.number,
        'pages': paginator.num_pages,
        'total': paginator.count,
        'page_size': size,
    }


def choices(pairs):
    return [{'value': value, 'label': label} for value, label in pairs]


def label_of(pairs, value):
    return dict(pairs).get(value, value or '')


def clean_mobile(value):
    digits = re.sub(r'\D', '', str(value or ''))[-10:]
    if not re.fullmatch(r'[6-9]\d{9}', digits):
        raise ServiceError("Please enter a valid 10 digit mobile number.")
    return digits


def save_clean(instance, exclude=None):
    """Run model validators (GSTIN, PAN, IFSC ...) and save, turning errors into readable messages."""
    try:
        instance.full_clean(exclude=exclude)
    except ValidationError as ex:
        for field, messages in ex.message_dict.items():
            raise ServiceError(f"{field.replace('_', ' ').capitalize()}: {messages[0]}")
    instance.save()
    return instance


def apply_fields(instance, data, allowed):
    """Copy whitelisted keys from `data` onto the instance."""
    for field in allowed:
        if field in data:
            value = data[field]
            if isinstance(value, str):
                value = value.strip()
            setattr(instance, field, value)


def log(user, action, entity_type='', entity_id='', description='', **metadata):
    ActivityLog.objects.create(
        user=user, role=getattr(user, 'role', ''), action=action, entity_type=entity_type,
        entity_id=str(entity_id or ''), description=description, metadata=metadata or {})


def has_permission(user, code):
    if user.is_superuser:
        return True
    profile = getattr(user, 'staff_profile', None)
    return bool(profile and profile.has_permission(code))


def require_permission(user, code):
    if code and not has_permission(user, code):
        raise ServiceError("You do not have access to this section.", 403)


def person_name(user):
    if not user:
        return ''
    return user.full_name or user.contact_number
