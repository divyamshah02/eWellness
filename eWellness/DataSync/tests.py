import importlib.util
import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from Catalog.models import TestCategory, VendorService
from Console.services import approvals
from Core.models import PlatformSetting, ServiceCategory
from DataSync import docs, schemas
from DataSync.models import APIAccessToken, APIRequestLog, DataSyncBatch
from UserDetail.models import User
from Vendor.models import Vendor

BASE = '/api/v1/'
VENDOR_ROW = {
    'external_id': 'RF-001', 'name': 'Riverfront Health Labs', 'category': 'diagnostic_centre',
    'service_categories': ['dc-test'], 'address_line1': '12 Ashram Road', 'city': 'Ahmedabad', 'pincode': '380009',
    'gst_registered': True, 'gst_number': '24AABCR5055K1Z5', 'pan_number': 'AABCR5055K',
    'bank_account_number': '50200012345678', 'bank_ifsc': 'HDFC0000123',
}
SERVICE_ROW = {'external_id': 'CBC-1', 'name': 'Complete Blood Count', 'mrp': '500.00', 'vendor_price': '350.00'}


@override_settings(EXTERNAL_API_REQUIRE_HTTPS=False)
class ApiTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = ServiceCategory.objects.create(code='dc-test', name='Diagnostic Tests')
        cls.dental = ServiceCategory.objects.create(code='dental-checkup', name='Dental Check-up')
        cls.group = TestCategory.objects.create(name='Blood Tests', slug='blood-tests')
        cls.staff = User.objects.create(contact_number='9000000001', role=User.ROLE_STAFF)
        PlatformSetting.get_solo()

    def setUp(self):
        cache.clear()
        self.client = Client()
        self.partner, self.partner_key = APIAccessToken.issue(
            kind='partner', name='Acme', partner_name='Acme Health', scopes=['push_vendors', 'push_services'])

    # ---------------------------------------------------------------- helpers
    def call(self, method, path, key=None, body=None, **extra):
        headers = {'HTTP_AUTHORIZATION': f'Bearer {key}'} if key else {}
        headers.update(extra)
        kwargs = {'content_type': 'application/json'} if body is not None else {}
        data = json.dumps(body) if body is not None else None
        return getattr(self.client, method)(BASE + path, data=data, **kwargs, **headers)

    def make_vendor(self, **kwargs):
        vendor = Vendor.objects.create(
            name=kwargs.pop('name', 'Own Lab'), category='diagnostic_centre', city='Surat', address_line1='1 Ring Road',
            approval_status='approved', gst_registered=True, **kwargs)
        vendor.service_categories.set([self.category])
        return vendor

    def vendor_key(self, vendor, **kwargs):
        return APIAccessToken.issue(kind='vendor', name='Vendor key', vendor=vendor, scopes=['push_services'], **kwargs)

    def push_vendors(self, rows, key=None):
        return self.call('post', 'vendors/', key or self.partner_key, {'vendors': rows})

    def approve_all(self, data_type=None):
        for batch in DataSyncBatch.objects.filter(status=DataSyncBatch.STATUS_PENDING):
            if data_type is None or batch.data_type == data_type:
                approvals.review_batch(self.staff, batch.id, True)


class AuthenticationTests(ApiTestCase):
    def test_missing_malformed_and_wrong_keys_get_the_same_401(self):
        bodies = []
        for headers in ({}, {'HTTP_AUTHORIZATION': 'Basic abc'}, {'HTTP_AUTHORIZATION': 'Bearer short'},
                        {'HTTP_AUTHORIZATION': 'Bearer ewk_' + 'x' * 40}):
            response = self.client.get(BASE + 'ping/', **headers)
            self.assertEqual(response.status_code, 401)
            self.assertIn('Bearer', response['WWW-Authenticate'])
            bodies.append(response.json()['error'])
        self.assertTrue(all(b == bodies[0] for b in bodies))
        self.assertEqual(bodies[0]['code'], 'invalid_token')

    def test_revoked_and_expired_keys_are_indistinguishable_from_wrong_keys(self):
        revoked, revoked_key = APIAccessToken.issue(kind='partner', name='r', partner_name='R', scopes=['push_vendors'])
        revoked.revoke(self.staff)
        expired, expired_key = APIAccessToken.issue(
            kind='partner', name='e', partner_name='E', scopes=['push_vendors'], expires_at=timezone.now() - timedelta(days=1))
        for key in (revoked_key, expired_key):
            response = self.call('get', 'ping/', key)
            self.assertEqual((response.status_code, response.json()['error']['code']), (401, 'invalid_token'))

    def test_key_in_the_query_string_is_ignored(self):
        response = self.client.get(BASE + f'ping/?token={self.partner_key}&api_key={self.partner_key}')
        self.assertEqual(response.status_code, 401)

    def test_every_response_has_request_id_and_is_not_cached(self):
        for response in (self.call('get', 'ping/', self.partner_key), self.call('get', 'ping/')):
            self.assertEqual(response['Cache-Control'], 'no-store')
            self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
            self.assertEqual(response['X-Request-ID'], response.json()['request_id'])

    def test_raw_key_is_never_stored_or_logged(self):
        self.call('get', 'ping/', self.partner_key)
        self.assertNotEqual(self.partner.token_hash, self.partner_key)
        self.assertEqual(len(self.partner.token_hash), 64)
        for log in APIRequestLog.objects.all():
            self.assertNotIn(self.partner_key, f'{log.path} {log.error}')

    def test_ip_allow_list_and_spoofed_forwarded_for(self):
        self.partner.allowed_ips = ['198.51.100.0/24']
        self.partner.save()
        ok = self.call('get', 'ping/', self.partner_key, REMOTE_ADDR='198.51.100.7')
        self.assertEqual(ok.status_code, 200)
        denied = self.call('get', 'ping/', self.partner_key, REMOTE_ADDR='203.0.113.9')
        self.assertEqual((denied.status_code, denied.json()['error']['code']), (403, 'ip_not_allowed'))
        spoofed = self.call('get', 'ping/', self.partner_key, REMOTE_ADDR='10.0.0.1',
                            HTTP_X_FORWARDED_FOR='198.51.100.5, 203.0.113.9')
        self.assertEqual(spoofed.status_code, 403)
        behind_proxy = self.call('get', 'ping/', self.partner_key, REMOTE_ADDR='10.0.0.1',
                                 HTTP_X_FORWARDED_FOR='203.0.113.50, 198.51.100.5')
        self.assertEqual(behind_proxy.status_code, 200)

    def test_per_key_rate_limit(self):
        self.partner.rate_limit_per_minute = 2
        self.partner.save()
        codes = [self.call('get', 'ping/', self.partner_key).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
        limited = self.call('get', 'ping/', self.partner_key)
        self.assertEqual(limited.json()['error']['code'], 'rate_limited')
        self.assertTrue(int(limited['Retry-After']) >= 1)
        self.assertEqual(limited['X-RateLimit-Remaining'], '0')

    def test_repeated_bad_keys_are_throttled_per_ip(self):
        codes = [self.client.get(BASE + 'ping/', HTTP_AUTHORIZATION='Bearer ewk_' + 'y' * 40).status_code for _ in range(32)]
        self.assertEqual(codes[0], 401)
        self.assertEqual(codes[-1], 429)
        self.assertEqual(self.call('get', 'ping/', self.partner_key).status_code, 429)

    def test_https_is_required_outside_local_development(self):
        with override_settings(EXTERNAL_API_REQUIRE_HTTPS=True):
            plain = self.call('get', 'ping/', self.partner_key)
            self.assertEqual((plain.status_code, plain.json()['error']['code']), (400, 'https_required'))
            secure = self.call('get', 'ping/', self.partner_key, secure=True)
            self.assertEqual(secure.status_code, 200)

    def test_wrong_key_type_and_missing_scope(self):
        vendor = self.make_vendor()
        _, key = self.vendor_key(vendor)
        wrong_type = self.call('get', 'vendors/', key)
        self.assertEqual((wrong_type.status_code, wrong_type.json()['error']['code']), (403, 'wrong_key_type'))
        _, narrow = APIAccessToken.issue(kind='partner', name='n', partner_name='Narrow', scopes=['push_services'])
        no_scope = self.call('get', 'vendors/', narrow)
        self.assertEqual((no_scope.status_code, no_scope.json()['error']['code']), (403, 'insufficient_scope'))

    def test_request_shape_errors(self):
        self.assertEqual(self.call('delete', 'vendors/', self.partner_key).json()['error']['code'], 'method_not_allowed')
        self.assertEqual(self.call('options', 'vendors/', self.partner_key).status_code, 405)
        bad_json = self.client.post(BASE + 'vendors/', data='{nope', content_type='application/json',
                                    HTTP_AUTHORIZATION=f'Bearer {self.partner_key}')
        self.assertEqual(bad_json.json()['error']['code'], 'invalid_json')
        form = self.client.post(BASE + 'vendors/', data={'a': 1}, HTTP_AUTHORIZATION=f'Bearer {self.partner_key}')
        self.assertEqual(form.status_code, 415)
        self.assertEqual(self.call('post', 'vendors/', self.partner_key, ['x']).json()['error']['code'], 'invalid_body')
        self.assertEqual(self.call('post', 'vendors/', self.partner_key, {'vendors': []}).json()['error']['code'], 'invalid_body')
        too_many = self.push_vendors([VENDOR_ROW] * (schemas.MAX_VENDORS_PER_REQUEST + 1))
        self.assertEqual(too_many.json()['error']['code'], 'too_many_items')
        with override_settings():
            huge = self.client.post(BASE + 'vendors/', data='{"vendors": []}', content_type='application/json',
                                    HTTP_AUTHORIZATION=f'Bearer {self.partner_key}', CONTENT_LENGTH=str(schemas.MAX_BODY_BYTES + 1))
            self.assertEqual(huge.status_code, 413)
        missing = self.call('get', 'nope/', self.partner_key)
        self.assertEqual((missing.status_code, missing.json()['error']['code']), (404, 'not_found'))


class VendorPushTests(ApiTestCase):
    def test_new_vendor_is_pending_and_queued_for_staff(self):
        response = self.push_vendors([VENDOR_ROW])
        self.assertEqual(response.status_code, 200)
        data = response.json()['data']
        self.assertEqual(data['results'][0]['status'], 'created')
        self.assertEqual(data['results'][0]['approval'], 'pending_approval')
        self.assertEqual(data['batch']['status'], 'pending_review')
        vendor = Vendor.objects.get(external_id='RF-001')
        self.assertEqual((vendor.approval_status, vendor.source, vendor.partner_name), ('pending', 'partner_api', 'Acme Health'))
        self.assertIsNone(vendor.user)
        self.assertEqual(list(vendor.service_categories.values_list('code', flat=True)), ['dc-test'])
        self.assertEqual(approvals.summary()['vendors'], 1)

    def test_resending_the_same_data_changes_nothing_and_records_no_batch(self):
        self.push_vendors([VENDOR_ROW])
        before = DataSyncBatch.objects.count()
        data = self.push_vendors([VENDOR_ROW]).json()['data']
        self.assertEqual(data['results'][0]['status'], 'unchanged')
        self.assertEqual((data['batch']['reference'], data['batch']['status']), (None, 'no_changes'))
        self.assertEqual(DataSyncBatch.objects.count(), before)

    def test_every_error_in_a_row_is_reported_and_good_rows_still_save(self):
        bad = {'external_id': 'BAD', 'name': 'x', 'foo': 1, 'gst_registered': True, 'pincode': '12', 'bank_ifsc': 'nope'}
        data = self.push_vendors([VENDOR_ROW, bad]).json()['data']
        self.assertEqual([r['status'] for r in data['results']], ['created', 'rejected'])
        codes = {(e['field'], e['code']) for e in data['results'][1]['errors']}
        self.assertTrue({('foo', 'unknown_field'), ('category', 'required'), ('pincode', 'invalid_format'),
                         ('bank_ifsc', 'invalid_format'), ('gst_number', 'required')} <= codes)
        self.assertTrue(Vendor.objects.filter(external_id='RF-001').exists())
        self.assertFalse(Vendor.objects.filter(external_id='BAD').exists())

    def test_all_rows_rejected_is_a_422_with_details(self):
        response = self.push_vendors([{'external_id': 'A'}])
        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertEqual(body['error']['code'], 'validation_failed')
        self.assertEqual(body['error']['details']['batch']['status'], 'failed')

    def test_duplicate_ids_in_one_request_and_unknown_service_type(self):
        rows = [VENDOR_ROW, dict(VENDOR_ROW), dict(VENDOR_ROW, external_id='RF-2', service_categories=['nope'])]
        results = self.push_vendors(rows).json()['data']['results']
        self.assertEqual(results[1]['errors'][0]['code'], 'duplicate_in_request')
        self.assertEqual(results[2]['errors'][0]['code'], 'unknown_service_category')

    def test_login_accounts_cannot_be_created_and_html_is_refused(self):
        results = self.push_vendors([dict(VENDOR_ROW, login_mobile='9999999999'),
                                     dict(VENDOR_ROW, external_id='X', name='<script>alert(1)</script>')]).json()
        errors = results['error']['details']['results']
        self.assertEqual(errors[0]['errors'][0]['code'], 'unknown_field')
        self.assertEqual(errors[1]['errors'][0]['code'], 'invalid_characters')
        self.assertEqual(User.objects.filter(role=User.ROLE_VENDOR).count(), 0)

    def test_pending_vendor_can_be_corrected_but_approved_vendor_identity_is_locked(self):
        self.push_vendors([VENDOR_ROW])
        fixed = self.push_vendors([dict(VENDOR_ROW, bank_ifsc='HDFC0000999', city='Surat')]).json()['data']
        self.assertEqual(fixed['results'][0]['status'], 'updated')
        self.assertEqual(Vendor.objects.get(external_id='RF-001').bank_ifsc, 'HDFC0000999')

        self.approve_all()
        self.assertEqual(Vendor.objects.get(external_id='RF-001').approval_status, 'approved')

        locked = self.push_vendors([dict(VENDOR_ROW, bank_ifsc='HDFC0000111')])
        self.assertEqual(locked.status_code, 422)
        error = locked.json()['error']['details']['results'][0]['errors'][0]
        self.assertEqual((error['field'], error['code']), ('bank_ifsc', 'locked_field'))
        self.assertEqual(Vendor.objects.get(external_id='RF-001').bank_ifsc, 'HDFC0000999')

        same = self.push_vendors([dict(VENDOR_ROW, bank_ifsc='HDFC0000999', city='Vadodara')]).json()['data']
        self.assertEqual((same['results'][0]['status'], same['results'][0]['approval']), ('updated', 'live'))
        self.assertEqual(Vendor.objects.get(external_id='RF-001').city, 'Vadodara')

    def test_rejected_vendor_returns_to_review_when_corrected(self):
        self.push_vendors([VENDOR_ROW])
        batch = DataSyncBatch.objects.get()
        approvals.review_batch(self.staff, batch.id, False, 'GST number does not match')
        listed = self.call('get', 'vendors/?status=rejected', self.partner_key).json()['data']
        self.assertEqual(listed[0]['rejection_reason'], 'GST number does not match')
        unchanged = self.push_vendors([VENDOR_ROW]).json()['data']['results'][0]
        self.assertEqual(unchanged['status'], 'unchanged')
        corrected = self.push_vendors([dict(VENDOR_ROW, gst_number='24AABCR5055K1Z6')]).json()['data']['results'][0]
        self.assertEqual((corrected['status'], corrected['approval']), ('updated', 'pending_approval'))
        self.assertEqual(Vendor.objects.get(external_id='RF-001').approval_status, 'pending')

    def test_auto_approval_follows_the_key_override_then_the_platform_setting(self):
        _, auto_key = APIAccessToken.issue(kind='partner', name='a', partner_name='Auto Co', scopes=['push_vendors'],
                                           auto_approve_override=True)
        result = self.push_vendors([VENDOR_ROW], key=auto_key).json()['data']['results'][0]
        self.assertEqual(result['approval'], 'live')
        self.assertEqual(Vendor.objects.get(external_id='RF-001').approval_status, 'approved')

    def test_partners_are_isolated_from_each_other(self):
        self.push_vendors([VENDOR_ROW])
        _, other_key = APIAccessToken.issue(kind='partner', name='o', partner_name='Other Co', scopes=['push_vendors', 'push_services'])
        self.assertEqual(self.call('get', 'vendors/', other_key).json()['meta']['total'], 0)
        self.assertEqual(self.call('get', 'vendors/RF-001/', other_key).status_code, 404)
        own = self.push_vendors([VENDOR_ROW], key=other_key).json()['data']['results'][0]
        self.assertEqual(own['status'], 'created')
        self.assertEqual(Vendor.objects.filter(external_id='RF-001').count(), 2)
        denied = self.call('post', 'services/', other_key, {'vendor_external_id': 'RF-001', 'services': [SERVICE_ROW]})
        self.assertEqual(denied.status_code, 200)
        self.assertEqual(VendorService.objects.get().vendor.partner_name, 'Other Co')

    def test_staff_created_vendors_are_never_reachable_by_a_partner(self):
        self.make_vendor(external_id='RF-001', partner_name='Acme Health', name='Staff Own')
        response = self.call('get', 'vendors/', self.partner_key)
        self.assertEqual(response.json()['meta']['total'], 1)
        staff_vendor = Vendor.objects.create(name='Staff only', external_id='S-1', partner_name='', category='clinic')
        self.assertEqual(self.call('get', f'vendors/{staff_vendor.external_id}/', self.partner_key).status_code, 404)


class ServicePushTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.vendor = self.make_vendor()
        self.vendor_token, self.vkey = self.vendor_key(self.vendor)

    def push(self, rows, key=None, **extra):
        return self.call('post', 'services/', key or self.vkey, {'services': rows, **extra})

    def test_new_test_is_pending_with_the_right_pricing(self):
        response = self.push([dict(SERVICE_ROW, test_category='blood-tests')])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['data']['results'][0]['approval'], 'pending_approval')
        service = VendorService.objects.get()
        self.assertEqual((service.status, service.submitted_via, service.service_category.code, service.category.slug),
                         ('pending', 'vendor_api', 'dc-test', 'blood-tests'))
        self.assertEqual((service.mrp, service.vendor_price, service.customer_price), (Decimal('500'), Decimal('350'), Decimal('500')))
        listed = self.call('get', 'services/', self.vkey).json()['data'][0]
        self.assertEqual((listed['customer_total_incl_gst'], listed['vendor_payable_incl_gst']), ('590.00', '413.00'))
        self.assertFalse(listed['live'])

    def test_vendor_price_above_mrp_and_bad_numbers_are_rejected(self):
        rows = [dict(SERVICE_ROW, vendor_price='600'), dict(SERVICE_ROW, external_id='B', mrp='10.555'),
                dict(SERVICE_ROW, external_id='C', mrp=True), dict(SERVICE_ROW, external_id='D', mrp='abc'),
                dict(SERVICE_ROW, external_id='E', mrp='-5'), dict(SERVICE_ROW, external_id='F', fasting_required='yes')]
        results = self.push(rows).json()['error']['details']['results']
        codes = [r['errors'][0]['code'] for r in results]
        self.assertEqual(codes, ['exceeds_mrp', 'too_precise', 'invalid_type', 'invalid_type', 'too_small', 'invalid_type'])
        self.assertEqual(VendorService.objects.count(), 0)

    def test_approved_test_goes_live_and_a_price_change_is_held_for_staff(self):
        self.push([SERVICE_ROW])
        self.approve_all()
        service = VendorService.objects.get()
        self.assertEqual(service.status, 'approved')
        self.assertTrue(service.is_live)

        held = self.push([dict(SERVICE_ROW, mrp='600.00', vendor_price='400.00', description='Now with a note')]).json()['data']
        self.assertEqual(held['results'][0]['approval'], 'changes_pending_approval')
        service.refresh_from_db()
        self.assertEqual((service.mrp, service.vendor_price), (Decimal('500'), Decimal('350')))
        self.assertEqual(service.description, 'Now with a note')
        self.assertEqual(service.pending_changes['mrp'], '600.00')
        listed = self.call('get', 'services/', self.vkey).json()['data'][0]
        self.assertEqual(listed['mrp'], '500.00')
        self.assertEqual(listed['pending_changes'], {'mrp': '600.00', 'vendor_price': '400.00'})

        self.approve_all()
        service.refresh_from_db()
        self.assertEqual((service.mrp, service.vendor_price, service.customer_price), (Decimal('600'), Decimal('400'), Decimal('600')))
        self.assertEqual(service.pending_changes, {})

    def test_non_price_edits_and_deactivation_apply_immediately(self):
        self.push([SERVICE_ROW])
        self.approve_all()
        result = self.push([dict(SERVICE_ROW, description='New text', report_tat_hours=6)]).json()['data']['results'][0]
        self.assertEqual((result['status'], result['approval']), ('updated', 'live'))
        off = self.push([dict(SERVICE_ROW, active=False)]).json()['data']['results'][0]
        self.assertEqual(off['status'], 'updated')
        service = VendorService.objects.get()
        self.assertEqual((service.description, service.report_tat_hours, service.active), ('New text', 6, False))
        self.assertFalse(service.is_live)

    def test_key_override_makes_new_tests_live_when_the_vendor_is_approved(self):
        _, key = self.vendor_key(self.vendor, auto_approve_override=True)
        result = self.push([SERVICE_ROW], key=key).json()['data']['results'][0]
        self.assertEqual(result['approval'], 'live')
        held = self.push([dict(SERVICE_ROW, mrp='650')], key=key).json()['data']['results'][0]
        self.assertEqual((held['status'], held['approval']), ('updated', 'live'))
        self.assertEqual(VendorService.objects.get().mrp, Decimal('650'))

    def test_nothing_goes_live_for_a_pending_vendor_even_with_auto_approval(self):
        self.push_vendors([VENDOR_ROW])
        _, key = APIAccessToken.issue(kind='partner', name='p', partner_name='Acme Health', scopes=['push_services'],
                                      auto_approve_override=True)
        result = self.call('post', 'services/', key, {'vendor_external_id': 'RF-001', 'services': [SERVICE_ROW]}).json()['data']['results'][0]
        self.assertEqual(result['approval'], 'pending_approval')

    def test_category_rules(self):
        wrong = self.push([dict(SERVICE_ROW, service_category='dental-checkup')]).json()['error']['details']['results'][0]
        self.assertEqual(wrong['errors'][0]['code'], 'not_offered_by_vendor')
        unknown = self.push([dict(SERVICE_ROW, test_category='nope')]).json()['error']['details']['results'][0]
        self.assertEqual(unknown['errors'][0]['code'], 'unknown_test_category')
        self.vendor.service_categories.add(self.dental)
        needed = self.push([SERVICE_ROW]).json()['error']['details']['results'][0]
        self.assertEqual(needed['errors'][0]['code'], 'required')
        ok = self.push([dict(SERVICE_ROW, service_category='dental-checkup')]).json()['data']['results'][0]
        self.assertEqual(ok['status'], 'created')

    def test_vendor_keys_cannot_name_another_vendor_or_see_other_data(self):
        other = self.make_vendor(name='Other Lab', external_id='OT-1', partner_name='Someone')
        denied = self.push([SERVICE_ROW], vendor_external_id='OT-1')
        self.assertEqual(denied.json()['error']['code'], 'unexpected_field')
        extra = self.call('post', 'services/', self.vkey, {'services': [SERVICE_ROW], 'vendor': other.pk})
        self.assertEqual(extra.json()['error']['code'], 'unknown_field')
        self.push([SERVICE_ROW])
        _, other_key = self.vendor_key(other)
        self.assertEqual(self.call('get', 'services/', other_key).json()['meta']['total'], 0)

    def test_third_party_must_name_one_of_its_own_vendors(self):
        self.assertEqual(self.push([SERVICE_ROW], key=self.partner_key).json()['error']['code'], 'missing_vendor')
        unknown = self.push([SERVICE_ROW], key=self.partner_key, vendor_external_id='NOPE')
        self.assertEqual((unknown.status_code, unknown.json()['error']['code']), (404, 'vendor_not_found'))
        theirs = self.make_vendor(name='Not Acme', external_id='N-1', partner_name='Another')
        self.assertEqual(self.push([SERVICE_ROW], key=self.partner_key, vendor_external_id=theirs.external_id).status_code, 404)

    def test_partner_pushed_tests_are_tagged_and_vendor_state_is_enforced(self):
        self.push_vendors([VENDOR_ROW])
        ok = self.call('post', 'services/', self.partner_key, {'vendor_external_id': 'RF-001', 'services': [SERVICE_ROW]})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(VendorService.objects.get(vendor__external_id='RF-001').submitted_via, 'partner_api')
        Vendor.objects.filter(external_id='RF-001').update(approval_status='rejected')
        rejected = self.call('post', 'services/', self.partner_key, {'vendor_external_id': 'RF-001', 'services': [SERVICE_ROW]})
        self.assertEqual((rejected.status_code, rejected.json()['error']['code']), (409, 'vendor_rejected'))
        Vendor.objects.filter(external_id='RF-001').update(active=False)
        inactive = self.call('post', 'services/', self.partner_key, {'vendor_external_id': 'RF-001', 'services': [SERVICE_ROW]})
        self.assertEqual(inactive.json()['error']['code'], 'vendor_inactive')

    def test_uploads_are_visible_only_to_their_owner(self):
        self.push([SERVICE_ROW])
        reference = self.call('get', 'batches/', self.vkey).json()['data'][0]['reference']
        detail = self.call('get', f'batches/{reference}/', self.vkey).json()['data']
        self.assertEqual((detail['status'], detail['review_required']), ('pending_review', True))
        self.assertEqual(detail['items'][0]['external_id'], 'CBC-1')
        _, other_key = self.vendor_key(self.make_vendor(name='Nosy Lab'))
        self.assertEqual(self.call('get', f'batches/{reference}/', other_key).status_code, 404)
        self.assertEqual(self.call('get', f'batches/{reference}/', self.partner_key).status_code, 404)
        self.approve_all()
        self.assertEqual(self.call('get', f'batches/{reference}/', self.vkey).json()['data']['status'], 'approved')

    def test_pagination_and_status_filter(self):
        self.push([dict(SERVICE_ROW, external_id=f'T-{i:02d}') for i in range(5)])
        page = self.call('get', 'services/?page=2&page_size=2', self.vkey).json()
        self.assertEqual((len(page['data']), page['meta']['total'], page['meta']['pages']), (2, 5, 3))
        self.assertEqual(self.call('get', 'services/?status=approved', self.vkey).json()['meta']['total'], 0)
        self.assertEqual(self.call('get', 'services/?status=bogus', self.vkey).json()['error']['code'], 'invalid_parameter')
        self.assertEqual(self.call('get', 'services/?page=abc', self.vkey).status_code, 400)

    def test_requests_are_logged_against_the_key(self):
        self.push([SERVICE_ROW])
        self.vendor_token.refresh_from_db()
        self.assertEqual(self.vendor_token.total_requests, 1)
        self.assertIsNotNone(self.vendor_token.last_used_at)
        log = APIRequestLog.objects.filter(token=self.vendor_token).first()
        self.assertEqual((log.method, log.path, log.status_code), ('POST', '/api/v1/services/', 200))


class ReadEndpointTests(ApiTestCase):
    def test_ping_describes_the_key(self):
        data = self.call('get', 'ping/', self.partner_key).json()['data']
        self.assertEqual((data['key']['type'], data['partner_name']), ('partner', 'Acme Health'))
        self.assertEqual(data['approval'], {'tests': 'manual', 'vendors': 'manual'})
        vendor = self.make_vendor()
        _, key = self.vendor_key(vendor)
        data = self.call('get', 'ping/', key).json()['data']
        self.assertEqual(data['vendor']['service_categories'], ['dc-test'])
        self.assertNotIn('vendors', data['approval'])

    def test_reference_lists_the_allowed_codes(self):
        data = self.call('get', 'reference/', self.partner_key).json()['data']
        self.assertEqual({c['code'] for c in data['service_categories']}, {'dc-test', 'dental-checkup'})
        self.assertEqual(data['test_categories'], [{'slug': 'blood-tests', 'name': 'Blood Tests'}])
        self.assertIn('diagnostic_centre', {c['value'] for c in data['vendor_categories']})


class DocumentationTests(ApiTestCase):
    def test_every_documented_request_example_passes_the_real_validators(self):
        for row in docs.ENDPOINTS[2]['request']['vendors']:
            schemas.validate_vendor(row)
        for row in docs.ENDPOINTS[5]['request']['services']:
            schemas.validate_service(row)

    def test_documented_response_shapes_match_the_real_responses(self):
        def shape(value):
            if isinstance(value, dict):
                return {k: shape(v) for k, v in value.items()}
            if isinstance(value, list):
                return [shape(value[0])] if value else []
            return None

        real = self.push_vendors([VENDOR_ROW, {'external_id': 'B', 'name': 'x'}]).json()['data']
        documented = docs.PUSH_VENDORS_RESPONSE['data']
        self.assertEqual(shape({k: v for k, v in real.items() if k != 'results'}), shape({k: v for k, v in documented.items() if k != 'results'}))
        self.assertEqual(set(real['results'][0]), set(documented['results'][0]))
        self.assertEqual(set(real['results'][1]), set(documented['results'][1]))

        vendor = self.make_vendor()
        _, key = self.vendor_key(vendor)
        real_services = self.call('post', 'services/', key, {'services': [SERVICE_ROW]}).json()['data']
        self.assertEqual(set(real_services), set(docs.PUSH_SERVICES_RESPONSE['data']))
        self.assertEqual(set(real_services['summary']), set(docs.PUSH_SERVICES_RESPONSE['data']['summary']))
        listed = self.call('get', 'services/', key).json()
        self.assertEqual(set(listed['data'][0]), set(docs.SERVICE_JSON))
        self.assertEqual(set(listed['meta']), set(docs.PAGE_META))
        ping = self.call('get', 'ping/', self.partner_key).json()['data']
        self.assertEqual(shape(ping), shape(docs.PING_PARTNER['data']))
        batches = self.call('get', 'batches/', key).json()['data'][0]
        self.assertEqual(set(batches), set(docs.BATCH_JSON))
        self.push_vendors([VENDOR_ROW])
        self.assertEqual(set(self.call('get', 'vendors/', self.partner_key).json()['data'][0]), set(docs.VENDOR_JSON))

    def test_docs_page_is_public_and_complete(self):
        response = self.client.get('/developers/api/')
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        for ep in docs.ENDPOINTS:
            self.assertIn(ep['path'], html)
        for expected in ('Authorization: Bearer', 'import requests', 'curl -sS', 'locked_field', 'rate_limited',
                         'external_id', 'push_sample_data.py', 'changes_pending_approval'):
            self.assertIn(expected, html)
        self.assertNotIn(self.partner_key, html)

    def test_sample_script_download(self):
        response = self.client.get('/developers/api/push_sample_data.py')
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertIn(b'TOKEN = ""', b''.join(response.streaming_content))


class SampleScriptTests(ApiTestCase):
    @classmethod
    def load_script(cls):
        path = Path(settings.BASE_DIR) / 'scripts' / 'push_sample_data.py'
        spec = importlib.util.spec_from_file_location('push_sample_data', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_every_sample_record_passes_validation(self):
        script = self.load_script()
        self.assertEqual((script.TOKEN, script.BASE_URL), ('', ''))
        for key, vendor in script.VENDORS:
            schemas.validate_vendor({'external_id': f'DEMO-{key}', **vendor})
            for row in script.service_rows(f'DEMO-{key}', vendor['service_categories']):
                schemas.validate_service(row)

    def test_config_checks_refuse_unsafe_setups(self):
        script = self.load_script()
        for token, url in (('', 'https://x.example'), ('ewk_abc', ''), ('nope', 'https://x.example'),
                           ('ewk_abc', 'http://api.example.com'), ('ewk_abc', 'ftp://x.example')):
            with self.assertRaises(SystemExit):
                script.check_config(token, url)
        script.check_config('ewk_abc', 'https://x.example')
        script.check_config('ewk_abc', 'http://localhost:8000')
