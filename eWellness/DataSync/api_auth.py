"""Security and plumbing shared by every public API endpoint.

Every request goes through `ExternalAPIView.initial`, in this order:
  1. HTTPS is enforced outside local development.
  2. Repeated failed key attempts from one IP are throttled before any key lookup.
  3. The key is read from `Authorization: Bearer ...` only (never the query string), hashed and looked up.
  4. The key's IP allow-list, key type, scope, owner and per-minute rate limit are checked.

Responses always use one envelope, carry a request id, and are never cached. The raw key is never
logged or stored; only its prefix appears in the console.
"""
import ipaddress
import logging
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import F, Min
from django.utils import timezone
from rest_framework import exceptions as drf_exceptions
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from DataSync.models import APIAccessToken, APIRequestLog
from DataSync.schemas import MAX_BODY_BYTES

logger = logging.getLogger(__name__)

FAILED_ATTEMPTS_PER_MINUTE = 30
INVALID_KEY_MESSAGE = 'The API key is missing, invalid, expired or revoked.'


class ApiError(Exception):
    def __init__(self, status, code, message, headers=None, details=None):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.headers, self.details = headers or {}, details


def client_ip(request):
    """The caller's IP. Behind N trusted proxies the address the outermost trusted proxy saw is
    the Nth entry from the right of X-Forwarded-For, which a caller cannot forge."""
    proxies = int(getattr(settings, 'EXTERNAL_API_TRUSTED_PROXIES', 1))
    forwarded = [p.strip() for p in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if p.strip()]
    candidate = forwarded[-proxies] if proxies > 0 and len(forwarded) >= proxies else request.META.get('REMOTE_ADDR', '')
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def ip_allowed(token, ip):
    if not token.allowed_ips:
        return True
    if not ip:
        return False
    address = ipaddress.ip_address(ip)
    for entry in token.allowed_ips:
        try:
            if address in ipaddress.ip_network(str(entry).strip(), strict=False):
                return True
        except ValueError:
            continue
    return False


def bearer_key(request):
    scheme, _, value = request.META.get('HTTP_AUTHORIZATION', '').partition(' ')
    value = value.strip()
    if scheme.lower() != 'bearer' or not (20 <= len(value) <= 200) or not value.startswith('ewk_'):
        return ''
    return value


def _failure_key(ip):
    return f'extapi:fail:{ip or "unknown"}'


def _guard_failures(ip):
    if cache.get(_failure_key(ip), 0) >= FAILED_ATTEMPTS_PER_MINUTE:
        raise ApiError(429, 'too_many_attempts', 'Too many failed attempts. Wait a minute and try again.',
                       headers={'Retry-After': '60'})


def _note_failure(ip):
    key = _failure_key(ip)
    cache.add(key, 0, 60)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, 60)


class ExternalAPIView(APIView):
    authentication_classes = []
    permission_classes = []
    parser_classes = [JSONParser]

    required_kinds = (APIAccessToken.KIND_VENDOR, APIAccessToken.KIND_PARTNER)
    required_scope = None

    # ------------------------------------------------------------ lifecycle
    def initial(self, request, *args, **kwargs):
        self.request_id = uuid.uuid4().hex
        self.started = time.monotonic()
        self.token, self.rate_headers, self.error_code = None, {}, ''
        self.ip = client_ip(request)
        super().initial(request, *args, **kwargs)
        self.token = self._authenticate(request)

    def _authenticate(self, request):
        if getattr(settings, 'EXTERNAL_API_REQUIRE_HTTPS', not settings.DEBUG) and not request.is_secure():
            raise ApiError(400, 'https_required', 'This API is only available over HTTPS.')
        _guard_failures(self.ip)
        raw = bearer_key(request)
        token = APIAccessToken.authenticate(raw) if raw else None
        if not token:
            _note_failure(self.ip)
            raise ApiError(401, 'invalid_token', INVALID_KEY_MESSAGE, headers={'WWW-Authenticate': 'Bearer realm="E-Wellness API"'})
        self.token = token
        if not ip_allowed(token, self.ip):
            raise ApiError(403, 'ip_not_allowed', 'This API key cannot be used from your IP address.')
        if token.kind not in self.required_kinds:
            raise ApiError(403, 'wrong_key_type', 'This endpoint is not available to your type of API key.')
        if self.required_scope and self.required_scope not in (token.scopes or []):
            raise ApiError(403, 'insufficient_scope', f"This API key does not have the '{self.required_scope}' scope.")
        if token.kind == APIAccessToken.KIND_VENDOR and not (token.vendor and token.vendor.active):
            raise ApiError(403, 'vendor_inactive', 'The vendor linked to this API key is not active.')
        self._rate_limit(token)
        APIAccessToken.objects.filter(pk=token.pk).update(
            last_used_at=timezone.now(), last_used_ip=self.ip, total_requests=F('total_requests') + 1)
        length = request.META.get('CONTENT_LENGTH')
        if request.method in ('POST', 'PUT', 'PATCH'):
            if not length:
                raise ApiError(411, 'length_required', 'A Content-Length header is required.')
            if int(length) > MAX_BODY_BYTES:
                raise ApiError(413, 'payload_too_large', f'The request body must be under {MAX_BODY_BYTES // (1024 * 1024)} MB.')
        return token

    def _rate_limit(self, token):
        limit = min(max(token.rate_limit_per_minute or 60, 1), 600)
        now = timezone.now()
        window = APIRequestLog.objects.filter(token=token, created_at__gte=now - timedelta(seconds=60)).exclude(status_code=429)
        used = window.count()
        oldest = window.aggregate(m=Min('created_at'))['m'] if used else None
        reset = max(1, 60 - int((now - oldest).total_seconds())) if oldest else 60
        self.rate_headers = {'X-RateLimit-Limit': str(limit), 'X-RateLimit-Remaining': str(max(limit - used - 1, 0)),
                             'X-RateLimit-Reset': str(reset)}
        if used >= limit:
            self.rate_headers['X-RateLimit-Remaining'] = '0'
            raise ApiError(429, 'rate_limited', f'Rate limit of {limit} requests per minute exceeded.', headers={'Retry-After': str(reset)})

    # ------------------------------------------------------------ responses
    def ok(self, data, status=200, meta=None):
        body = {'success': True, 'request_id': self.request_id, 'data': data}
        if meta is not None:
            body['meta'] = meta
        return Response(body, status=status)

    def fail(self, status, code, message, details=None, headers=None):
        self.error_code = code
        error = {'code': code, 'message': message}
        if details is not None:
            error['details'] = details
        return Response({'success': False, 'request_id': getattr(self, 'request_id', ''), 'error': error},
                        status=status, headers=headers or {})

    def handle_exception(self, exc):
        if isinstance(exc, ApiError):
            return self.fail(exc.status, exc.code, exc.message, exc.details, exc.headers)
        if isinstance(exc, drf_exceptions.UnsupportedMediaType):
            return self.fail(415, 'unsupported_media_type', 'Send the body as application/json.')
        if isinstance(exc, drf_exceptions.ParseError):
            return self.fail(400, 'invalid_json', 'The request body is not valid JSON.')
        if isinstance(exc, drf_exceptions.MethodNotAllowed):
            return self.fail(405, 'method_not_allowed', f'{self.request.method} is not supported on this endpoint.',
                             headers={'Allow': ', '.join(self.allowed_methods)})
        if isinstance(exc, drf_exceptions.NotFound):
            return self.fail(404, 'not_found', 'The requested resource was not found.')
        if isinstance(exc, drf_exceptions.APIException):
            return self.fail(exc.status_code, 'request_failed', 'The request could not be processed.')
        logger.exception('External API error (request %s)', getattr(self, 'request_id', ''))
        return self.fail(500, 'server_error', 'Something went wrong on our side. Quote the request id when contacting support.')

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['X-Request-ID'] = getattr(self, 'request_id', '')
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        for name, value in getattr(self, 'rate_headers', {}).items():
            response[name] = value
        self._write_log(request, response)
        return response

    def _write_log(self, request, response):
        token = getattr(self, 'token', None)
        if not token:
            return
        try:
            APIRequestLog.objects.create(
                token=token, method=request.method, path=request.path[:255], status_code=response.status_code,
                ip_address=self.ip, duration_ms=int((time.monotonic() - self.started) * 1000),
                request_size=int(request.META.get('CONTENT_LENGTH') or 0), error=self.error_code[:200])
        except Exception:
            logger.exception('Could not write the API request log')

    # ------------------------------------------------------------ helpers for views
    def json_body(self, request):
        body = request.data
        if not isinstance(body, dict):
            raise ApiError(400, 'invalid_body', 'The request body must be a JSON object.')
        return body

    @staticmethod
    def page_params(request, default=25, maximum=100):
        try:
            page = max(int(request.query_params.get('page', 1)), 1)
            size = min(max(int(request.query_params.get('page_size', default)), 1), maximum)
        except ValueError:
            raise ApiError(400, 'invalid_parameter', 'page and page_size must be whole numbers.')
        return page, size
