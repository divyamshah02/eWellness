"""Bulk Excel import of vendors and customers for the staff console.

Each row is created through the same service functions the console forms use, so every
validation rule (mobile, GSTIN, PAN, IFSC, pincode ...) applies. A dry run validates the
whole file and rolls everything back, so staff can fix the sheet before the real import.
"""
import io
from datetime import date, datetime

from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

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

KINDS = {
    'vendors': {'label': 'Vendors', 'columns': VENDOR_COLUMNS, 'samples': VENDOR_SAMPLES},
    'customers': {'label': 'Customers', 'columns': CUSTOMER_COLUMNS, 'samples': CUSTOMER_SAMPLES},
}

HEADER_FILL = PatternFill('solid', fgColor='0F1B5C')
REQUIRED_FILL = PatternFill('solid', fgColor='C2410C')
HEADER_FONT = Font(bold=True, color='FFFFFF')


def _kind(kind):
    if kind not in KINDS:
        raise ServiceError("Choose what to import: vendors or customers.")
    return KINDS[kind]


def _allowed_values(ws, kind):
    ws.append(['Field', 'Allowed value', 'Meaning'])
    if kind == 'vendors':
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
        for sample in spec['samples']:
            ws.append([sample.get(key, '') for key, _, _, _ in spec['columns']])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.number_format = '@'

    guide = wb.create_sheet('How to fill')
    guide.append(['Column', 'Required', 'What to enter'])
    for _, header, required, hint in spec['columns']:
        guide.append([header, 'Yes' if required else 'No', hint])
    guide.append([])
    guide.append(['Rules'])
    for line in (
        f"Add up to {MAX_ROWS} rows on the first sheet. Do not change the header names or their order.",
        "Orange headers are required. Keep every cell as text, especially mobile numbers and pincodes.",
        "Delete the sample rows before uploading your own data.",
        "Run 'Check file' first. Nothing is saved until you choose 'Import'.",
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
        raise ServiceError("The column headings do not match the template. Please download the template again.")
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


def _create_row(actor, kind, row):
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
                                'message': ex.message})
        if dry_run:
            transaction.set_rollback(True)
    failed = len(rows) - created
    if not dry_run:
        common.log(actor, f'import.{kind}', 'Import', kind, f"{created} imported, {failed} skipped")
    return {'kind': kind, 'dry_run': dry_run, 'total': len(rows), 'ok': created, 'failed': failed, 'results': results}
