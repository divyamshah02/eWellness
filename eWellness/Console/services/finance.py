"""Finance for staff: collections, vendor payables, GST split, payouts and the reconciled Excel sheet.

Money identity used everywhere (per appointment):
    customer total  =  vendor payable  +  platform share  +  net GST
where
    platform share  =  customer base amount  -  vendor taxable value
    net GST         =  GST collected from the customer  -  GST charged by the vendor

Worked example (18% GST, vendor registered for GST):
    customer pays 500 + 90 GST = 590        vendor rate 350 + 63 GST = 413 payable
    platform share = 500 - 350 = 150        net GST = 90 - 63 = 27        590 = 413 + 150 + 27
"""
from datetime import datetime
from decimal import Decimal
from io import BytesIO

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from Appointment.models import Appointment
from Console import common
from Console.common import money, num
from Finance.models import FinanceExport, VendorPayout
from utils.exceptions import ServiceError
from Vendor.models import Vendor

ZERO = Decimal('0.00')
PAYABLE_STATUS = Appointment.STATUS_COMPLETED
REPORTING_STATUSES = [
    Appointment.STATUS_AWAITING_VENDOR, Appointment.STATUS_CONFIRMED, Appointment.STATUS_RESCHEDULE_PENDING,
    Appointment.STATUS_COMPLETED, Appointment.STATUS_NO_SHOW, Appointment.STATUS_CANCELLED,
]

PAYOUT_TRANSITIONS = {
    VendorPayout.STATUS_DRAFT: {'approve': VendorPayout.STATUS_APPROVED, 'hold': VendorPayout.STATUS_ON_HOLD,
                                'cancel': VendorPayout.STATUS_CANCELLED},
    VendorPayout.STATUS_APPROVED: {'pay': VendorPayout.STATUS_PAID, 'hold': VendorPayout.STATUS_ON_HOLD,
                                   'cancel': VendorPayout.STATUS_CANCELLED},
    VendorPayout.STATUS_ON_HOLD: {'approve': VendorPayout.STATUS_APPROVED, 'cancel': VendorPayout.STATUS_CANCELLED},
}


# ------------------------------------------------------------------ calculations
def _item_vendor_taxable(item):
    """The agreed vendor rate for one line, always before GST."""
    return Decimal(item.vendor_price or 0) * item.quantity


def appointment_finance(appointment):
    """Full money split of one appointment, items prefetched.

    vendor_payable is the frozen amount stored when the booking was made (rate plus the vendor's GST);
    the vendor's GST is whatever sits above the agreed rate, so the split always adds up."""
    payable = money(appointment.vendor_payable_amount)
    items = list(appointment.items.all())
    vendor_taxable = min(money(sum((_item_vendor_taxable(i) for i in items), ZERO)), payable)
    vendor_gst = payable - vendor_taxable
    raw_gst_total = sum((_item_vendor_taxable(i) * Decimal(i.gst_percent or 0) / 100 for i in items), ZERO)
    scale = (vendor_gst / raw_gst_total) if raw_gst_total > 0 else Decimal(0)
    lines = []
    for item in items:
        lines.append({
            'rate': Decimal(item.gst_percent or 0),
            'base': money(item.base_amount),
            'gst': money(item.gst_amount),
            'vendor_gst': money(_item_vendor_taxable(item) * Decimal(item.gst_percent or 0) / 100 * scale),
        })
    base = money(appointment.base_amount)
    gst_collected = money(appointment.gst_amount)
    return {
        'base': base,
        'gst': gst_collected,
        'total': money(appointment.total_amount),
        'paid': money(appointment.amount_paid),
        'refunded': money(appointment.amount_refunded),
        'vendor_payable': payable,
        'vendor_taxable': vendor_taxable,
        'vendor_gst': vendor_gst,
        'platform_share': base - vendor_taxable,
        'net_gst': gst_collected - vendor_gst,
        'lines': lines,
    }


def _base_queryset():
    return (Appointment.objects.select_related('vendor', 'customer', 'service_category', 'vendor_payout')
            .prefetch_related('items__service'))


def scope_queryset(params, payable_only=False):
    """Appointments matching the finance filters."""
    start, end = common.default_period(params)
    qs = _base_queryset().filter(scheduled_date__range=(start, end))
    if payable_only:
        qs = qs.filter(status=PAYABLE_STATUS)
    else:
        status = params.get('status')
        qs = qs.filter(status=status) if status else qs.filter(status__in=REPORTING_STATUSES)
    vendor_ids = common.csv_ints(params.get('vendor'))
    if vendor_ids:
        qs = qs.filter(vendor_id__in=vendor_ids)
    if params.get('category'):
        qs = qs.filter(service_category__code=params['category'])
    if params.get('payment_status'):
        qs = qs.filter(payment_status=params['payment_status'])
    settlement = params.get('settlement') or ('unsettled' if payable_only else 'all')
    if settlement == 'unsettled':
        qs = qs.filter(vendor_payout__isnull=True)
    elif settlement == 'settled':
        qs = qs.filter(vendor_payout__isnull=False)
    elif settlement == 'paid':
        qs = qs.filter(vendor_payout__status=VendorPayout.STATUS_PAID)
    if params.get('q'):
        q = params['q'].strip()
        qs = qs.filter(
            Q(reference_number__icontains=q) | Q(patient_name__icontains=q) | Q(vendor__name__icontains=q)
            | Q(customer__first_name__icontains=q) | Q(customer__contact_number__icontains=q))
    return qs.order_by('scheduled_date', 'id'), start, end


def _empty_totals():
    return {k: ZERO for k in ('base', 'gst', 'total', 'paid', 'refunded', 'vendor_payable', 'vendor_taxable',
                              'vendor_gst', 'platform_share', 'net_gst')}


def _add_totals(totals, fin):
    for key in totals:
        totals[key] += fin[key]


def _totals_json(totals):
    return {k: num(v) for k, v in totals.items()}


def _settlement(appointment):
    payout = appointment.vendor_payout
    if not payout:
        return 'unsettled', ''
    return payout.status, payout.payout_ref


def _row(appointment, fin):
    state, ref = _settlement(appointment)
    return {
        'id': appointment.id,
        'reference': appointment.reference_number,
        'date': appointment.scheduled_date.isoformat(),
        'status': appointment.status,
        'status_label': appointment.get_status_display(),
        'vendor_id': appointment.vendor_id,
        'vendor': appointment.vendor.name,
        'vendor_code': appointment.vendor.vendor_code,
        'category': appointment.service_category.name,
        'patient': appointment.patient_name,
        'customer': common.person_name(appointment.customer),
        'services': ', '.join(i.service_name for i in appointment.items.all()),
        'payment_status': appointment.payment_status,
        'payment_label': appointment.get_payment_status_display(),
        'settlement': state,
        'payout_ref': ref,
        **{k: num(fin[k]) for k in ('base', 'gst', 'total', 'paid', 'refunded', 'vendor_payable',
                                   'vendor_taxable', 'vendor_gst', 'platform_share', 'net_gst')},
    }


# ------------------------------------------------------------------ API payloads
def summary(params):
    qs, start, end = scope_queryset(params)
    totals = _empty_totals()
    payable_totals = _empty_totals()
    unsettled = ZERO
    settled = ZERO
    counts = {}
    for appointment in qs:
        counts[appointment.status] = counts.get(appointment.status, 0) + 1
        if appointment.status != PAYABLE_STATUS:
            continue
        fin = appointment_finance(appointment)
        _add_totals(totals, fin)
        _add_totals(payable_totals, fin)
        if appointment.vendor_payout_id:
            settled += fin['vendor_payable']
        else:
            unsettled += fin['vendor_payable']
    refunded = sum((money(a.amount_refunded) for a in qs), ZERO)
    collected = sum((money(a.amount_paid) for a in qs), ZERO)
    return {
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
        'appointments': sum(counts.values()),
        'completed': counts.get(PAYABLE_STATUS, 0),
        'by_status': counts,
        'collected': num(collected),
        'refunded': num(refunded),
        'completed_totals': _totals_json(totals),
        'to_pay_vendors': num(unsettled),
        'already_in_payouts': num(settled),
    }


def appointments(params):
    qs, start, end = scope_queryset(params)
    totals = _empty_totals()
    rows = []
    for appointment in qs:
        fin = appointment_finance(appointment)
        _add_totals(totals, fin)
        rows.append(_row(appointment, fin))
    page_size = 25
    try:
        page_no = max(int(params.get('page') or 1), 1)
    except ValueError:
        page_no = 1
    pages = max((len(rows) + page_size - 1) // page_size, 1)
    page_no = min(page_no, pages)
    window = rows[(page_no - 1) * page_size: page_no * page_size]
    return {'rows': window, 'page': page_no, 'pages': pages, 'total': len(rows), 'page_size': page_size,
            'totals': _totals_json(totals)}


def reconciliation(params):
    """Per vendor payable position for the period. This is the table behind the Excel sheet."""
    qs, start, end = scope_queryset(params, payable_only=True)
    vendors = {}
    for appointment in qs:
        fin = appointment_finance(appointment)
        entry = vendors.setdefault(appointment.vendor_id, {
            'vendor': appointment.vendor, 'count': 0, 'totals': _empty_totals(), 'appointments': []})
        entry['count'] += 1
        _add_totals(entry['totals'], fin)
        entry['appointments'].append((appointment, fin))
    return vendors, start, end


def _vendor_line(entry):
    vendor = entry['vendor']
    t = entry['totals']
    tds_percent = Decimal(vendor.tds_percent or 0)
    tds = money(t['vendor_taxable'] * tds_percent / 100)
    return {
        'vendor_id': vendor.id,
        'vendor_code': vendor.vendor_code,
        'vendor': vendor.name,
        'gst_number': vendor.gst_number,
        'pan_number': vendor.pan_number,
        'bank_ready': bool(vendor.bank_account_number and vendor.bank_ifsc) or bool(vendor.upi_id),
        'appointments': entry['count'],
        'customer_total': num(t['total']),
        'taxable': num(t['vendor_taxable']),
        'gst': num(t['vendor_gst']),
        'gross_payable': num(t['vendor_payable']),
        'tds_percent': float(tds_percent),
        'tds': num(tds),
        'net_payable': num(t['vendor_payable'] - tds),
        'platform_share': num(t['platform_share']),
        'net_gst': num(t['net_gst']),
    }


def vendor_payables(params):
    vendors, start, end = reconciliation(params)
    lines = sorted((_vendor_line(e) for e in vendors.values()), key=lambda l: l['vendor'].lower())
    keys = ('appointments', 'customer_total', 'taxable', 'gst', 'gross_payable', 'tds', 'net_payable',
            'platform_share', 'net_gst')
    totals = {k: round(sum(l[k] for l in lines), 2) for k in keys}
    return {'period': {'from': start.isoformat(), 'to': end.isoformat()}, 'rows': lines, 'totals': totals}


def gst_summary(params):
    qs, _, _ = scope_queryset(params, payable_only=True)
    by_rate = {}
    for appointment in qs:
        fin = appointment_finance(appointment)
        for line in fin['lines']:
            bucket = by_rate.setdefault(line['rate'], {'base': ZERO, 'gst': ZERO, 'vendor_gst': ZERO})
            bucket['base'] += line['base']
            bucket['gst'] += line['gst']
            bucket['vendor_gst'] += line['vendor_gst']
    return [{'rate': float(rate), 'taxable': num(v['base']), 'gst_collected': num(v['gst']),
             'vendor_gst': num(v['vendor_gst']), 'net_gst': num(v['gst'] - v['vendor_gst'])}
            for rate, v in sorted(by_rate.items())]


# ------------------------------------------------------------------ payouts
def _payout_json(payout, detail=False):
    data = {
        'id': payout.id,
        'ref': payout.payout_ref,
        'vendor_id': payout.vendor_id,
        'vendor': payout.vendor.name,
        'vendor_code': payout.vendor.vendor_code,
        'period_from': payout.period_from.isoformat(),
        'period_to': payout.period_to.isoformat(),
        'appointments': payout.appointments_count,
        'customer_collected': num(payout.customer_collected),
        'vendor_payable': num(payout.vendor_payable),
        'tds': num(payout.tds_amount),
        'net_payable': num(payout.net_payable),
        'platform_share': num(payout.margin_amount),
        'status': payout.status,
        'status_label': payout.get_status_display(),
        'paid_at': common.iso(payout.paid_at),
        'payment_mode': payout.payment_mode,
        'utr': payout.utr_number,
        'created_at': common.iso(payout.created_at),
    }
    if detail:
        data['notes'] = payout.notes
        data['bank'] = {
            'holder': payout.vendor.bank_account_name, 'bank': payout.vendor.bank_name,
            'account': payout.vendor.bank_account_number, 'ifsc': payout.vendor.bank_ifsc,
            'upi': payout.vendor.upi_id,
        }
        rows = []
        for appointment in payout.appointments.select_related('vendor', 'customer', 'service_category',
                                                              'vendor_payout').prefetch_related('items__service'):
            rows.append(_row(appointment, appointment_finance(appointment)))
        data['rows'] = rows
        data['actions'] = list(PAYOUT_TRANSITIONS.get(payout.status, {}).keys())
    return data


def payouts(params):
    qs = VendorPayout.objects.select_related('vendor').order_by('-created_at', '-id')
    if params.get('status'):
        qs = qs.filter(status=params['status'])
    vendor_ids = common.csv_ints(params.get('vendor'))
    if vendor_ids:
        qs = qs.filter(vendor_id__in=vendor_ids)
    if params.get('date_from'):
        qs = qs.filter(period_to__gte=common.parse_date(params['date_from']))
    if params.get('date_to'):
        qs = qs.filter(period_from__lte=common.parse_date(params['date_to']))
    if params.get('q'):
        qs = qs.filter(Q(payout_ref__icontains=params['q']) | Q(vendor__name__icontains=params['q'])
                       | Q(utr_number__icontains=params['q']))
    data = common.paginate(qs, params, _payout_json)
    pending = sum((p.net_payable for p in qs.filter(status__in=[
        VendorPayout.STATUS_DRAFT, VendorPayout.STATUS_APPROVED, VendorPayout.STATUS_ON_HOLD])), ZERO)
    data['open_amount'] = num(pending)
    return data


def payout_detail(payout_id):
    payout = _get_payout(payout_id)
    return _payout_json(payout, detail=True)


def _get_payout(payout_id):
    try:
        return VendorPayout.objects.select_related('vendor').get(pk=payout_id)
    except VendorPayout.DoesNotExist:
        raise ServiceError("Payout not found.", 404)


@transaction.atomic
def create_payouts(user, params, data):
    """Turn the unsettled completed appointments of selected vendors into draft payouts."""
    merged = {**params, **data}
    merged['settlement'] = 'unsettled'
    vendor_ids = common.csv_ints(','.join(str(v) for v in data.get('vendor_ids', []))) or common.csv_ints(
        merged.get('vendor'))
    if not vendor_ids:
        raise ServiceError("Select at least one vendor to create payouts.")
    merged['vendor'] = ','.join(str(v) for v in vendor_ids)
    vendors, start, end = reconciliation(merged)
    if not vendors:
        raise ServiceError("There are no unsettled completed appointments for this selection.")
    created = []
    for entry in vendors.values():
        line = _vendor_line(entry)
        t = entry['totals']
        payout = VendorPayout.objects.create(
            vendor=entry['vendor'], period_from=start, period_to=end, appointments_count=entry['count'],
            customer_collected=t['total'], customer_base_amount=t['base'], customer_gst_amount=t['gst'],
            vendor_payable=t['vendor_payable'], tds_amount=Decimal(str(line['tds'])),
            net_payable=Decimal(str(line['net_payable'])), margin_amount=t['platform_share'],
            created_by=user, notes=(data.get('notes') or '').strip())
        Appointment.objects.filter(pk__in=[a.pk for a, _ in entry['appointments']]).update(vendor_payout=payout)
        created.append(payout)
    common.log(user, 'payout.create', 'VendorPayout', ','.join(p.payout_ref for p in created),
               f"Created {len(created)} payout(s) for {start} to {end}")
    return [_payout_json(p) for p in created]


@transaction.atomic
def payout_action(user, payout_id, action, data):
    payout = _get_payout(payout_id)
    target = PAYOUT_TRANSITIONS.get(payout.status, {}).get(action)
    if not target:
        raise ServiceError(f"A {payout.get_status_display().lower()} payout cannot be changed this way.")
    now = timezone.now()
    if action == 'approve':
        payout.approved_by, payout.approved_at = user, now
    elif action == 'pay':
        utr = (data.get('utr') or '').strip()
        if not utr:
            raise ServiceError("Enter the bank reference (UTR) of the transfer.")
        payout.utr_number = utr
        payout.payment_mode = (data.get('payment_mode') or 'NEFT').strip()
        paid_on = common.parse_date(data.get('paid_on'))
        payout.paid_at = (timezone.make_aware(datetime.combine(paid_on, datetime.min.time()))
                          if paid_on else now)
    elif action == 'cancel':
        payout.appointments.update(vendor_payout=None)
    if data.get('notes'):
        payout.notes = data['notes'].strip()
    payout.status = target
    payout.save()
    common.log(user, f'payout.{action}', 'VendorPayout', payout.payout_ref, f"{payout.payout_ref} -> {target}")
    return _payout_json(payout, detail=True)


# ------------------------------------------------------------------ Excel
def build_workbook(user, params, payout_id=None):
    """Reconciled Excel. Vendor sheet is driven by SUMIFS over the Appointments sheet so every figure traces back."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    kind = params.get('kind') or 'payables'
    if payout_id:
        payout = _get_payout(payout_id)
        qs = (_base_queryset().filter(vendor_payout=payout).order_by('scheduled_date', 'id'))
        start, end = payout.period_from, payout.period_to
        title_note = f"Payout {payout.payout_ref}"
    else:
        qs, start, end = scope_queryset(params, payable_only=(kind == 'payables'))
        title_note = 'Vendor payables' if kind == 'payables' else 'Appointments and collections'

    navy = PatternFill('solid', fgColor='1B2559')
    soft = PatternFill('solid', fgColor='EEF1FB')
    head_font = Font(bold=True, color='FFFFFF')
    bold = Font(bold=True)
    thin = Side(style='thin', color='D6DBEA')
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    money_fmt = '#,##0.00'

    def header(ws, row, labels):
        for col, text in enumerate(labels, 1):
            cell = ws.cell(row=row, column=col, value=text)
            cell.fill, cell.font, cell.border = navy, head_font, box
            cell.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
        ws.row_dimensions[row].height = 34

    def widths(ws, sizes):
        for idx, size in enumerate(sizes, 1):
            ws.column_dimensions[get_column_letter(idx)].width = size

    records = [(appointment, appointment_finance(appointment)) for appointment in qs]

    def write_row(ws, r, values, money_cols=(), date_cols=(), text_cols=()):
        for c, value in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.border = box
            if c in date_cols:
                cell.number_format = 'DD-MMM-YYYY'
            elif c in text_cols:
                cell.number_format = '@'
            elif c in money_cols:
                cell.number_format = money_fmt

    def write_total(ws, r, sums, money_cols):
        ws.cell(row=r, column=1, value='TOTAL').font = bold
        for c, value in sums.items():
            cell = ws.cell(row=r, column=c, value=float(value))
            cell.font, cell.fill = bold, soft
            cell.number_format = money_fmt if c in money_cols else '0'

    wb = Workbook()
    summary_ws = wb.active
    summary_ws.title = 'Summary'
    vendor_ws = wb.create_sheet('Vendor Payouts')
    appt_ws = wb.create_sheet('Appointments')
    gst_ws = wb.create_sheet('GST Summary')

    # ---- Appointments sheet (plain values so every viewer, including Excel Protected View, shows them)
    a_cols = ['Reference', 'Visit date', 'Vendor code', 'Vendor', 'Patient', 'Services', 'Status',
              'Customer base', 'Customer GST', 'Customer total', 'Vendor taxable value', 'Vendor GST',
              'Vendor payable', 'Platform share', 'Net GST', 'Check (should be 0)', 'Payout', 'Payout status']
    header(appt_ws, 1, a_cols)
    a_sums = [ZERO] * 9
    for r, (appointment, fin) in enumerate(records, 2):
        state, ref = _settlement(appointment)
        platform = fin['base'] - fin['vendor_taxable']
        net_gst = fin['gst'] - fin['vendor_gst']
        check = money(fin['total'] - fin['vendor_payable'] - platform - net_gst)
        amounts = [fin['base'], fin['gst'], fin['total'], fin['vendor_taxable'], fin['vendor_gst'],
                   fin['vendor_payable'], platform, net_gst, check]
        a_sums = [s + a for s, a in zip(a_sums, amounts)]
        write_row(appt_ws, r, [
            appointment.reference_number, appointment.scheduled_date, appointment.vendor.vendor_code,
            appointment.vendor.name, appointment.patient_name,
            ', '.join(i.service_name for i in appointment.items.all()), appointment.get_status_display(),
            *[float(a) for a in amounts], ref, 'Not in a payout' if state == 'unsettled' else state.title(),
        ], money_cols=range(8, 17), date_cols=(2,))
    write_total(appt_ws, len(records) + 2, {c: a_sums[c - 8] for c in range(8, 17)}, range(8, 17))
    appt_ws.freeze_panes = 'C2'
    if records:
        appt_ws.auto_filter.ref = f'A1:{get_column_letter(len(a_cols))}{len(records) + 1}'
    widths(appt_ws, [20, 13, 14, 28, 22, 38, 14, 13, 13, 14, 15, 12, 14, 14, 12, 14, 18, 16])
    collected, platform_total, gst_total, vendor_gst_total, net_gst_total = a_sums[2], a_sums[6], a_sums[1], a_sums[4], a_sums[7]
    appt_payable_total = a_sums[5]

    # ---- Vendor payouts sheet
    grouped = {}
    for appointment, fin in records:
        entry = grouped.setdefault(appointment.vendor_id, {
            'vendor': appointment.vendor, 'count': 0, 'taxable': ZERO, 'gst': ZERO, 'payable': ZERO})
        entry['count'] += 1
        entry['taxable'] += fin['vendor_taxable']
        entry['gst'] += fin['vendor_gst']
        entry['payable'] += fin['vendor_payable']
    v_cols = ['Vendor code', 'Vendor', 'GSTIN', 'PAN', 'Account holder', 'Bank', 'Account number', 'IFSC', 'UPI',
              'Appointments', 'Taxable value', 'GST', 'Gross payable', 'TDS %', 'TDS deducted', 'Net payable to vendor']
    header(vendor_ws, 1, v_cols)
    v_sums = {10: 0, 11: ZERO, 12: ZERO, 13: ZERO, 15: ZERO, 16: ZERO}
    entries = sorted(grouped.values(), key=lambda e: e['vendor'].name.lower())
    for r, entry in enumerate(entries, 2):
        vendor = entry['vendor']
        tds_percent = Decimal(vendor.tds_percent or 0)
        tds = money(entry['taxable'] * tds_percent / 100)
        net = entry['payable'] - tds
        for col, value in ((10, entry['count']), (11, entry['taxable']), (12, entry['gst']),
                           (13, entry['payable']), (15, tds), (16, net)):
            v_sums[col] += value
        write_row(vendor_ws, r, [
            vendor.vendor_code, vendor.name, vendor.gst_number, vendor.pan_number, vendor.bank_account_name,
            vendor.bank_name, str(vendor.bank_account_number or ''), vendor.bank_ifsc, vendor.upi_id,
            entry['count'], float(entry['taxable']), float(entry['gst']), float(entry['payable']),
            float(tds_percent), float(tds), float(net),
        ], money_cols=(11, 12, 13, 15, 16), text_cols=(7,))
    write_total(vendor_ws, len(entries) + 2, v_sums, (11, 12, 13, 15, 16))
    vendor_ws.freeze_panes = 'C2'
    widths(vendor_ws, [14, 30, 18, 13, 24, 22, 20, 13, 20, 13, 14, 12, 15, 8, 13, 18])

    # ---- GST sheet
    g_cols = ['GST rate %', 'Taxable value (customer)', 'GST collected from customers',
              'GST charged by vendors', 'Net GST to account for']
    header(gst_ws, 1, g_cols)
    by_rate = {}
    for _, fin in records:
        for line in fin['lines']:
            b = by_rate.setdefault(line['rate'], [ZERO, ZERO, ZERO])
            b[0] += line['base']
            b[1] += line['gst']
            b[2] += line['vendor_gst']
    g_sums = {2: ZERO, 3: ZERO, 4: ZERO, 5: ZERO}
    for r, (rate, (base, gst, vgst)) in enumerate(sorted(by_rate.items()), 2):
        for col, value in ((2, base), (3, gst), (4, vgst), (5, gst - vgst)):
            g_sums[col] += value
        write_row(gst_ws, r, [float(rate), float(base), float(gst), float(vgst), float(gst - vgst)],
                  money_cols=(2, 3, 4, 5))
    write_total(gst_ws, len(by_rate) + 2, g_sums, (2, 3, 4, 5))
    widths(gst_ws, [14, 26, 28, 24, 24])

    # ---- Summary sheet
    summary_ws['A1'] = 'eWellness - ' + title_note
    summary_ws['A1'].font = Font(bold=True, size=16, color='1B2559')
    meta = [
        ('Period', f"{start.strftime('%d %b %Y')} to {end.strftime('%d %b %Y')}"),
        ('Generated on', timezone.localtime().strftime('%d %b %Y, %H:%M')),
        ('Generated by', common.person_name(user)),
        ('Appointments included', len(records)),
        ('Vendors to pay', len(entries)),
    ]
    for i, (label, value) in enumerate(meta, 3):
        summary_ws.cell(row=i, column=1, value=label).font = bold
        summary_ws.cell(row=i, column=2, value=value).alignment = Alignment(horizontal='left')
    row = 9
    summary_ws.cell(row=row, column=1, value='Amounts').font = Font(bold=True, size=12, color='1B2559')
    lines = [
        ('Collected from customers (incl. GST)', collected),
        ('Gross payable to vendors', v_sums[13]),
        ('TDS to deduct', v_sums[15]),
        ('Net amount to transfer to vendors', v_sums[16]),
        ('Platform share (service fee, before GST)', platform_total),
        ('GST collected from customers', gst_total),
        ('GST charged by vendors', vendor_gst_total),
        ('Net GST to account for', net_gst_total),
    ]
    for i, (label, amount) in enumerate(lines, row + 1):
        summary_ws.cell(row=i, column=1, value=label)
        cell = summary_ws.cell(row=i, column=2, value=float(amount))
        cell.number_format = money_fmt
        cell.font = bold if 'Net amount' in label else Font()
    check_row = row + len(lines) + 2
    summary_ws.cell(row=check_row, column=1, value='Reconciliation checks').font = Font(bold=True, size=12, color='1B2559')
    checks = [
        ('Customer total - (vendor payable + platform share + net GST)',
         money(collected - appt_payable_total - platform_total - net_gst_total)),
        ('Appointments sheet vendor payable - Vendor sheet gross payable', money(appt_payable_total - v_sums[13])),
        ('Appointments sheet GST - GST sheet total', money(gst_total - g_sums[3])),
    ]
    for i, (label, diff) in enumerate(checks, check_row + 1):
        summary_ws.cell(row=i, column=1, value=label)
        cell = summary_ws.cell(row=i, column=2, value=float(diff))
        cell.number_format = money_fmt
        status = summary_ws.cell(row=i, column=3, value='OK' if diff == 0 else 'CHECK')
        status.font = bold
    note_row = check_row + len(checks) + 2
    summary_ws.cell(row=note_row, column=1, value=(
        "Vendor GST is taken from each test's GST setting. TDS is calculated on the vendor taxable value. "
        "All figures are calculated values, so they show in any spreadsheet viewer."))
    summary_ws.cell(row=note_row, column=1).alignment = Alignment(wrap_text=True)
    summary_ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=3)
    summary_ws.row_dimensions[note_row].height = 48
    widths(summary_ws, [58, 28, 12])

    buffer = BytesIO()
    wb.save(buffer)
    FinanceExport.objects.create(
        export_type='vendor_payables' if kind == 'payables' else 'collections', period_from=start, period_to=end,
        filters={k: v for k, v in params.items() if k != 'page'}, row_count=len(records), generated_by=user)
    common.log(user, 'finance.export', 'FinanceExport', '', f"{title_note} {start} to {end}", rows=len(records))
    stamp = f"{start:%Y%m%d}-{end:%Y%m%d}"
    name = f"ewellness-{'payout-' + payout.payout_ref if payout_id else kind}-{stamp}.xlsx"
    return buffer.getvalue(), name


def options():
    return {
        'vendors': [{'id': v.id, 'name': v.name, 'code': v.vendor_code}
                    for v in Vendor.objects.filter(approval_status=Vendor.APPROVAL_APPROVED).order_by('name')],
        'payout_statuses': common.choices(VendorPayout.STATUS_CHOICES),
        'payment_statuses': common.choices(Appointment.PAYMENT_CHOICES),
    }
