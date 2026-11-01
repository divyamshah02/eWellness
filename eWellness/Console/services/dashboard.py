"""Staff dashboard numbers. Finance figures are only included for staff who may see finance."""
from collections import OrderedDict
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from Appointment.models import Appointment
from Catalog.models import VendorService
from Console import common
from Console.common import num
from Console.services import finance
from Core.models import ServiceCategory
from DataSync.models import DataSyncBatch
from Finance.models import VendorPayout
from UserDetail.models import StaffProfile, User
from Vendor.models import Vendor

LIVE_EXCLUDED = [Appointment.STATUS_PENDING_PAYMENT, Appointment.STATUS_EXPIRED]


def _filtered(params):
    start, end = common.default_period(params)
    qs = Appointment.objects.exclude(status__in=LIVE_EXCLUDED).filter(created_at__date__range=(start, end))
    vendor_ids = common.csv_ints(params.get('vendor'))
    if vendor_ids:
        qs = qs.filter(vendor_id__in=vendor_ids)
    if params.get('category'):
        qs = qs.filter(service_category__code=params['category'])
    if params.get('status'):
        qs = qs.filter(status=params['status'])
    return qs, start, end


def overview(user, params):
    qs, start, end = _filtered(params)
    can_finance = common.has_permission(user, StaffProfile.PERM_FINANCE)
    today = timezone.localdate()

    by_status = {row['status']: row['n'] for row in qs.values('status').annotate(n=Count('id'))}
    day_counts = OrderedDict()
    cursor = start
    while cursor <= end:
        day_counts[cursor] = {'bookings': 0, 'collected': Decimal(0)}
        cursor += timedelta(days=1)
    for row in (qs.annotate(day=TruncDate('created_at')).values('day')
                .annotate(n=Count('id'), paid=Sum('amount_paid'))):
        if row['day'] in day_counts:
            day_counts[row['day']] = {'bookings': row['n'], 'collected': row['paid'] or Decimal(0)}

    live = Appointment.objects.exclude(status__in=LIVE_EXCLUDED)
    kpis = {
        'bookings': qs.count(),
        'completed': by_status.get(Appointment.STATUS_COMPLETED, 0),
        'cancelled': by_status.get(Appointment.STATUS_CANCELLED, 0) + by_status.get(Appointment.STATUS_NO_SHOW, 0),
        'awaiting_vendor': live.filter(status=Appointment.STATUS_AWAITING_VENDOR).count(),
        'today': live.filter(scheduled_date=today, status__in=[
            Appointment.STATUS_CONFIRMED, Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_COMPLETED]).count(),
        'reports_pending': live.filter(status=Appointment.STATUS_COMPLETED,
                                       report_status=Appointment.REPORT_PENDING).count(),
        'new_customers': User.objects.filter(role=User.ROLE_CUSTOMER, created_at__date__range=(start, end)).count(),
        'active_vendors': Vendor.objects.filter(approval_status=Vendor.APPROVAL_APPROVED, active=True).count(),
    }
    if can_finance:
        kpis['collected'] = num(qs.aggregate(t=Sum('amount_paid'))['t'])
        kpis['refunded'] = num(qs.aggregate(t=Sum('amount_refunded'))['t'])
        kpis['to_pay_vendors'] = num(sum(
            (a.vendor_payable_amount or 0 for a in Appointment.objects.filter(
                status=Appointment.STATUS_COMPLETED, vendor_payout__isnull=True)), Decimal(0)))

    categories = {c.code: c.name for c in ServiceCategory.objects.all()}
    by_category = [{'code': row['service_category__code'], 'name': categories.get(row['service_category__code'], ''),
                    'count': row['n']}
                   for row in qs.values('service_category__code').annotate(n=Count('id')).order_by('-n')]

    top = (qs.values('vendor_id', 'vendor__name').annotate(n=Count('id'), paid=Sum('amount_paid')).order_by('-n')[:6])
    top_vendors = [{'id': r['vendor_id'], 'name': r['vendor__name'], 'bookings': r['n'],
                    **({'collected': num(r['paid'])} if can_finance else {})} for r in top]

    attention = {
        'pending_tests': VendorService.objects.filter(Q(status=VendorService.STATUS_PENDING) | ~Q(pending_changes={}),
                                                      vendor__approval_status=Vendor.APPROVAL_APPROVED).count(),
        'pending_vendors': Vendor.objects.filter(approval_status=Vendor.APPROVAL_PENDING).count(),
        'pending_batches': DataSyncBatch.objects.filter(status=DataSyncBatch.STATUS_PENDING).count(),
        'awaiting_vendor': kpis['awaiting_vendor'],
        'reports_pending': kpis['reports_pending'],
        'refunds_pending': live.filter(payment_status=Appointment.PAYMENT_REFUND_PENDING).count(),
    }
    if can_finance:
        attention['draft_payouts'] = VendorPayout.objects.filter(status=VendorPayout.STATUS_DRAFT).count()

    recent = qs.select_related('vendor', 'customer').order_by('-created_at')[:8]
    return {
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
        'can_finance': can_finance,
        'kpis': kpis,
        'by_status': by_status,
        'trend': [{'date': d.isoformat(), 'bookings': v['bookings'], 'collected': num(v['collected'])}
                  for d, v in day_counts.items()],
        'by_category': by_category,
        'top_vendors': top_vendors,
        'attention': attention,
        'recent': [{
            'id': a.id, 'reference': a.reference_number, 'customer': common.person_name(a.customer),
            'vendor': a.vendor.name, 'date': a.scheduled_date.isoformat(), 'status': a.status,
            'status_label': a.get_status_display(), 'total': num(a.total_amount),
        } for a in recent],
    }
