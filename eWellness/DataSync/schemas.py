"""Field definitions for the public push API.

One list of `Field` objects per record type does two jobs: it validates every incoming row, and it
generates the field tables on the documentation page, so the docs can never drift from the API.

Validation is strict on purpose. Unknown fields are rejected (never silently dropped), types are
never coerced, text with HTML or control characters is refused, and every problem in a row is
reported at once so an integrator can fix a whole row in one pass.
"""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email

from Catalog.models import VendorService
from utils.validators import gstin_validator, ifsc_validator, mobile_validator, pan_validator, pincode_validator
from Vendor.models import Vendor

MAX_VENDORS_PER_REQUEST = 100
MAX_SERVICES_PER_REQUEST = 500
MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_PRICE = Decimal('1000000')

_CONTROL_CHARS = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_HTML_TAG = re.compile(r'<\s*[A-Za-z/!?]')
_EXTERNAL_ID = re.compile(r'^[A-Za-z0-9._:@\-]{1,100}$')
_CODE = re.compile(r'^[a-z0-9\-]{1,30}$')
_PHONE_NOISE = re.compile(r'[\s\-()]')

KIND_LABELS = {
    'id': 'string', 'string': 'string', 'text': 'string', 'enum': 'string (enum)', 'bool': 'boolean',
    'int': 'integer', 'decimal': 'decimal', 'coord': 'decimal', 'email': 'string (email)', 'url': 'string (URL)',
    'phone': 'string (phone)', 'pincode': 'string (6 digits)', 'gstin': 'string (GSTIN)', 'pan': 'string (PAN)',
    'ifsc': 'string (IFSC)', 'list': 'array of strings', 'code_list': 'array of strings',
}


@dataclass(frozen=True)
class Field:
    name: str
    kind: str
    required: bool = False
    max_length: int = 0
    description: str = ''
    example: object = ''
    choices: tuple = ()
    minimum: object = None
    maximum: object = None
    default: str = ''
    locked: bool = False
    condition: str = ''


class FieldError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class RowErrors(Exception):
    """Raised when a row cannot be accepted. `errors` is a list of {field, code, message}."""

    def __init__(self, errors):
        super().__init__('Invalid row')
        self.errors = errors


def _error(field, code, message):
    return {'field': field, 'code': code, 'message': message}


# ------------------------------------------------------------------ cleaners
def _text(spec, value, multiline=False):
    if not isinstance(value, str):
        raise FieldError('invalid_type', 'Must be a string.')
    value = value.strip()
    if _CONTROL_CHARS.search(value if not multiline else value.replace('\n', '').replace('\r', '').replace('\t', '')):
        raise FieldError('invalid_characters', 'Contains control characters.')
    if _HTML_TAG.search(value):
        raise FieldError('invalid_characters', 'HTML is not allowed.')
    if spec.max_length and len(value) > spec.max_length:
        raise FieldError('too_long', f'Must be at most {spec.max_length} characters.')
    return value


def _clean_string(spec, value):
    return _text(spec, value)


def _clean_long_text(spec, value):
    return _text(spec, value, multiline=True)


def _clean_id(spec, value):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise FieldError('invalid_type', 'Must be a string.')
    value = str(value).strip()
    if not _EXTERNAL_ID.match(value):
        raise FieldError('invalid_format', 'Use 1 to 100 letters, digits or . _ : @ - (no spaces or slashes).')
    return value


def _clean_enum(spec, value):
    if not isinstance(value, str):
        raise FieldError('invalid_type', 'Must be a string.')
    value = value.strip().lower()
    if value not in spec.choices:
        raise FieldError('invalid_choice', 'Must be one of: ' + ', '.join(spec.choices) + '.')
    return value


def _clean_bool(spec, value):
    if not isinstance(value, bool):
        raise FieldError('invalid_type', 'Must be true or false (a JSON boolean).')
    return value


def _clean_int(spec, value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise FieldError('invalid_type', 'Must be a whole number.')
    if spec.minimum is not None and value < spec.minimum:
        raise FieldError('too_small', f'Must be at least {spec.minimum}.')
    if spec.maximum is not None and value > spec.maximum:
        raise FieldError('too_large', f'Must be at most {spec.maximum}.')
    return value


def _decimal(spec, value, places):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise FieldError('invalid_type', 'Must be a number.')
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise FieldError('invalid_type', 'Must be a number.')
    if not number.is_finite():
        raise FieldError('invalid_type', 'Must be a finite number.')
    step = Decimal(1).scaleb(-places)
    if number != number.quantize(step):
        raise FieldError('too_precise', f'Use at most {places} decimal places.')
    number = number.quantize(step)
    if spec.minimum is not None and number < Decimal(str(spec.minimum)):
        raise FieldError('too_small', f'Must be at least {spec.minimum}.')
    if spec.maximum is not None and number > Decimal(str(spec.maximum)):
        raise FieldError('too_large', f'Must be at most {spec.maximum}.')
    return number


def _clean_decimal(spec, value):
    return _decimal(spec, value, 2)


def _clean_coord(spec, value):
    return _decimal(spec, value, 6)


def _clean_email(spec, value):
    value = _text(spec, value)
    try:
        validate_email(value)
    except ValidationError:
        raise FieldError('invalid_format', 'Enter a valid email address.')
    return value.lower()


_URL_VALIDATOR = URLValidator(schemes=['http', 'https'])


def _clean_url(spec, value):
    value = _text(spec, value)
    try:
        _URL_VALIDATOR(value)
    except ValidationError:
        raise FieldError('invalid_format', 'Enter a valid http or https URL.')
    return value


def _clean_phone(spec, value):
    if not isinstance(value, str):
        raise FieldError('invalid_type', 'Must be a string.')
    value = _PHONE_NOISE.sub('', value)
    if not mobile_validator.regex.search(value):
        raise FieldError('invalid_format', 'Enter 10 to 15 digits, with an optional leading +.')
    return value


def _regex_cleaner(validator, upper, message):
    def clean(spec, value):
        if not isinstance(value, str):
            raise FieldError('invalid_type', 'Must be a string.')
        value = value.strip().upper() if upper else value.strip()
        if not validator.regex.search(value):
            raise FieldError('invalid_format', message)
        return value
    return clean


def _clean_list(spec, value):
    if not isinstance(value, list):
        raise FieldError('invalid_type', 'Must be an array of strings.')
    if len(value) > 100:
        raise FieldError('too_many', 'At most 100 items.')
    out = []
    for item in value:
        item = _text(Field(spec.name, 'string', max_length=spec.max_length or 150), item)
        if item:
            out.append(item)
    return out


def _clean_code_list(spec, value):
    if not isinstance(value, list) or not value:
        raise FieldError('invalid_type', 'Must be a non-empty array of codes.')
    if len(value) > 10:
        raise FieldError('too_many', 'At most 10 codes.')
    out = []
    for item in value:
        if not isinstance(item, str) or not _CODE.match(item.strip().lower()):
            raise FieldError('invalid_format', 'Codes use lowercase letters, digits and hyphens, for example dc-test.')
        code = item.strip().lower()
        if code not in out:
            out.append(code)
    return out


CLEANERS = {
    'id': _clean_id, 'string': _clean_string, 'text': _clean_long_text, 'enum': _clean_enum, 'bool': _clean_bool,
    'int': _clean_int, 'decimal': _clean_decimal, 'coord': _clean_coord, 'email': _clean_email, 'url': _clean_url,
    'phone': _clean_phone, 'list': _clean_list, 'code_list': _clean_code_list,
    'pincode': _regex_cleaner(pincode_validator, False, 'Enter a valid 6 digit pincode.'),
    'gstin': _regex_cleaner(gstin_validator, True, 'Enter a valid 15 character GSTIN.'),
    'pan': _regex_cleaner(pan_validator, True, 'Enter a valid 10 character PAN.'),
    'ifsc': _regex_cleaner(ifsc_validator, True, 'Enter a valid IFSC code, for example HDFC0001234.'),
}


def clean_row(fields, row):
    """Return (cleaned, errors). `None` means "not provided"; an omitted optional field is left unchanged."""
    if not isinstance(row, dict):
        return {}, [_error(None, 'invalid_row', 'Each item must be a JSON object.')]
    known = {f.name for f in fields}
    errors = [_error(key, 'unknown_field', f"'{key}' is not an accepted field.") for key in row if key not in known]
    cleaned = {}
    for spec in fields:
        value = row.get(spec.name)
        if value is None or (isinstance(value, str) and not value.strip() and spec.kind not in ('string', 'text')):
            if spec.required:
                errors.append(_error(spec.name, 'required', 'This field is required.'))
            continue
        try:
            cleaned[spec.name] = CLEANERS[spec.kind](spec, value)
        except FieldError as ex:
            errors.append(_error(spec.name, ex.code, ex.message))
            continue
        if spec.required and cleaned[spec.name] in ('', []):
            errors.append(_error(spec.name, 'required', 'This field is required.'))
    return cleaned, errors


# ------------------------------------------------------------------ vendors
VENDOR_CATEGORIES = tuple(value for value, _ in Vendor.CATEGORY_CHOICES)

VENDOR_FIELDS = [
    Field('external_id', 'id', required=True, max_length=100, example='RF-001',
          description='Your own unique id for this vendor. It is the key used to update the same vendor on the next push.'),
    Field('name', 'string', required=True, max_length=200, example='Riverfront Health Labs',
          description='Trading name shown to customers.'),
    Field('legal_name', 'string', max_length=200, example='Riverfront Health Labs Pvt Ltd', locked=True,
          description='Registered legal name. Used on payout documents.'),
    Field('category', 'enum', required=True, choices=VENDOR_CATEGORIES, example='diagnostic_centre',
          description='Type of centre.'),
    Field('service_categories', 'code_list', required=True, example=['dc-test'],
          description='Service types this vendor offers. Use the codes returned by GET /api/v1/reference/.'),
    Field('description', 'text', max_length=2000, example='NABL accredited diagnostic centre.',
          description='Short description shown on the vendor page.'),
    Field('website', 'url', max_length=200, example='https://riverfrontlabs.example', description='Public website.'),
    Field('email', 'email', max_length=254, example='care@riverfrontlabs.example', description='Public contact email.'),
    Field('contact_number', 'phone', example='07940001234',
          description='Public phone number. Landline or mobile, 10 to 15 digits, optional leading +.'),
    Field('alternate_contact_number', 'phone', example='9876500002', description='Second phone number.'),
    Field('contact_person_name', 'string', max_length=150, example='Meera Shah', description='Person E-Wellness staff should call.'),
    Field('contact_person_designation', 'string', max_length=100, example='Operations Manager', description='Their role.'),
    Field('contact_person_phone', 'phone', example='9876500002', description='Their phone number.'),
    Field('contact_person_email', 'email', max_length=254, example='meera@riverfrontlabs.example', description='Their email.'),
    Field('address_line1', 'string', required=True, max_length=255, example='12 Ashram Road', description='Street and area.'),
    Field('address_line2', 'string', max_length=255, example='Near Income Tax Circle', description='Second address line.'),
    Field('landmark', 'string', max_length=150, example='Opposite Gandhi Ashram', description='Nearby landmark.'),
    Field('city', 'string', required=True, max_length=100, example='Ahmedabad', description='City.'),
    Field('state', 'string', max_length=100, example='Gujarat', description='State.'),
    Field('pincode', 'pincode', example='380009', description='6 digit pincode.'),
    Field('latitude', 'coord', minimum=-90, maximum=90, example=23.0395,
          description='Latitude, up to 6 decimal places. Send together with longitude. Used for the nearby search.'),
    Field('longitude', 'coord', minimum=-180, maximum=180, example=72.566,
          description='Longitude, up to 6 decimal places.'),
    Field('gst_registered', 'bool', required=True, locked=True, example=True,
          description='Whether the vendor is GST registered. When true, GST is added to what E-Wellness pays the vendor.'),
    Field('gst_number', 'gstin', locked=True, example='24AABCR5055K1Z5', condition='Required when gst_registered is true.',
          description='15 character GSTIN.'),
    Field('pan_number', 'pan', locked=True, example='AABCR5055K', description='10 character PAN.'),
    Field('registration_number', 'string', max_length=100, example='GJ/CEA/2019/4471',
          description='Clinical establishment or licence number.'),
    Field('accreditations', 'string', max_length=255, example='NABL, NABH', description='Accreditations, comma separated.'),
    Field('bank_account_name', 'string', max_length=150, locked=True, example='Riverfront Health Labs',
          description='Name on the payout bank account.'),
    Field('bank_name', 'string', max_length=150, locked=True, example='HDFC Bank', description='Bank name.'),
    Field('bank_account_number', 'string', max_length=30, locked=True, example='50200012345678',
          description='Payout account number.'),
    Field('bank_ifsc', 'ifsc', locked=True, example='HDFC0000123', description='IFSC of the payout account.'),
    Field('upi_id', 'string', max_length=100, locked=True, example='riverfront@hdfcbank', description='UPI id, if payouts use UPI.'),
]
LOCKED_VENDOR_FIELDS = {f.name for f in VENDOR_FIELDS if f.locked}


def validate_vendor(row):
    cleaned, errors = clean_row(VENDOR_FIELDS, row)
    if cleaned.get('gst_registered') and not cleaned.get('gst_number'):
        errors.append(_error('gst_number', 'required', 'Required when gst_registered is true.'))
    if ('latitude' in cleaned) != ('longitude' in cleaned):
        errors.append(_error('latitude', 'incomplete', 'Send latitude and longitude together.'))
    if errors:
        raise RowErrors(errors)
    return cleaned


# ------------------------------------------------------------------ tests / services
SERVICE_TYPES = tuple(value for value, _ in VendorService.TYPE_CHOICES)

SERVICE_FIELDS = [
    Field('external_id', 'id', required=True, max_length=100, example='CBC-001',
          description='Your own unique id for this test. It is the key used to update the same test on the next push.'),
    Field('name', 'string', required=True, max_length=250, example='Complete Blood Count (CBC)', description='Test name shown to customers.'),
    Field('service_type', 'enum', choices=SERVICE_TYPES, default='test', example='test', description='What kind of item this is.'),
    Field('code', 'string', max_length=60, example='HEM-001', description="The vendor's internal test code."),
    Field('service_category', 'string', max_length=30, example='dc-test',
          description='Service type code. Required unless the vendor offers exactly one service type.'),
    Field('test_category', 'string', max_length=140, example='blood-tests',
          description='Test group slug from GET /api/v1/reference/, for example blood-tests.'),
    Field('description', 'text', max_length=2000, example='Counts red cells, white cells and platelets.', description='What the test covers.'),
    Field('includes', 'list', max_length=150, example=['Hemoglobin', 'WBC', 'Platelets'],
          description='Parameters included, mainly for packages. Up to 100 items.'),
    Field('preparation_instructions', 'text', max_length=2000, example='No special preparation.',
          description='What the customer must do before the visit.'),
    Field('sample_type', 'string', max_length=80, example='Blood', description='Sample collected.'),
    Field('fasting_required', 'bool', default='false', example=False, description='Whether fasting is needed.'),
    Field('report_tat_hours', 'int', minimum=0, maximum=2160, example=6, description='Report turnaround in hours.'),
    Field('home_collection_available', 'bool', default='false', example=True, description='Whether home sample collection is offered.'),
    Field('duration_minutes', 'int', minimum=5, maximum=600, default='30', example=15, description='Slot length needed, in minutes.'),
    Field('mrp', 'decimal', required=True, minimum='0.01', maximum=MAX_PRICE, example='500.00',
          description='The price the customer pays, before GST. Whole rupees or up to 2 decimal places.'),
    Field('vendor_price', 'decimal', required=True, minimum=0, maximum=MAX_PRICE, example='350.00',
          description='The rate E-Wellness pays the vendor, before GST. Cannot be higher than mrp.'),
    Field('gst_percent', 'decimal', minimum=0, maximum=100, default='platform default (18)', example='18.00',
          description='GST rate applied to this test.'),
    Field('active', 'bool', default='true', example=True,
          description='Set to false to take the test off sale immediately. Set back to true to restore it.'),
]


def validate_service(row):
    cleaned, errors = clean_row(SERVICE_FIELDS, row)
    if 'mrp' in cleaned and 'vendor_price' in cleaned and cleaned['vendor_price'] > cleaned['mrp']:
        errors.append(_error('vendor_price', 'exceeds_mrp', 'The vendor price cannot be higher than the MRP.'))
    if errors:
        raise RowErrors(errors)
    return cleaned


# ------------------------------------------------------------------ documentation helpers
def _limits(spec):
    parts = []
    if spec.max_length and spec.kind not in ('list',):
        parts.append(f'max {spec.max_length} chars')
    if spec.choices:
        parts.append('one of: ' + ', '.join(spec.choices))
    if spec.minimum is not None and spec.maximum is not None:
        parts.append(f'{spec.minimum} to {spec.maximum}')
    elif spec.minimum is not None:
        parts.append(f'min {spec.minimum}')
    if spec.kind == 'decimal':
        parts.append('max 2 decimal places')
    if spec.kind == 'coord':
        parts.append('max 6 decimal places')
    return '; '.join(str(p) for p in parts)


def describe(fields):
    """Rows for the documentation tables."""
    return [{
        'name': f.name, 'type': KIND_LABELS[f.kind], 'required': f.required, 'condition': f.condition,
        'limits': _limits(f), 'default': f.default, 'locked': f.locked, 'description': f.description,
        'example': f.example,
    } for f in fields]
