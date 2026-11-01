"""Third party partners: who they are, their API keys and the vendors they brought."""
from django.db.models import Count, Max, Q, Sum

from Console import common
from Console.services import vendors
from DataSync.models import APIAccessToken, DataSyncBatch
from Vendor.models import Vendor


def _names():
    names = set(APIAccessToken.objects.filter(kind=APIAccessToken.KIND_PARTNER).exclude(partner_name='')
                .values_list('partner_name', flat=True))
    names |= set(Vendor.objects.exclude(partner_name='').values_list('partner_name', flat=True))
    return sorted(names, key=str.lower)


def _summary(name):
    tokens = APIAccessToken.objects.filter(kind=APIAccessToken.KIND_PARTNER, partner_name=name)
    vendor_qs = Vendor.objects.filter(partner_name=name)
    token_stats = tokens.aggregate(last=Max('last_used_at'), requests=Sum('total_requests'))
    return {
        'name': name,
        'keys': tokens.count(),
        'active_keys': sum(1 for t in tokens if t.is_valid),
        'vendors': vendor_qs.count(),
        'vendors_approved': vendor_qs.filter(approval_status=Vendor.APPROVAL_APPROVED).count(),
        'vendors_pending': vendor_qs.filter(approval_status=Vendor.APPROVAL_PENDING).count(),
        'last_used_at': common.iso(token_stats['last']),
        'requests': token_stats['requests'] or 0,
        'pending_batches': DataSyncBatch.objects.filter(token__partner_name=name,
                                                        status=DataSyncBatch.STATUS_PENDING).count(),
    }


def listing(params):
    names = _names()
    q = (params.get('q') or '').strip().lower()
    if q:
        names = [n for n in names if q in n.lower()]
    rows = [_summary(n) for n in names]
    if params.get('has_pending') in ('1', 'true'):
        rows = [r for r in rows if r['vendors_pending'] or r['pending_batches']]
    return {'rows': rows, 'total': len(rows), 'page': 1, 'pages': 1}


def detail(name):
    if name not in _names():
        raise common.ServiceError("Third party not found.", 404)
    data = _summary(name)
    data['tokens'] = [vendors._token_json(t) for t in
                      APIAccessToken.objects.filter(kind=APIAccessToken.KIND_PARTNER, partner_name=name)
                      .select_related('vendor').order_by('-created_at')]
    data['vendor_rows'] = [vendors._vendor_row(v) for v in
                           Vendor.objects.filter(partner_name=name).annotate(
                               live_tests=Count('services', filter=Q(services__status='approved'), distinct=True),
                               pending_tests=Count('services', filter=Q(services__status='pending'), distinct=True),
                               bookings=Count('appointments', distinct=True)).order_by('name')]
    return data


def add_vendor(actor, name, data):
    if not name.strip():
        raise common.ServiceError("Third party name is required.")
    payload = {**data, 'partner_name': name.strip()}
    return vendors.create(actor, payload, source=Vendor.SOURCE_PARTNER_API)


def create_partner(actor, data):
    """A third party exists as soon as it has a key. Creating one issues its first key."""
    name = (data.get('name') or '').strip()
    if not name:
        raise common.ServiceError("Third party name is required.")
    if name in _names():
        raise common.ServiceError("A third party with this name already exists.")
    key = vendors.issue_token(actor, {
        'kind': 'partner', 'partner_name': name, 'name': data.get('key_name') or f"{name} production",
        'scopes': data.get('scopes') or [], 'rate_limit': data.get('rate_limit') or 60,
        'allowed_ips': data.get('allowed_ips'), 'auto_approve_override': data.get('auto_approve_override'),
        'expires_on': data.get('expires_on'), 'notes': data.get('notes')})
    return {'partner': detail(name), 'key': key}
