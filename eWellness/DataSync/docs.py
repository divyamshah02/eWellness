"""Content for the public API documentation page (/developers/api/).

Field tables and request bodies are generated from `schemas`, so they always match what the API
validates. Code samples (curl and Python) are generated from the same request definitions.
"""
import json
import textwrap
from pprint import pformat
from urllib.parse import urlencode

from DataSync import schemas

API_VERSION = 'v1'
REQUEST_ID = '3f9c2a7e1b4d4c0e8a51d2f6b7c90e11'
SERVICE_BASE = '/api/v1'


def _pick(fields, names):
    wanted = set(names)
    return {f.name: f.example for f in fields if f.required or f.name in wanted}


VENDOR_EXAMPLE = _pick(schemas.VENDOR_FIELDS, (
    'legal_name', 'description', 'email', 'contact_number', 'contact_person_name', 'contact_person_phone', 'pincode',
    'state', 'latitude', 'longitude', 'gst_number', 'pan_number', 'bank_account_name', 'bank_name',
    'bank_account_number', 'bank_ifsc'))
SERVICE_EXAMPLE = _pick(schemas.SERVICE_FIELDS, (
    'service_category', 'test_category', 'code', 'description', 'sample_type', 'fasting_required', 'report_tat_hours',
    'home_collection_available', 'gst_percent', 'preparation_instructions'))

SECOND_VENDOR = {
    'external_id': 'RF-002', 'name': 'Riverfront Dental Care', 'category': 'dental_clinic', 'service_categories': ['dental-checkup'],
    'address_line1': '4 Satellite Road', 'city': 'Ahmedabad', 'gst_registered': False,
}
SECOND_SERVICE = {'external_id': 'LIP-001', 'name': 'Lipid Profile', 'mrp': '800.00', 'vendor_price': '560.00', 'sample_type': 'Blood',
                  'fasting_required': True}


def _success(data, meta=None):
    body = {'success': True, 'request_id': REQUEST_ID, 'data': data}
    if meta:
        body['meta'] = meta
    return body


def _failure(code, message, details=None):
    error = {'code': code, 'message': message}
    if details is not None:
        error['details'] = details
    return {'success': False, 'request_id': REQUEST_ID, 'error': error}


VENDOR_RESULT_OK = {'index': 0, 'external_id': 'RF-001', 'status': 'created', 'approval': 'pending_approval'}
VENDOR_RESULT_BAD = {
    'index': 1, 'external_id': 'RF-002', 'status': 'rejected', 'approval': None,
    'errors': [{'field': 'gst_number', 'code': 'required', 'message': 'Required when gst_registered is true.'}],
}
PUSH_VENDORS_RESPONSE = _success({
    'batch': {'reference': 'SYN-261103-K7M2QP', 'status': 'pending_review', 'review_required': True},
    'summary': {'received': 2, 'created': 1, 'updated': 0, 'unchanged': 0, 'rejected': 1, 'awaiting_approval': 1},
    'results': [VENDOR_RESULT_OK, VENDOR_RESULT_BAD],
})
PUSH_SERVICES_RESPONSE = _success({
    'batch': {'reference': 'SYN-261103-R4T8WX', 'status': 'pending_review', 'review_required': True},
    'summary': {'received': 2, 'created': 1, 'updated': 1, 'unchanged': 0, 'rejected': 0, 'awaiting_approval': 2},
    'results': [
        {'index': 0, 'external_id': 'CBC-001', 'status': 'created', 'approval': 'pending_approval'},
        {'index': 1, 'external_id': 'LIP-001', 'status': 'updated', 'approval': 'changes_pending_approval'},
    ],
})
REJECTED_RESPONSE = _failure('validation_failed', 'Every row was rejected. See details.results.', {
    'batch': {'reference': 'SYN-261103-Q2N5ZB', 'status': 'failed', 'review_required': False},
    'summary': {'received': 1, 'created': 0, 'updated': 0, 'unchanged': 0, 'rejected': 1, 'awaiting_approval': 0},
    'results': [{'index': 0, 'external_id': 'CBC-001', 'status': 'rejected', 'approval': None, 'errors': [
        {'field': 'vendor_price', 'code': 'exceeds_mrp', 'message': 'The vendor price cannot be higher than the MRP.'}]}],
})

VENDOR_JSON = {
    'external_id': 'RF-001', 'reference': 'EWV-261103-A6TPH', 'name': 'Riverfront Health Labs', 'category': 'diagnostic_centre',
    'city': 'Ahmedabad', 'status': 'pending', 'rejection_reason': None, 'active': True, 'service_categories': ['dc-test'],
    'created_at': '2026-11-03T14:35:59+05:30', 'updated_at': '2026-11-03T14:35:59+05:30', 'approved_at': None,
}
SERVICE_JSON = {
    'external_id': 'CBC-001', 'name': 'Complete Blood Count (CBC)', 'service_type': 'test', 'code': 'HEM-001',
    'service_category': 'dc-test', 'test_category': 'blood-tests', 'mrp': '500.00', 'vendor_price': '350.00',
    'gst_percent': '18.00', 'customer_total_incl_gst': '590.00', 'vendor_payable_incl_gst': '413.00', 'status': 'pending',
    'rejection_reason': None, 'live': False, 'active': True, 'pending_changes': None,
    'created_at': '2026-11-03T14:40:12+05:30', 'updated_at': '2026-11-03T14:40:12+05:30',
}
BATCH_JSON = {
    'reference': 'SYN-261103-K7M2QP', 'type': 'vendors', 'status': 'pending_review', 'review_required': True, 'received': 2,
    'created': 1, 'updated': 0, 'rejected': 1, 'awaiting_approval': 1, 'vendor_external_id': None,
    'created_at': '2026-11-03T14:35:59+05:30', 'reviewed_at': None, 'review_notes': None,
}
PAGE_META = {'page': 1, 'page_size': 25, 'total': 1, 'pages': 1}

PING_PARTNER = _success({
    'key': {'name': 'Acme Health production', 'type': 'partner', 'prefix': 'ewk_Ab3dEf9h', 'scopes': ['push_vendors', 'push_services'],
            'expires_at': None, 'rate_limit_per_minute': 60, 'ip_restricted': True},
    'approval': {'tests': 'manual', 'vendors': 'manual'},
    'server_time': '2026-11-03T14:30:00+05:30',
    'partner_name': 'Acme Health',
})

PARTNER = 'Third party key'
VENDOR_KEY = 'Vendor key'
BOTH = 'Third party or vendor key'


def _endpoint(**kw):
    kw.setdefault('query', [])
    kw.setdefault('body_fields', None)
    kw.setdefault('body_note', '')
    kw.setdefault('request', None)
    kw.setdefault('example_query', None)
    kw.setdefault('notes', [])
    kw.setdefault('scope', '')
    return kw


ENDPOINTS = [
    _endpoint(
        id='ping', method='GET', path='/api/v1/ping/', title='Check your key', key_type=BOTH,
        summary='Confirms your key works and shows what it may do: its type, scopes, rate limit and whether your uploads '
                'go live automatically or wait for approval. Call this first.',
        responses=[(200, 'Success', PING_PARTNER)]),
    _endpoint(
        id='reference', method='GET', path='/api/v1/reference/', title='Allowed values', key_type=BOTH,
        summary='Lists every code you may use: vendor categories, service type codes (for service_categories), test group '
                'slugs (for test_category), service types and the request limits.',
        responses=[(200, 'Success', _success({
            'vendor_categories': [{'value': 'diagnostic_centre', 'label': 'Diagnostic centre'}],
            'service_categories': [{'code': 'dc-test', 'name': 'Diagnostic Tests'}],
            'test_categories': [{'slug': 'blood-tests', 'name': 'Blood Tests'}],
            'service_types': [{'value': 'test', 'label': 'Test'}],
            'limits': {'max_vendors_per_request': schemas.MAX_VENDORS_PER_REQUEST,
                       'max_tests_per_request': schemas.MAX_SERVICES_PER_REQUEST, 'max_body_megabytes': 2, 'max_price': '1000000'},
            'default_gst_percent': '18.00'}))]),
    _endpoint(
        id='push-vendors', method='POST', path='/api/v1/vendors/', title='Create or update vendors', key_type=PARTNER,
        scope='push_vendors',
        summary=f'Send up to {schemas.MAX_VENDORS_PER_REQUEST} vendors in one request. Each vendor is matched on your own '
                '<code>external_id</code>: new ids are created, known ids are updated. Sending the same data twice is safe.',
        body_fields=schemas.VENDOR_FIELDS, body_note='Send the vendor objects inside a <code>vendors</code> array. Each object accepts these fields.',
        request={'vendors': [VENDOR_EXAMPLE, SECOND_VENDOR]},
        responses=[(200, 'Processed. Some rows may still be rejected, check each result.', PUSH_VENDORS_RESPONSE),
                   (422, 'Every row was rejected', REJECTED_RESPONSE)],
        notes=['A new vendor is <b>pending approval</b>. It is not visible to customers until E-Wellness staff approve it.',
               'After approval, identity and bank fields (marked <i>locked</i>) cannot be changed through the API. Other fields update immediately.',
               'You cannot create vendor logins. E-Wellness staff attach the login when they approve the vendor.',
               'Optional fields you leave out are left unchanged on an update. Required fields must be sent every time.',
               'If nothing changed (every row identical to what we hold), no upload is recorded: <code>batch.reference</code> is <code>null</code> and <code>batch.status</code> is <code>no_changes</code>.']),
    _endpoint(
        id='list-vendors', method='GET', path='/api/v1/vendors/', title='List your vendors', key_type=PARTNER, scope='push_vendors',
        summary='Returns the vendors you have pushed, with their approval status.',
        query=[{'name': 'status', 'type': 'string', 'required': False, 'description': 'pending, approved or rejected.'},
               {'name': 'page', 'type': 'integer', 'required': False, 'description': 'Page number, starting at 1.'},
               {'name': 'page_size', 'type': 'integer', 'required': False, 'description': 'Rows per page. Default 25, maximum 100.'}],
        example_query={'status': 'pending', 'page': 1},
        responses=[(200, 'Success', _success([VENDOR_JSON], PAGE_META))]),
    _endpoint(
        id='get-vendor', method='GET', path='/api/v1/vendors/RF-001/', title='Get one vendor', key_type=PARTNER, scope='push_vendors',
        summary='Returns one of your vendors by its external_id, with a count of its live tests and tests awaiting approval.',
        responses=[(200, 'Success', _success({**VENDOR_JSON, 'tests': {'live': 0, 'awaiting_approval': 1}})),
                   (404, 'Not found', _failure('vendor_not_found', 'No vendor with this external id was found for your account.'))]),
    _endpoint(
        id='push-services', method='POST', path='/api/v1/services/', title='Create or update tests', key_type=BOTH,
        scope='push_services',
        summary=f'Send up to {schemas.MAX_SERVICES_PER_REQUEST} tests for <b>one vendor</b> per request. Each test is matched on your '
                '<code>external_id</code>: new ids are created, known ids are updated.',
        body_fields=schemas.SERVICE_FIELDS,
        body_note='Third party keys also send <code>vendor_external_id</code> at the top level. Vendor keys must not send it, because a vendor key is already tied to one vendor. Put the tests in a <code>services</code> array.',
        request={'vendor_external_id': 'RF-001', 'services': [SERVICE_EXAMPLE, SECOND_SERVICE]},
        responses=[(200, 'Processed. Some rows may still be rejected, check each result.', PUSH_SERVICES_RESPONSE),
                   (404, 'Unknown vendor', _failure('vendor_not_found', 'No vendor with this external id was found for your account.'))],
        notes=['<b>Pricing:</b> <code>mrp</code> is what the customer pays before GST. <code>vendor_price</code> is what E-Wellness pays you before GST. '
               'With mrp 500, vendor_price 350 and 18% GST, the customer pays 590 and the vendor payable is 413 (if the vendor is GST registered).',
               'A new test is <b>pending approval</b>. Changing the <code>name</code>, <code>mrp</code>, <code>vendor_price</code> or <code>gst_percent</code> of a live test is held until staff approve it. The live price never changes silently.',
               'Descriptions, preparation notes, report time and similar details update immediately.',
               'To stop selling a test, send it again with <code>"active": false</code>. This takes effect immediately.']),
    _endpoint(
        id='list-services', method='GET', path='/api/v1/services/', title='List tests', key_type=BOTH, scope='push_services',
        summary='Returns the tests of one vendor with their pricing, approval status and any price change waiting for approval.',
        query=[{'name': 'vendor_external_id', 'type': 'string', 'required': False,
                'description': 'Required for third party keys. Not used by vendor keys.'},
               {'name': 'status', 'type': 'string', 'required': False, 'description': 'pending, approved or rejected.'},
               {'name': 'page', 'type': 'integer', 'required': False, 'description': 'Page number, starting at 1.'},
               {'name': 'page_size', 'type': 'integer', 'required': False, 'description': 'Rows per page. Default 25, maximum 100.'}],
        example_query={'vendor_external_id': 'RF-001', 'status': 'pending'},
        responses=[(200, 'Success', _success([SERVICE_JSON], PAGE_META))]),
    _endpoint(
        id='list-batches', method='GET', path='/api/v1/batches/', title='List your uploads', key_type=BOTH,
        summary='Every push you make is recorded as an upload with a reference. This lists them, newest first.',
        query=[{'name': 'page', 'type': 'integer', 'required': False, 'description': 'Page number, starting at 1.'},
               {'name': 'page_size', 'type': 'integer', 'required': False, 'description': 'Rows per page. Default 25, maximum 100.'}],
        responses=[(200, 'Success', _success([BATCH_JSON], PAGE_META))]),
    _endpoint(
        id='get-batch', method='GET', path='/api/v1/batches/SYN-261103-K7M2QP/', title='Check an upload', key_type=BOTH,
        summary='Shows whether staff have reviewed an upload, and the current status of every record in it. '
                'Poll this (for example every few minutes) instead of re-sending the data.',
        responses=[(200, 'Success', _success({**BATCH_JSON, 'errors': ['Row 2 (RF-002): gst_number: Required when gst_registered is true.'],
                                              'items': [{'type': 'vendor', 'external_id': 'RF-001', 'action': 'created', 'status': 'pending'}]})),
                   (404, 'Not found', _failure('batch_not_found', 'No upload with this reference was found for your account.'))]),
]

ERRORS = [
    (400, 'https_required', 'The request was not made over HTTPS.', 'Use the https:// base URL.'),
    (400, 'invalid_json', 'The body is not valid JSON.', 'Send well formed JSON with Content-Type: application/json.'),
    (400, 'invalid_body', 'The body is not an object, or the vendors / services array is missing or empty.', 'Check the request shape in the endpoint example.'),
    (400, 'too_many_items', 'More rows than allowed in one request.', f'Split into chunks of at most {schemas.MAX_VENDORS_PER_REQUEST} vendors or {schemas.MAX_SERVICES_PER_REQUEST} tests.'),
    (400, 'unknown_field', 'An unexpected key at the top level of the body.', 'Remove it. Top level keys are listed per endpoint.'),
    (400, 'missing_vendor', 'A third party key pushed tests without vendor_external_id.', 'Add vendor_external_id.'),
    (400, 'unexpected_field', 'A vendor key sent vendor_external_id.', 'Remove it. A vendor key is tied to one vendor.'),
    (400, 'invalid_parameter', 'A query parameter has an invalid value.', 'Check the allowed values for status, page and page_size.'),
    (401, 'invalid_token', 'The key is missing, wrong, expired or revoked. The reason is deliberately not revealed.', 'Check the Authorization header, or ask E-Wellness for a new key.'),
    (403, 'ip_not_allowed', 'Your key is restricted to certain IP addresses and this is not one of them.', 'Call from an allowed IP, or ask E-Wellness to update the list.'),
    (403, 'wrong_key_type', 'This endpoint is not available to your type of key.', 'Vendor keys cannot manage vendors. Use the endpoints marked for your key type.'),
    (403, 'insufficient_scope', 'Your key does not have the scope this endpoint needs.', 'Ask E-Wellness to add the scope.'),
    (403, 'vendor_inactive', 'The vendor linked to your key is not active.', 'Contact E-Wellness support.'),
    (404, 'not_found', 'The path does not exist.', 'Check the URL, including the trailing slash.'),
    (404, 'vendor_not_found', 'No vendor with that external id belongs to your account.', 'Push the vendor first, or check the id.'),
    (404, 'batch_not_found', 'No upload with that reference belongs to your account.', 'Use the reference from a push response.'),
    (405, 'method_not_allowed', 'The HTTP method is not supported on this path.', 'See the endpoint list.'),
    (409, 'vendor_inactive', 'The vendor was deactivated by E-Wellness.', 'Contact E-Wellness support.'),
    (409, 'vendor_rejected', 'The vendor was rejected, so tests cannot be added.', 'Correct and re-send the vendor, then retry.'),
    (411, 'length_required', 'The request has no Content-Length header.', 'Send a normal (non chunked) JSON body.'),
    (413, 'payload_too_large', 'The body is larger than 2 MB.', 'Split the request.'),
    (415, 'unsupported_media_type', 'The Content-Type is not JSON.', 'Send Content-Type: application/json.'),
    (422, 'validation_failed', 'Every row in the request was rejected.', 'Read details.results for each row\'s errors.'),
    (429, 'rate_limited', 'You exceeded your per minute limit.', 'Wait for the number of seconds in the Retry-After header.'),
    (429, 'too_many_attempts', 'Too many failed key attempts from your IP.', 'Wait a minute, and check the key.'),
    (500, 'server_error', 'An unexpected error on our side.', 'Retry with backoff. If it persists, send us the request_id.'),
]

ROW_ERRORS = [
    ('required', 'A required field is missing or empty.'),
    ('unknown_field', 'The field is not accepted. Unknown fields are rejected, never ignored.'),
    ('invalid_type', 'Wrong JSON type, for example a string where a number or boolean is needed.'),
    ('invalid_format', 'The value is not in the expected format (GSTIN, PAN, IFSC, pincode, email, URL, phone, id).'),
    ('invalid_choice', 'The value is not one of the allowed options.'),
    ('invalid_characters', 'Contains HTML or control characters.'),
    ('too_long / too_short / too_many', 'Exceeds a length or count limit.'),
    ('too_small / too_large / too_precise', 'A number is outside its range or has too many decimal places.'),
    ('exceeds_mrp', 'vendor_price is higher than mrp.'),
    ('incomplete', 'latitude and longitude must be sent together.'),
    ('locked_field', 'The vendor is approved and this identity or bank field can no longer be changed through the API.'),
    ('unknown_service_category', 'A service type code in service_categories does not exist. See /api/v1/reference/.'),
    ('not_offered_by_vendor', 'The test uses a service type the vendor does not offer.'),
    ('unknown_test_category', 'The test_category slug does not exist. See /api/v1/reference/.'),
    ('duplicate_in_request', 'The same external_id appears more than once in one request.'),
    ('vendor_inactive', 'The vendor was deactivated by E-Wellness.'),
    ('conflict', 'Another request changed the record at the same moment. Send the row again.'),
    ('validation_error', 'A business rule failed. The message explains which.'),
]

RETRY_SNIPPET = '''import os
import time

import requests

BASE_URL = "{base}"
API_KEY = os.environ["EW_API_KEY"]


def push(path, payload, attempts=5):
    for attempt in range(attempts):
        response = requests.post(
            f"{{BASE_URL}}{{path}}",
            headers={{"Authorization": f"Bearer {{API_KEY}}"}},
            json=payload,
            timeout=30,
        )
        if response.status_code == 429:
            time.sleep(int(response.headers.get("Retry-After", "60")))
        elif response.status_code >= 500:
            time.sleep(2 ** attempt)
        else:
            return response  # 200 and 422 carry per-row results; 4xx need a fix, not a retry
    raise RuntimeError("Gave up after repeated failures")


response = push("/api/v1/vendors/", {{"vendors": [...]}})
body = response.json()
print(response.status_code, body["request_id"])
for row in (body.get("data") or body["error"]["details"])["results"]:
    if row["status"] == "rejected":
        print(row["external_id"], row["errors"])'''


# ------------------------------------------------------------------ code sample builders
def curl_example(ep, base):
    query = ep['example_query']
    url = f"{base}{ep['path']}" + (f"?{urlencode(query)}" if query else '')
    parts = [f'curl -sS{" -X " + ep["method"] if ep["method"] != "GET" else ""} "{url}"',
             '  -H "Authorization: Bearer $EW_API_KEY"']
    if ep['request'] is not None:
        body = json.dumps(ep['request'], indent=2).replace("'", "'\\''")
        parts += ['  -H "Content-Type: application/json"', f"  -d '{body}'"]
    return ' \\\n'.join(parts)


def python_example(ep, base):
    path = ep['path']
    lines = ['import os', '', 'import requests', '', f'BASE_URL = "{base}"',
             'API_KEY = os.environ["EW_API_KEY"]  # never hard code or commit your key', '',
             f'response = requests.{ep["method"].lower()}(', f'    f"{{BASE_URL}}{path}",',
             '    headers={"Authorization": f"Bearer {API_KEY}"},']
    if ep['example_query']:
        lines.append('    params=' + textwrap.indent(pformat(ep['example_query'], width=76, sort_dicts=False), '    ').lstrip() + ',')
    if ep['request'] is not None:
        lines.append('    json=' + textwrap.indent(pformat(ep['request'], width=76, sort_dicts=False), '    ').lstrip() + ',')
    lines += ['    timeout=30,', ')', 'print(response.status_code)', 'print(response.json())']
    return '\n'.join(lines)


def _json(value):
    return json.dumps(value, indent=2)


def build_context(base_url):
    base_url = base_url.rstrip('/')
    endpoints = []
    for ep in ENDPOINTS:
        item = dict(ep)
        item['fields'] = schemas.describe(ep['body_fields']) if ep['body_fields'] else None
        item['curl'] = curl_example(ep, base_url)
        item['python'] = python_example(ep, base_url)
        item['responses'] = [{'status': s, 'label': label, 'body': _json(body), 'ok': s < 300} for s, label, body in ep['responses']]
        item['request_body'] = _json(ep['request']) if ep['request'] is not None else ''
        endpoints.append(item)
    return {
        'base_url': base_url, 'version': API_VERSION, 'endpoints': endpoints, 'errors': ERRORS, 'row_errors': ROW_ERRORS,
        'error_example': _json(_failure('invalid_token', 'The API key is missing, invalid, expired or revoked.')),
        'success_example': _json(_success({'...': '...'})),
        'retry_snippet': RETRY_SNIPPET.format(base=base_url),
        'max_vendors': schemas.MAX_VENDORS_PER_REQUEST, 'max_services': schemas.MAX_SERVICES_PER_REQUEST,
        'vendor_fields': schemas.describe(schemas.VENDOR_FIELDS), 'service_fields': schemas.describe(schemas.SERVICE_FIELDS),
        'quickstart_curl': f'export EW_API_KEY="ewk_your_key_here"\ncurl -sS "{base_url}/api/v1/ping/" \\\n  -H "Authorization: Bearer $EW_API_KEY"',
        'quickstart_python': (f'import os\n\nimport requests\n\nresponse = requests.get(\n    "{base_url}/api/v1/ping/",\n'
                              '    headers={"Authorization": f"Bearer {os.environ[\'EW_API_KEY\']}"},\n    timeout=30,\n)\nprint(response.json())'),
    }
