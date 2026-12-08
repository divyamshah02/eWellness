"""Bulk Excel import of vendors, customers and tests for the staff console.

Each row is created through the same service functions the console forms use, so every
validation rule (mobile, GSTIN, PAN, IFSC, pincode, pricing ...) applies. A dry run validates the
whole file and rolls everything back, so staff can fix the sheet before the real import.
"""
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from Catalog.models import TestCategory, VendorService
from Console import common
from Console.services import people, vendors
from Core.models import Branch, ServiceCategory
from UserDetail.models import CustomerProfile
from Vendor.models import Vendor
from utils.exceptions import ServiceError

MAX_ROWS = 500
MAX_BYTES = 5 * 1024 * 1024

# (key, header, required, help text)
VENDOR_COLUMNS = [
    ('name', 'Vendor name', True, 'Trading name shown to customers'),
    ('category', 'Category', True, 'hospital, clinic, diagnostic_centre, dental_clinic, eye_care_centre or other'),
    ('login_mobile', 'Login mobile', False, '10 digit mobile for the vendor login. Leave empty to add later'),
    ('contact_number', 'Contact number', False, 'Public phone number'),
    ('email', 'Email', False, 'Vendor email'),
    ('address_line1', 'Address', True, 'Street and area'),
    ('city', 'City', True, ''),
    ('state', 'State', False, ''),
    ('pincode', 'Pincode', False, '6 digits'),
    ('latitude', 'Latitude', False, 'Decimal, for example 23.0225'),
    ('longitude', 'Longitude', False, 'Decimal, for example 72.5714'),
    ('service_categories', 'Service categories', False, 'Codes separated by commas, see the Allowed values sheet'),
    ('gst_registered', 'GST registered', False, 'yes or no'),
    ('gst_number', 'GSTIN', False, '15 character GSTIN'),
    ('pan_number', 'PAN', False, '10 character PAN'),
    ('contact_person_name', 'Contact person', False, ''),
    ('contact_person_phone', 'Contact person phone', False, '10 digits'),
    ('bank_account_name', 'Bank account name', False, ''),
    ('bank_name', 'Bank name', False, ''),
    ('bank_account_number', 'Bank account number', False, ''),
    ('bank_ifsc', 'IFSC', False, 'Example HDFC0001234'),
    ('upi_id', 'UPI ID', False, ''),
    ('partner_name', 'Partner / group', False, 'Chain or group name, if any'),
    ('external_id', 'External ID', False, 'Your own reference for this vendor'),
]
VENDOR_SAMPLES = [
    {'name': 'Riverfront Health Labs', 'category': 'diagnostic_centre', 'login_mobile': '9876500001',
     'contact_number': '07940001234', 'email': 'care@riverfrontlabs.example', 'address_line1': '12 Ashram Road',
     'city': 'Ahmedabad', 'state': 'Gujarat', 'pincode': '380009', 'latitude': '23.0395', 'longitude': '72.5660',
     'service_categories': 'dc-test', 'gst_registered': 'yes', 'gst_number': '24AAACR5055K1Z5',
     'pan_number': 'AAACR5055K', 'contact_person_name': 'Meera Shah', 'contact_person_phone': '9876500002',
     'bank_account_name': 'Riverfront Health Labs', 'bank_name': 'HDFC Bank', 'bank_account_number': '50200012345678',
     'bank_ifsc': 'HDFC0000123', 'upi_id': 'riverfront@hdfcbank', 'partner_name': '', 'external_id': 'RF-001'},
    {'name': 'Pearl Dental Care', 'category': 'dental_clinic', 'login_mobile': '9876500003',
     'contact_number': '', 'email': 'hello@pearldental.example', 'address_line1': '4 Satellite Road',
     'city': 'Ahmedabad', 'state': 'Gujarat', 'pincode': '380015', 'latitude': '', 'longitude': '',
     'service_categories': 'dental', 'gst_registered': 'no', 'gst_number': '', 'pan_number': '',
     'contact_person_name': 'Dr. Nirav Patel', 'contact_person_phone': '', 'bank_account_name': '', 'bank_name': '',
     'bank_account_number': '', 'bank_ifsc': '', 'upi_id': '', 'partner_name': '', 'external_id': ''},
]

CUSTOMER_COLUMNS = [
    ('first_name', 'First name', True, ''),
    ('last_name', 'Last name', False, ''),
    ('mobile', 'Mobile', True, '10 digit mobile, starts with 6 to 9'),
    ('email', 'Email', False, ''),
    ('date_of_birth', 'Date of birth', False, 'YYYY-MM-DD, for example 1990-04-18'),
    ('gender', 'Gender', False, 'male, female or other'),
    ('customer_id', 'Customer ID', False, 'Customer ID from the company, if any'),
    ('employee_id', 'Employee ID', False, ''),
    ('policy_number', 'Policy number', False, ''),
    ('address_line', 'Address', False, ''),
    ('city', 'City', False, ''),
    ('state', 'State', False, ''),
    ('pincode', 'Pincode', False, '6 digits'),
    ('branch_code', 'Branch code', False, 'See the Allowed values sheet'),
]
CUSTOMER_SAMPLES = [
    {'first_name': 'Aarav', 'last_name': 'Mehta', 'mobile': '9812300001', 'email': 'aarav.mehta@example.com',
     'date_of_birth': '1988-04-18', 'gender': 'male', 'customer_id': 'CUST-1001', 'employee_id': 'EMP-204',
     'policy_number': 'POL-77821', 'address_line': '21 Vastrapur Lake Road', 'city': 'Ahmedabad', 'state': 'Gujarat',
     'pincode': '380015', 'branch_code': ''},
    {'first_name': 'Isha', 'last_name': 'Desai', 'mobile': '9812300002', 'email': '',
     'date_of_birth': '1995-11-02', 'gender': 'female', 'customer_id': '', 'employee_id': '', 'policy_number': '',
     'address_line': '', 'city': 'Surat', 'state': 'Gujarat', 'pincode': '395007', 'branch_code': ''},
]

TEST_COLUMNS = [
    ('vendor', 'Vendor code', True, 'The vendor code (for example EWV-A1B2C) or the vendor login mobile. Copy it from the Vendors list on the Allowed values sheet'),
    ('name', 'Test name', True, 'Name shown to customers, for example Complete Blood Count (CBC)'),
    ('service_category', 'Service category', True, 'dc-test, dental-checkup, eye-checkup or opd. The vendor must already offer it'),
    ('service_type', 'Type', False, 'test, package, checkup or consultation. Leave empty for test'),
    ('test_category', 'Test group', False, 'Group shown in the app, for example Blood Tests or Radiology. See the Allowed values sheet'),
    ('code', 'Test code', False, "The vendor's own code for this test. Must be different for every test of a vendor"),
    ('description', 'Description', False, 'One or two lines for the customer'),
    ('includes', 'Includes', False, 'For packages: the tests inside, separated by semicolons, for example CBC; Lipid Profile; LFT'),
    ('preparation_instructions', 'Preparation', False, 'For example 8-12 hours fasting. Water is allowed'),
    ('sample_type', 'Sample', False, 'Blood, Urine, Saliva ... Leave empty for scans'),
    ('fasting_required', 'Fasting required', False, 'yes or no. Leave empty for no'),
    ('report_tat_hours', 'Report in (hours)', False, 'Whole number of hours until the report is ready'),
    ('home_collection_available', 'Home collection', False, 'yes or no. Leave empty for no'),
    ('duration_minutes', 'Slot minutes', False, 'Time one booking needs. Leave empty for 30'),
    ('mrp', 'MRP', True, 'The price the customer pays, before GST. Numbers only, for example 450'),
    ('vendor_price', 'Vendor rate', True, 'What we pay the vendor, before GST. It cannot be more than the MRP'),
    ('gst_percent', 'GST %', False, 'Leave empty to use the platform default. Enter 0 for GST exempt tests'),
    ('external_id', 'External ID', False, 'Your own reference for this test. Must be different for every test of a vendor'),
]

TEST_TYPES = [(value, label) for value, label in VendorService.TYPE_CHOICES]


def _sample_vendor(category_code):
    """A real vendor that offers the category, so the filled example passes the check on this database."""
    vendor = (Vendor.objects.filter(service_categories__code=category_code, approval_status='approved', active=True)
              .order_by('id').first())
    return vendor.vendor_code if vendor else 'EWV-00001'


def _sample_group(category_code, preferred):
    groups = TestCategory.objects.filter(Q(service_category__code=category_code) | Q(service_category__isnull=True))
    if groups.filter(name__iexact=preferred).exists():
        return preferred
    first = groups.order_by('display_order', 'name').first()
    return first.name if first else ''


def _test_samples():
    dc, dental = _sample_vendor('dc-test'), _sample_vendor('dental-checkup')
    return [
        {'vendor': dc, 'name': 'Complete Blood Count (CBC)', 'service_category': 'dc-test', 'service_type': 'test',
         'test_category': _sample_group('dc-test', 'Blood Tests'), 'code': 'IMP-CBC',
         'description': 'Counts red cells, white cells and platelets.', 'includes': '', 'preparation_instructions': '',
         'sample_type': 'Blood', 'fasting_required': 'no', 'report_tat_hours': '6', 'home_collection_available': 'yes',
         'duration_minutes': '15', 'mrp': '300', 'vendor_price': '210', 'gst_percent': '0', 'external_id': ''},
        {'vendor': dc, 'name': 'Full Body Check-up (72 tests)', 'service_category': 'dc-test', 'service_type': 'package',
         'test_category': _sample_group('dc-test', 'Health Packages'), 'code': 'IMP-PKG-FULL',
         'description': 'A complete screening for adults.',
         'includes': 'CBC; Lipid Profile; Liver Function Test; Kidney Function Test; Thyroid Profile; HbA1c',
         'preparation_instructions': '10-12 hours fasting. Water is allowed.', 'sample_type': 'Blood, Urine',
         'fasting_required': 'yes', 'report_tat_hours': '36', 'home_collection_available': 'yes', 'duration_minutes': '30',
         'mrp': '2000', 'vendor_price': '1400', 'gst_percent': '18', 'external_id': 'IMP-1002'},
        {'vendor': dental, 'name': 'Dental Check-up and Scaling', 'service_category': 'dental-checkup', 'service_type': 'checkup',
         'test_category': '', 'code': 'IMP-DEN-SCALE', 'description': 'Check-up, cleaning and scaling by a dentist.',
         'includes': '', 'preparation_instructions': '', 'sample_type': '', 'fasting_required': 'no', 'report_tat_hours': '',
         'home_collection_available': 'no', 'duration_minutes': '45', 'mrp': '800', 'vendor_price': '560', 'gst_percent': '',
         'external_id': ''},
    ]


GUIDES = {
    'vendors': {
        'steps': [
            'Download the Blank template. Download the Filled example to see how finished rows look.',
            'Fill one row per vendor. Orange headings are required. Add a Login mobile to create the vendor login at the same time.',
            'Use the codes from the Allowed values sheet for Category and Service categories.',
            'Choose Check file. Fix every row marked Skipped using its How to fix hint, then check again.',
            'Choose Import. Rows that passed are saved; skipped rows are not, so you can fix them and upload only those.',
        ],
        'tips': [
            'Mobile numbers are 10 digits and start with 6 to 9. Do not add +91 or spaces.',
            'GSTIN has 15 characters, PAN has 10 and IFSC has 11. Leave them empty if the vendor does not have one.',
            'Latitude and longitude decide who sees the vendor nearby. Leave them empty to add them later in the console.',
        ],
    },
    'customers': {
        'steps': [
            'Download the Blank template. Download the Filled example to see how finished rows look.',
            'Fill one row per customer. First name and Mobile are required.',
            'Dates use YYYY-MM-DD, for example 1990-04-18. Gender is male, female or other.',
            'Choose Check file. Fix every row marked Skipped using its How to fix hint, then check again.',
            'Choose Import. Rows that passed are saved; skipped rows are not.',
        ],
        'tips': [
            'A mobile number can belong to only one customer. Duplicates are skipped.',
            'Keep mobile numbers and pincodes as text so Excel does not remove leading digits.',
        ],
    },
    'tests': {
        'steps': [
            'Download the Blank template. Download the Filled example to see tests, a package and a check-up filled in.',
            'Open the Allowed values sheet. Copy the Vendor code, Service category and Test group exactly as written there.',
            'Fill one row per test, package or check-up. Orange headings are required.',
            'Enter two prices: MRP is what the customer pays before GST, Vendor rate is what we pay the vendor.',
            'Choose Check file. Fix every row marked Skipped using its How to fix hint, then check again.',
            'Choose Import. Tests added by staff go live straight away, with no extra approval.',
        ],
        'tips': [
            'The vendor must already offer the Service category. Add it to the vendor first if it is missing.',
            'Vendor rate cannot be more than the MRP. The difference is the platform share.',
            'Leave GST % empty to use the platform default. Enter 0 for tests that are GST exempt.',
            'Test code and External ID must be different for every test of the same vendor.',
            'Uploading a test code the vendor already has is skipped, so the same file can be checked again safely.',
            'Doctor consultations with several doctors are not imported here. The care center adds its doctors from its own portal.',
        ],
    },
}

KINDS = {
    'vendors': {'label': 'Vendors', 'columns': VENDOR_COLUMNS, 'samples': VENDOR_SAMPLES},
    'customers': {'label': 'Customers', 'columns': CUSTOMER_COLUMNS, 'samples': CUSTOMER_SAMPLES},
    'tests': {'label': 'Tests', 'columns': TEST_COLUMNS, 'samples': _test_samples},
}

# What to tell staff when a row fails. The first matching text wins.
FIXES = [
    ('no vendor found', 'Copy the Vendor code from the Vendors list on the Allowed values sheet, or use the vendor login mobile.'),
    ('does not offer', 'Open the vendor in Vendors and tests and add this service category, or change the Service category in the row.'),
    ('unknown service category', 'Use a code from the Allowed values sheet, for example dc-test, dental-checkup, eye-checkup or opd.'),
    ('information only', 'Hospitalization is for enquiries only. Pick dc-test, dental-checkup, eye-checkup or opd.'),
    ('unknown test group', 'Copy the Test group from the Allowed values sheet, or leave the cell empty.'),
    ('type must be', 'Type is test, package, checkup or consultation. Leave it empty for test.'),
    ('must be yes or no', 'Type yes or no in this cell, or leave it empty.'),
    ('must be a number', 'Enter numbers only, with no currency symbol or text, for example 450 or 450.50.'),
    ('whole number', 'Enter a whole number such as 6 or 24.'),
    ('mrp is required', 'Enter the price the customer pays before GST as a number greater than 0.'),
    ('vendor rate is required', 'Enter what we pay the vendor, before GST. Enter 0 only if the vendor is paid nothing.'),
    ('higher than the mrp', 'Lower the Vendor rate or raise the MRP. The Vendor rate is what we pay the vendor.'),
    (r'\bgstin\b', 'A GSTIN has 15 characters, for example 24AAACR5055K1Z5. Leave it empty if there is none.'),
    (r'\bgst\b', 'GST % must be between 0 and 100. Leave it empty to use the platform default.'),
    ('already exists for this vendor', 'This test is already in the catalog. Remove the row, or edit it in Vendors and tests.'),
    ('external id', 'Use a different External ID for each test of this vendor, or leave it empty.'),
    ('test name is required', 'Fill the Test name for this row.'),
    ('valid 10 digit mobile', 'Use 10 digits starting with 6 to 9. Remove +91, spaces and dashes.'),
    ('already exists', 'This mobile number is already registered. Remove the row or use a different number.'),
    ('unknown branch', 'Use a Branch code from the Allowed values sheet, or leave it empty.'),
    ('gender', 'Type male, female or other, or leave it empty.'),
    ('category must be', 'Copy the Category from the Allowed values sheet.'),
    (r'\bpan\b', 'A PAN has 10 characters, for example AAACR5055K. Leave it empty if there is none.'),
    (r'\bifsc\b', 'An IFSC has 11 characters, for example HDFC0001234.'),
    (r'\bpincode\b', 'A pincode has 6 digits.'),
    ('required', 'Fill every cell under an orange heading.'),
]


def fix_hint(message):
    text = (message or '').lower()
    return next((hint for pattern, hint in FIXES if re.search(pattern, text)), '')

HEADER_FILL = PatternFill('solid', fgColor='0F1B5C')
REQUIRED_FILL = PatternFill('solid', fgColor='C2410C')
HEADER_FONT = Font(bold=True, color='FFFFFF')


def _kind(kind):
    if kind not in KINDS:
        raise ServiceError("Choose what to import: vendors, customers or tests.")
    return KINDS[kind]


def _allowed_values(ws, kind):
    ws.append(['Field', 'Allowed value', 'Meaning'])
    if kind == 'tests':
        for value, label in TEST_TYPES:
            ws.append(['Type', value, label])
        for cat in ServiceCategory.objects.catalog().filter(active=True, is_bookable=True).order_by('display_order', 'name'):
            ws.append(['Service category', cat.code, cat.name])
        for group in TestCategory.objects.filter(active=True).select_related('service_category').order_by('service_category__name', 'name'):
            ws.append(['Test group', group.name, f"Under {group.service_category.name}" if group.service_category else 'Any service category'])
        ws.append(['Fasting, home collection', 'yes / no', ''])
        vendor_rows = (Vendor.objects.filter(approval_status='approved').select_related('user')
                       .prefetch_related('service_categories').order_by('name')[:MAX_ROWS * 4])
        for vendor in vendor_rows:
            offers = ', '.join(c.code for c in vendor.service_categories.all()) or 'no service category yet'
            login = f" | login {vendor.user.contact_number}" if vendor.user_id else ''
            ws.append(['Vendor code', vendor.vendor_code, f"{vendor.name}{login} | offers: {offers}"])
    elif kind == 'vendors':
        for value, label in Vendor.CATEGORY_CHOICES:
            ws.append(['Category', value, label])
        for cat in ServiceCategory.objects.catalog().filter(active=True).order_by('display_order', 'name'):
            ws.append(['Service categories', cat.code, cat.name])
        ws.append(['GST registered', 'yes / no', ''])
    else:
        for value, label in CustomerProfile.GENDER_CHOICES:
            ws.append(['Gender', value, label])
        for branch in Branch.objects.filter(active=True).order_by('name'):
            ws.append(['Branch code', branch.code, branch.name])
    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    for letter, width in (('A', 22), ('B', 28), ('C', 40)):
        ws.column_dimensions[letter].width = width


def build_template(kind, filled=False):
    """Return the .xlsx bytes. `filled=True` includes sample rows for reference."""
    spec = _kind(kind)
    wb = Workbook()
    ws = wb.active
    ws.title = spec['label']
    ws.append([header for _, header, _, _ in spec['columns']])
    for idx, (_, _, required, _) in enumerate(spec['columns'], start=1):
        cell = ws.cell(row=1, column=idx)
        cell.font = HEADER_FONT
        cell.fill = REQUIRED_FILL if required else HEADER_FILL
        cell.alignment = Alignment(vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(idx)].width = max(16, len(cell.value) + 4)
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = 'A2'
    if filled:
        samples = spec['samples']() if callable(spec['samples']) else spec['samples']
        for sample in samples:
            ws.append([sample.get(key, '') for key, _, _, _ in spec['columns']])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.number_format = '@'

    guide = wb.create_sheet('How to fill')
    guide.append(['Column', 'Required', 'What to enter'])
    for _, header, required, hint in spec['columns']:
        guide.append([header, 'Yes' if required else 'No', hint])
    guide.append([])
    guide.append(['Steps'])
    for number, line in enumerate(GUIDES[kind]['steps'], start=1):
        guide.append([f"{number}. {line}"])
    guide.append([])
    guide.append(['Rules'])
    for line in (
        f"Add up to {MAX_ROWS} rows on the first sheet. Do not change the header names or their order.",
        "Orange headers are required. Keep every cell as text, especially mobile numbers and pincodes.",
        "Delete the sample rows before uploading your own data.",
        "Run 'Check file' first. Nothing is saved until you choose 'Import'.",
        *GUIDES[kind]['tips'],
    ):
        guide.append([line])
    for cell in guide[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    for letter, width in (('A', 28), ('B', 10), ('C', 70)):
        guide.column_dimensions[letter].width = width

    _allowed_values(wb.create_sheet('Allowed values'), kind)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _cell(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _read_rows(kind, uploaded):
    spec = _kind(kind)
    if not uploaded:
        raise ServiceError("Please choose an Excel file to upload.")
    if not str(uploaded.name).lower().endswith('.xlsx'):
        raise ServiceError("Upload an .xlsx file. Download the template to get the right format.")
    if uploaded.size > MAX_BYTES:
        raise ServiceError("The file is larger than 5 MB.")
    try:
        wb = load_workbook(uploaded, read_only=True, data_only=True)
    except Exception:
        raise ServiceError("This file could not be read. Download the template and paste your data into it.")
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ServiceError("The file is empty.")
    expected = [header.strip().lower() for _, header, _, _ in spec['columns']]
    found = [_cell(v).lower() for v in rows[0][:len(expected)]]
    if found != expected:
        wrong = next((i for i, want in enumerate(expected) if i >= len(found) or found[i] != want), 0)
        got = _cell(rows[0][wrong]) if wrong < len(rows[0]) else ''
        raise ServiceError(
            f"Column {get_column_letter(wrong + 1)} should be headed \"{spec['columns'][wrong][1]}\" but is \"{got or 'empty'}\". "
            f"Make sure you chose the right tab above and use the {spec['label'].lower()} template. "
            "Download it again if the headings were changed.")
    keys = [key for key, _, _, _ in spec['columns']]
    data = []
    for number, row in enumerate(rows[1:], start=2):
        values = {key: _cell(row[i]) if i < len(row) else '' for i, key in enumerate(keys)}
        if any(values.values()):
            data.append((number, values))
    if not data:
        raise ServiceError("No data rows found below the headings.")
    if len(data) > MAX_ROWS:
        raise ServiceError(f"Please upload at most {MAX_ROWS} rows at a time.")
    return data


def _vendor_payload(row):
    data = {k: v for k, v in row.items() if k not in ('service_categories', 'gst_registered')}
    data['gst_registered'] = row['gst_registered'].lower() in ('yes', 'y', 'true', '1')
    codes = [c.strip().lower() for c in row['service_categories'].split(',') if c.strip()]
    if codes:
        found = {c.code: c.id for c in ServiceCategory.objects.catalog().filter(code__in=codes)}
        missing = [c for c in codes if c not in found]
        if missing:
            raise ServiceError(f"Unknown service category: {', '.join(missing)}.")
        data['service_category_ids'] = list(found.values())
    if data['category'] not in dict(Vendor.CATEGORY_CHOICES):
        raise ServiceError("Category must be one of: " + ', '.join(dict(Vendor.CATEGORY_CHOICES)) + '.')
    if data['login_mobile']:
        data['login_mobile'] = common.clean_mobile(data['login_mobile'])
    return data


def _customer_payload(row):
    data = dict(row)
    code = data.pop('branch_code', '')
    if code:
        branch = Branch.objects.filter(code__iexact=code).first()
        if not branch:
            raise ServiceError(f"Unknown branch code {code}.")
        data['branch'] = branch.pk
    gender = data.get('gender', '').lower()
    if gender and gender not in dict(CustomerProfile.GENDER_CHOICES):
        raise ServiceError("Gender must be male, female or other.")
    data['gender'] = gender
    return data


def _yes_no(value, label):
    text = (value or '').strip().lower()
    if text in ('', 'no', 'n', 'false', '0'):
        return False
    if text in ('yes', 'y', 'true', '1'):
        return True
    raise ServiceError(f"{label} must be yes or no.")


def _amount(value, label, required=False):
    text = (value or '').replace(',', '').strip()
    if not text:
        if required:
            raise ServiceError(f"{label} is required.")
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ServiceError(f"{label} must be a number, for example 450.")
    if number < 0:
        raise ServiceError(f"{label} must be a number, zero or more.")
    return number


def _whole_number(value, label):
    text = (value or '').strip()
    if not text:
        return None
    try:
        number = Decimal(text.replace(',', ''))
    except InvalidOperation:
        raise ServiceError(f"{label} must be a whole number, for example 6.")
    if number != number.to_integral_value() or number < 0:
        raise ServiceError(f"{label} must be a whole number, for example 6.")
    return int(number)


def _find_vendor(reference):
    reference = (reference or '').strip()
    vendor = Vendor.objects.filter(vendor_code__iexact=reference).first()
    if not vendor and re.sub(r'\D', '', reference)[-10:] and len(re.sub(r'\D', '', reference)) >= 10:
        vendor = Vendor.objects.filter(user__contact_number=re.sub(r'\D', '', reference)[-10:]).first()
    if not vendor:
        raise ServiceError(f'No vendor found for "{reference}".')
    return vendor


def _create_test(actor, row):
    """One row of the tests sheet, created through the same function as the console's Add test form."""
    vendor = _find_vendor(row['vendor'])
    if not row['name']:
        raise ServiceError("Test name is required.")

    category = ServiceCategory.objects.catalog().filter(code__iexact=row['service_category'], active=True).first()
    if not category:
        raise ServiceError(f'Unknown service category "{row["service_category"]}".')
    if not category.is_bookable:
        raise ServiceError(f"{category.name} is information only, so tests cannot be added to it.")
    if not vendor.service_categories.filter(pk=category.pk).exists():
        raise ServiceError(f"{vendor.name} does not offer {category.name}.")

    service_type = (row['service_type'] or 'test').strip().lower()
    if service_type not in dict(TEST_TYPES):
        raise ServiceError("Type must be one of: " + ', '.join(dict(TEST_TYPES)) + '.')

    group = None
    if row['test_category']:
        group = (TestCategory.objects.filter(name__iexact=row['test_category'].strip())
                 .filter(Q(service_category=category) | Q(service_category__isnull=True)).first())
        if not group:
            allowed = TestCategory.objects.filter(Q(service_category=category) | Q(service_category__isnull=True))
            names = ', '.join(allowed.values_list('name', flat=True)) or 'none set up yet'
            raise ServiceError(f'Unknown test group "{row["test_category"]}" for {category.name}. Allowed: {names}.')

    mrp = _amount(row['mrp'], 'MRP', required=True)
    vendor_price = _amount(row['vendor_price'], 'Vendor rate', required=True)
    gst = _amount(row['gst_percent'], 'GST %')
    if gst is not None and gst > 100:
        raise ServiceError("GST % must be between 0 and 100.")

    existing = VendorService.objects.filter(vendor=vendor)
    if row['code'] and existing.filter(code__iexact=row['code']).exists():
        raise ServiceError(f'Test code "{row["code"]}" already exists for this vendor.')
    if row['external_id'] and existing.filter(external_id=row['external_id']).exists():
        raise ServiceError(f'External ID "{row["external_id"]}" already exists for this vendor.')
    if not row['code'] and existing.filter(
            name__iexact=row['name'], service_category=category, service_type=service_type, parent__isnull=True).exists():
        raise ServiceError(f'"{row["name"]}" already exists for this vendor. Add a Test code if it is a different test.')

    data = {
        'vendor_id': vendor.id, 'name': row['name'], 'code': row['code'], 'description': row['description'],
        'preparation_instructions': row['preparation_instructions'], 'sample_type': row['sample_type'],
        'fasting_required': _yes_no(row['fasting_required'], 'Fasting required'),
        'home_collection_available': _yes_no(row['home_collection_available'], 'Home collection'),
        'report_tat_hours': _whole_number(row['report_tat_hours'], 'Report in (hours)'),
        'duration_minutes': _whole_number(row['duration_minutes'], 'Slot minutes') or 30,
        'mrp': mrp, 'vendor_price': vendor_price, 'price_includes_gst': False, 'service_type': service_type,
        'service_category_id': category.id, 'test_category_id': group.id if group else None,
    }
    if gst is not None:
        data['gst_percent'] = gst
    detail = vendors.create_service(actor, data)

    includes = [part.strip() for part in re.split(r'[;\n]', row['includes']) if part.strip()]
    VendorService.objects.filter(pk=detail['id']).update(
        includes=includes, external_id=row['external_id'], submitted_via=VendorService.SOURCE_BULK)
    return f"{row['name']} ({vendor.vendor_code})"


def _create_row(actor, kind, row):
    if kind == 'tests':
        return _create_test(actor, row)
    if kind == 'vendors':
        vendors.create(actor, _vendor_payload(row), source=Vendor.SOURCE_BULK)
        return row['name']
    detail = people.create_customer(actor, _customer_payload(row))
    CustomerProfile.objects.filter(user_id=detail['id']).update(registration_source=CustomerProfile.SOURCE_BULK)
    return f"{row['first_name']} {row['last_name']}".strip()


def run(actor, kind, uploaded, dry_run=True):
    """Validate or import every row. A bad row never blocks the good ones on a real import."""
    rows = _read_rows(kind, uploaded)
    results, created = [], 0
    with transaction.atomic():
        for number, row in rows:
            try:
                with transaction.atomic():
                    label = _create_row(actor, kind, row)
                created += 1
                results.append({'row': number, 'ok': True, 'label': label, 'message': 'Ready' if dry_run else 'Imported'})
            except ServiceError as ex:
                results.append({'row': number, 'ok': False, 'label': row.get('name') or row.get('first_name') or '',
                                'message': ex.message, 'fix': fix_hint(ex.message)})
        if dry_run:
            transaction.set_rollback(True)
    failed = len(rows) - created
    if not dry_run:
        common.log(actor, f'import.{kind}', 'Import', kind, f"{created} imported, {failed} skipped")
    return {'kind': kind, 'dry_run': dry_run, 'total': len(rows), 'ok': created, 'failed': failed, 'results': results}


def guide(kind):
    """Everything the import page shows under 'How to fill this file'."""
    spec = _kind(kind)
    return {
        'kind': kind, 'label': spec['label'], 'max_rows': MAX_ROWS,
        'steps': GUIDES[kind]['steps'], 'tips': GUIDES[kind]['tips'],
        'columns': [{'header': header, 'required': required, 'hint': hint} for _, header, required, hint in spec['columns']],
    }
