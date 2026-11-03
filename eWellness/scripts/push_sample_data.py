#!/usr/bin/env python3
"""E-Wellness sample data push.

Pushes realistic vendors and tests through the public API so you can see the whole flow working.
It needs no extra packages (Python 3.8 or newer) and no other files.

HOW TO USE
  1. Set TOKEN and BASE_URL below (or export EW_API_KEY and EW_BASE_URL).
  2. Run:  python push_sample_data.py

  Third party key : pushes 5 vendors, then the tests of each vendor.
  Vendor key      : pushes tests for the vendor your key belongs to.

Running it again is safe. Records are matched on their external_id, so nothing is duplicated.
Everything goes through normal staff approval, so a reviewer can reject the test data afterwards.

OPTIONS
  --dry-run        show what would be sent without calling the API
  --only vendors   push only vendors (third party keys)
  --only services  push only tests
  --prefix ACME    start every external_id with ACME- instead of DEMO- (use a new prefix for a fresh set)
  --verbose        print every response body
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# ----------------------------------------------------------------------------------------------
# EDIT THESE TWO LINES
TOKEN = "ewk_Iy1vqkyQy2p95xAKOutUew9MfPZZySNsPvE4XFT4x5g"      # your API key, it starts with ewk_
BASE_URL = "http://127.0.0.1:8000"   # for example https://api.your-company.example   (no trailing slash needed)
# ----------------------------------------------------------------------------------------------

TIMEOUT_SECONDS = 30
MAX_ATTEMPTS = 5
LOCAL_HOSTS = ('localhost', '127.0.0.1', '[::1]')


# ============================================================================== sample data
def _vendor(slug, name, category, service_categories, city, state, pincode, lat, lng, address, gstin, phone, person, bank, ifsc):
    registered = bool(gstin)
    data = {
        'name': name, 'category': category, 'service_categories': service_categories,
        'description': f'{name}, serving {city} and nearby areas.',
        'email': f'care@{slug}.example', 'contact_number': phone, 'contact_person_name': person,
        'contact_person_phone': phone, 'address_line1': address, 'city': city, 'state': state, 'pincode': pincode,
        'latitude': lat, 'longitude': lng, 'gst_registered': registered,
        'bank_account_name': name, 'bank_name': bank, 'bank_account_number': '5020' + phone[-8:] + '01', 'bank_ifsc': ifsc,
    }
    if registered:
        data['gst_number'] = gstin
        data['pan_number'] = gstin[2:12]
    return data


VENDORS = [
    ('LAKEVIEW', _vendor('lakeviewdiagnostics', 'Lakeview Diagnostics and Imaging', 'diagnostic_centre', ['dc-test'], 'Ahmedabad',
                         'Gujarat', '380009', 23.0395, 72.5660, '12 Ashram Road, Navrangpura', '24AABCL4521F1Z7', '9825011101',
                         'Meera Shah', 'HDFC Bank', 'HDFC0000123')),
    ('SUNRISE', _vendor('sunrisepathology', 'Sunrise Pathology Labs', 'diagnostic_centre', ['dc-test'], 'Surat',
                        'Gujarat', '395007', 21.1702, 72.8311, '45 Ring Road, Athwa', '24AAECS7788M1Z3', '9825011102',
                        'Kunal Desai', 'ICICI Bank', 'ICIC0000456')),
    ('BRIGHTSMILE', _vendor('brightsmiledental', 'Bright Smile Dental Studio', 'dental_clinic', ['dental-checkup'], 'Vadodara',
                            'Gujarat', '390007', 22.3072, 73.1812, '8 Alkapuri Society Road', '', '9825011103',
                            'Dr. Nirav Patel', 'Axis Bank', 'UTIB0000789')),
    ('CLEARVIEW', _vendor('clearvieweye', 'ClearView Eye Hospital', 'eye_care_centre', ['eye-checkup'], 'Rajkot',
                          'Gujarat', '360001', 22.3039, 70.8022, '22 Kalawad Road', '24AAHCC3345Q1Z6', '9825011104',
                          'Dr. Hetal Joshi', 'State Bank of India', 'SBIN0001234')),
    ('CITYCARE', _vendor('citycareclinic', 'CityCare Multispeciality Clinic', 'clinic', ['opd', 'dc-test'], 'Gandhinagar',
                         'Gujarat', '382010', 23.2156, 72.6369, 'Plot 14, Sector 11', '24AAGCC9012P1Z8', '9825011105',
                         'Rahul Mehta', 'Kotak Mahindra Bank', 'KKBK0000321')),
]

# (code, name, type, mrp, vendor_price, sample, fasting, report_hours, home_collection, description)
CATALOGUE = {
    'dc-test': [
        ('CBC', 'Complete Blood Count (CBC)', 'test', '300', '210', 'Blood', False, 6, True, 'Red cells, white cells, platelets and haemoglobin.'),
        ('FBS', 'Fasting Blood Sugar', 'test', '100', '70', 'Blood', True, 4, True, 'Blood glucose after an overnight fast.'),
        ('LIPID', 'Lipid Profile', 'test', '500', '350', 'Blood', True, 8, True, 'Total cholesterol, HDL, LDL and triglycerides.'),
        ('THYROID', 'Thyroid Profile (T3, T4, TSH)', 'test', '500', '350', 'Blood', False, 12, True, 'Screens thyroid function.'),
        ('LFT', 'Liver Function Test', 'test', '600', '420', 'Blood', False, 8, True, 'Bilirubin, SGOT, SGPT and proteins.'),
        ('KFT', 'Kidney Function Test', 'test', '600', '420', 'Blood', False, 8, True, 'Creatinine, urea and uric acid.'),
        ('VITD', 'Vitamin D (25 Hydroxy)', 'test', '800', '560', 'Blood', False, 24, True, 'Checks vitamin D level.'),
        ('URINE', 'Urine Routine and Microscopy', 'test', '150', '105', 'Urine', False, 4, True, 'Physical, chemical and microscopic urine exam.'),
        ('ECG', 'ECG (12 lead)', 'test', '250', '175', '', False, 1, False, 'Resting electrocardiogram.'),
        ('HEALTH1', 'Full Body Health Checkup', 'package', '1500', '1050', 'Blood, Urine', True, 24, True,
         'Blood count, sugar, lipid, liver, kidney, thyroid and urine tests.'),
    ],
    'dental-checkup': [
        ('DENT1', 'Dental Check-up and Consultation', 'checkup', '300', '210', '', False, None, False, 'Complete oral examination.'),
        ('DENT2', 'Scaling and Polishing', 'test', '1000', '700', '', False, None, False, 'Removes plaque and tartar.'),
        ('DENT3', 'Dental X-ray (IOPA)', 'test', '200', '140', '', False, None, False, 'Single tooth digital X-ray.'),
        ('DENT4', 'Fluoride Application', 'test', '500', '350', '', False, None, False, 'Strengthens enamel.'),
    ],
    'eye-checkup': [
        ('EYE1', 'Comprehensive Eye Examination', 'checkup', '500', '350', '', False, None, False, 'Vision, pressure and eye health check.'),
        ('EYE2', 'Retina Screening', 'test', '1000', '700', '', False, None, False, 'Dilated retina examination.'),
        ('EYE3', 'Glaucoma Test', 'test', '750', '525', '', False, None, False, 'Eye pressure and optic nerve assessment.'),
        ('EYE4', 'Refraction and Spectacle Prescription', 'test', '200', '140', '', False, None, False, 'Accurate power measurement.'),
    ],
    'opd': [
        ('OPD1', 'General Physician Consultation', 'consultation', '500', '350', '', False, None, False, 'Consultation with a general physician.'),
        ('OPD2', 'Follow-up Consultation', 'consultation', '300', '210', '', False, None, False, 'Follow-up within 7 days of the first visit.'),
    ],
}


def service_rows(prefix, categories):
    rows = []
    for category in categories:
        for code, name, kind, mrp, vendor_price, sample, fasting, hours, home, description in CATALOGUE.get(category, []):
            row = {'external_id': f'{prefix}-{code}', 'name': name, 'service_type': kind, 'code': code,
                   'service_category': category, 'description': description, 'mrp': mrp, 'vendor_price': vendor_price,
                   'fasting_required': fasting, 'home_collection_available': home}
            if sample:
                row['sample_type'] = sample
            if hours is not None:
                row['report_tat_hours'] = hours
            rows.append(row)
    return rows


# ============================================================================== http
class Redirected(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    def __init__(self, base_url, token, verbose=False):
        self.base, self.token, self.verbose = base_url.rstrip('/'), token, verbose
        self.opener = urllib.request.build_opener(_NoRedirect)

    def call(self, method, path, body=None, query=None):
        url = self.base + path + (('?' + urllib.parse.urlencode(query)) if query else '')
        data = json.dumps(body).encode('utf-8') if body is not None else None
        headers = {'Authorization': 'Bearer ' + self.token, 'Accept': 'application/json', 'User-Agent': 'ew-sample-push/1.0'}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        for attempt in range(MAX_ATTEMPTS):
            request = urllib.request.Request(url, data=data, method=method, headers=headers)
            try:
                with self.opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                    status, raw, response_headers = response.status, response.read(), response.headers
            except urllib.error.HTTPError as error:
                status, raw, response_headers = error.code, error.read(), error.headers
            except (urllib.error.URLError, TimeoutError) as error:
                if attempt == MAX_ATTEMPTS - 1:
                    raise SystemExit(f'Could not reach {self.base}: {getattr(error, "reason", error)}')
                time.sleep(2 ** attempt)
                continue
            if 300 <= status < 400:
                raise Redirected(f'The server redirected to {response_headers.get("Location")}. '
                                 'Set BASE_URL to the final https address and run again.')
            if status == 429:
                wait = int(response_headers.get('Retry-After', '60'))
                print(f'  Rate limited. Waiting {wait}s...')
                time.sleep(wait)
                continue
            if status >= 500 and attempt < MAX_ATTEMPTS - 1:
                time.sleep(2 ** attempt)
                continue
            try:
                payload = json.loads(raw.decode('utf-8')) if raw else {}
            except ValueError:
                payload = {'raw': raw[:300].decode('utf-8', 'replace')}
            if self.verbose:
                print(json.dumps(payload, indent=2))
            return status, payload
        raise SystemExit('Gave up after repeated failures.')


# ============================================================================== output
def say(text=''):
    print(text)


def show_results(title, data):
    summary = data['summary']
    batch = data['batch']
    upload = f"Upload {batch['reference']} ({batch['status']})." if batch['reference'] else 'Nothing to review, no changes.'
    say(f"  {title}: {summary['created']} created, {summary['updated']} updated, {summary['unchanged']} unchanged, "
        f"{summary['rejected']} rejected. {upload}")
    for row in data['results']:
        if row['status'] == 'rejected':
            for error in row['errors']:
                field = (error.get('field') or 'row') + ': '
                say(f"      REJECTED {row['external_id']}  {field}{error['message']}")
    return summary['rejected']


def run_push(client, path, body, title):
    status, payload = client.call('POST', path, body)
    if status == 200:
        return show_results(title, payload['data']), payload['data']
    if status == 422:
        return show_results(title, payload['error']['details']), payload['error']['details']
    error = payload.get('error') or payload
    raise SystemExit(f"  {title} failed ({status}): {error.get('code', '')} {error.get('message', error)}  "
                     f"[request {payload.get('request_id', '-')}]")


# ============================================================================== main
def check_config(token, base_url):
    if not token or not base_url:
        raise SystemExit('Set TOKEN and BASE_URL at the top of this file (or export EW_API_KEY and EW_BASE_URL).')
    if not token.startswith('ewk_'):
        raise SystemExit('TOKEN does not look like an E-Wellness API key. Keys start with ewk_.')
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise SystemExit('BASE_URL must start with https://, for example https://api.your-company.example')
    if parsed.scheme == 'http' and parsed.hostname not in LOCAL_HOSTS:
        raise SystemExit('Refusing to send your key over plain http. Use an https:// BASE_URL.')


def main():
    parser = argparse.ArgumentParser(description='Push sample vendors and tests to the E-Wellness API.')
    parser.add_argument('--dry-run', action='store_true', help='print what would be sent without calling the API')
    parser.add_argument('--only', choices=('vendors', 'services'), help='push only one kind of data')
    parser.add_argument('--prefix', default='DEMO', help='external_id prefix (default DEMO)')
    parser.add_argument('--verbose', action='store_true', help='print every response body')
    args = parser.parse_args()

    token = TOKEN or os.environ.get('EW_API_KEY', '')
    base_url = BASE_URL or os.environ.get('EW_BASE_URL', '')
    prefix = args.prefix.strip().strip('-') or 'DEMO'

    if args.dry_run:
        say('DRY RUN. Nothing is sent.')
        for key, vendor in VENDORS:
            say(f"  vendor {prefix}-{key}: {vendor['name']}  ({len(service_rows(prefix + '-' + key, vendor['service_categories']))} tests)")
        return 0

    check_config(token, base_url)
    client = Client(base_url, token, args.verbose)
    rejected = 0

    say(f'Checking your key against {client.base} ...')
    status, payload = client.call('GET', '/api/v1/ping/')
    if status != 200:
        error = payload.get('error') or {}
        raise SystemExit(f"  The API refused the key ({status}): {error.get('code', '')} {error.get('message', payload)}")
    info = payload['data']
    key = info['key']
    approval = ', '.join(f'{k}: {v}' for k, v in info['approval'].items())
    say(f"  OK. {key['type']} key '{key['name']}', scopes {', '.join(key['scopes'])}. Approval is {approval}.")

    status, payload = client.call('GET', '/api/v1/reference/')
    known = {c['code'] for c in payload['data']['service_categories']} if status == 200 else set()

    if key['type'] == 'partner':
        usable = [(k, v) for k, v in VENDORS if not known or set(v['service_categories']) <= known]
        for k, v in VENDORS:
            if (k, v) not in usable:
                say(f"  Skipping {v['name']}: your platform does not have the service types {v['service_categories']}.")
        accepted = []
        if args.only != 'services':
            say('\nPushing vendors ...')
            body = {'vendors': [{'external_id': f'{prefix}-{k}', **v} for k, v in usable]}
            count, data = run_push(client, '/api/v1/vendors/', body, 'Vendors')
            rejected += count
            rejected_ids = {r['external_id'] for r in data['results'] if r['status'] == 'rejected'}
            accepted = [(k, v) for k, v in usable if f'{prefix}-{k}' not in rejected_ids]
        else:
            accepted = usable
        if args.only != 'vendors':
            say('\nPushing tests ...')
            for k, v in accepted:
                rows = service_rows(f'{prefix}-{k}', v['service_categories'])
                count, _ = run_push(client, '/api/v1/services/', {'vendor_external_id': f'{prefix}-{k}', 'services': rows},
                                    f"Tests for {v['name']}")
                rejected += count
    else:
        if args.only == 'vendors':
            raise SystemExit('A vendor key cannot push vendors. Use --only services or no option.')
        vendor = info['vendor']
        say(f"\nPushing tests for {vendor['name']} ...")
        categories = [c for c in vendor['service_categories'] if c in CATALOGUE]
        if not categories:
            raise SystemExit(f"  Your vendor offers {vendor['service_categories'] or 'no service types'}. "
                             f"This script has sample tests for: {', '.join(CATALOGUE)}.")
        rows = service_rows(prefix, categories)
        count, _ = run_push(client, '/api/v1/services/', {'services': rows}, 'Tests')
        rejected += count

    say('\nDone.' + (f' {rejected} row(s) were rejected, see above.' if rejected else ''))
    say('Records wait in the E-Wellness console under Approvals unless your key is set to auto approve.')
    say('Track uploads with GET /api/v1/batches/ using the references printed above.')
    return 1 if rejected else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Redirected as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit('Interrupted.')
