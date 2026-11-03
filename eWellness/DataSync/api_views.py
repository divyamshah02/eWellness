"""Public push API, version 1. Thin views: authentication is in api_auth, rules are in services."""
import uuid

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from DataSync import services
from DataSync.api_auth import ApiError, ExternalAPIView
from DataSync.models import APIAccessToken


class _Base(ExternalAPIView):
    def options(self, request, *args, **kwargs):
        raise ApiError(405, 'method_not_allowed', 'OPTIONS is not supported.')

    def finish_push(self, data):
        """A push where every row was rejected is a 422; anything else is a 200 with per-row results."""
        summary = data['summary']
        if summary['received'] and summary['rejected'] == summary['received']:
            return self.fail(422, 'validation_failed', 'Every row was rejected. See details.results.', details=data)
        return self.ok(data)


class PingView(_Base):
    def get(self, request):
        return self.ok(services.ping(self.token))


class ReferenceView(_Base):
    def get(self, request):
        return self.ok(services.reference())


class VendorsView(_Base):
    required_kinds = (APIAccessToken.KIND_PARTNER,)
    required_scope = APIAccessToken.SCOPE_PUSH_VENDORS

    def get(self, request):
        page, size = self.page_params(request)
        rows, meta = services.list_vendors(self.token, request.query_params.get('status'), page, size)
        return self.ok(rows, meta=meta)

    def post(self, request):
        body = self.json_body(request)
        return self.finish_push(services.push_vendors(self.token, body.get('vendors')))


class VendorDetailView(_Base):
    required_kinds = (APIAccessToken.KIND_PARTNER,)
    required_scope = APIAccessToken.SCOPE_PUSH_VENDORS

    def get(self, request, external_id):
        return self.ok(services.get_vendor(self.token, external_id))


class ServicesView(_Base):
    required_scope = APIAccessToken.SCOPE_PUSH_SERVICES

    def get(self, request):
        page, size = self.page_params(request)
        rows, meta = services.list_services(
            self.token, request.query_params.get('vendor_external_id'), request.query_params.get('status'), page, size)
        return self.ok(rows, meta=meta)

    def post(self, request):
        body = self.json_body(request)
        unknown = set(body) - {'services', 'vendor_external_id'}
        if unknown:
            raise ApiError(400, 'unknown_field', f"Unknown field(s) at the top level: {', '.join(sorted(unknown))}.")
        return self.finish_push(services.push_services(self.token, body.get('services'), body.get('vendor_external_id')))


class BatchesView(_Base):
    def get(self, request):
        page, size = self.page_params(request)
        rows, meta = services.list_batches(self.token, page, size)
        return self.ok(rows, meta=meta)


class BatchDetailView(_Base):
    def get(self, request, reference):
        return self.ok(services.get_batch(self.token, reference))


@csrf_exempt
def not_found(request, *args, **kwargs):
    """Unknown paths under /api/v1/ answer in JSON, like every other response."""
    request_id = uuid.uuid4().hex
    response = JsonResponse({'success': False, 'request_id': request_id,
                             'error': {'code': 'not_found', 'message': 'This endpoint does not exist.'}}, status=404)
    response['X-Request-ID'] = request_id
    response['Cache-Control'] = 'no-store'
    return response
