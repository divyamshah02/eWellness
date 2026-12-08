(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const form = document.getElementById('filters');
  const esc = EW.esc;

  const STATUS_LABELS = {};

  function bars(rows, nameKey, valueKey, extra) {
    if (!rows.length) return C.empty('No data in this period.');
    const max = Math.max.apply(null, rows.map(function (r) { return r[valueKey]; })) || 1;
    return rows.map(function (r) {
      return '<div class="c-bar"><div class="c-bar__top"><span>' + esc(r[nameKey]) + '</span><em>' + esc(extra ? extra(r) : r[valueKey]) + '</em></div><span class="c-bar__track"><i style="width:' + Math.max(4, Math.round(r[valueKey] / max * 100)) + '%"></i></span></div>';
    }).join('');
  }

  function group(title, items) {
    return '<p class="c-kpi-label">' + esc(title) + '</p>' + C.kpis(items);
  }

  const QUEUE_ICONS = { test: 'bi-clipboard2-pulse', vendor: 'bi-buildings', batch: 'bi-cloud-arrow-up' };

  function queueLink(item) {
    if (item.kind === 'test') return root.dataset.vendorsUrl + '?tab=tests&test=' + item.id;
    if (item.kind === 'vendor') return root.dataset.vendorsUrl + '?vendor=' + item.id;
    return root.dataset.approvalsUrl + '?batch=' + item.id;
  }

  function renderApprovals(q) {
    const card = document.getElementById('approvals-card');
    if (!q) { card.hidden = true; return; }
    card.hidden = false;
    document.getElementById('approvals-count').textContent = q.total || '';
    const box = document.getElementById('approvals');
    if (!q.items.length) { box.innerHTML = C.empty('Nothing is waiting for approval.', 'bi-patch-check'); return; }
    box.innerHTML = q.items.map(function (i) {
      return '<a class="c-queue__row" href="' + esc(queueLink(i)) + '">' +
        '<span class="c-queue__icon" aria-hidden="true"><i class="bi ' + QUEUE_ICONS[i.kind] + '"></i></span>' +
        '<span class="c-queue__main"><b>' + esc(i.title) + '</b><small>' + esc(i.subtitle) + '</small>' + (i.detail ? '<em>' + esc(i.detail) + '</em>' : '') + '</span>' +
        '<span class="c-queue__tag">' + esc(i.tag) + '</span>' +
        '<span class="c-queue__when">' + esc(C.dateTime(i.at)) + '</span>' +
        '<i class="bi bi-chevron-right c-queue__go" aria-hidden="true"></i></a>';
    }).join('') + (q.total > q.items.length ? '<a class="c-queue__more" href="' + esc(root.dataset.approvalsUrl) + '">and ' + (q.total - q.items.length) + ' more in Approvals</a>' : '');
  }

  function render(d) {
    renderApprovals(d.approvals);
    const k = d.kpis;
    const ops = [
      { label: 'Bookings', value: k.bookings, icon: 'bi-calendar2-check', href: root.dataset.appointmentsUrl },
      { label: 'Completed', value: k.completed, icon: 'bi-check2-circle' },
      { label: 'Cancelled / no-show', value: k.cancelled, icon: 'bi-x-circle' },
      { label: 'Today\'s visits', value: k.today, icon: 'bi-clock-history', href: root.dataset.appointmentsUrl + '?date_from=' + C.today() + '&date_to=' + C.today() },
      { label: 'Waiting for care center', value: k.awaiting_vendor, icon: 'bi-hourglass-split', alert: k.awaiting_vendor > 0, href: root.dataset.appointmentsUrl + '?status=awaiting_vendor' },
      { label: 'Reports pending', value: k.reports_pending, icon: 'bi-file-earmark-medical', alert: k.reports_pending > 0, href: root.dataset.appointmentsUrl + '?report_status=pending' },
      { label: 'New customers', value: k.new_customers, icon: 'bi-person-plus' },
      { label: 'Active vendors', value: k.active_vendors, icon: 'bi-buildings' },
    ];
    let html = group('Operations', ops);
    if (d.can_finance) {
      html += group('Money', [
        { label: 'Collected', value: C.money(k.collected), icon: 'bi-wallet2' },
        { label: 'Refunded', value: C.money(k.refunded), icon: 'bi-arrow-counterclockwise' },
        { label: 'To pay vendors', value: C.money(k.to_pay_vendors), icon: 'bi-send', href: root.dataset.financeUrl },
      ]);
    }
    document.getElementById('kpis').innerHTML = html;

    const total = d.trend.reduce(function (s, t) { return s + t.bookings; }, 0);
    const max = Math.max.apply(null, d.trend.map(function (t) { return t.bookings; })) || 1;
    document.getElementById('trend-note').textContent = C.date(d.period.from) + ' to ' + C.date(d.period.to);
    document.getElementById('trend').innerHTML = !total ? C.empty('No bookings in this period.', 'bi-bar-chart') :
      '<div class="c-chart"><span class="c-chart__max">' + max + '</span><div class="c-bars" role="img" aria-label="Bookings per day">' + d.trend.map(function (t) {
        return '<span style="height:' + Math.max(2, Math.round(t.bookings / max * 100)) + '%" title="' + esc(C.date(t.date) + ': ' + t.bookings + ' bookings' + (d.can_finance ? ', ' + C.money(t.collected) : '')) + '"></span>';
      }).join('') + '</div><div class="c-chart__axis"><span>' + esc(C.date(d.period.from)) + '</span><span>' + esc(C.date(d.period.to)) + '</span></div></div>';

    const a = d.attention;
    const links = [
      ['Tests awaiting approval', a.pending_tests, root.dataset.approvalsUrl],
      ['Vendors awaiting approval', a.pending_vendors, root.dataset.approvalsUrl],
      ['Data uploads awaiting approval', a.pending_batches, root.dataset.approvalsUrl],
      ['Bookings waiting for care center', a.awaiting_vendor, root.dataset.appointmentsUrl + '?status=awaiting_vendor'],
      ['Reports pending', a.reports_pending, root.dataset.appointmentsUrl + '?report_status=pending'],
      ['Refunds pending', a.refunds_pending, root.dataset.appointmentsUrl + '?payment_status=refund_pending'],
    ];
    if (a.draft_payouts !== undefined) links.push(['Draft payouts to release', a.draft_payouts, root.dataset.financeUrl]);
    document.getElementById('attention').innerHTML = links.map(function (l) {
      return '<a href="' + l[2] + '" class="' + (l[1] ? '' : 'is-zero') + '">' + esc(l[0]) + '<b>' + l[1] + '</b></a>';
    }).join('');

    const statuses = Object.keys(d.by_status).map(function (s) { return { name: STATUS_LABELS[s] || s.replace(/_/g, ' '), n: d.by_status[s] }; });
    document.getElementById('by-status').innerHTML = bars(statuses, 'name', 'n');
    document.getElementById('by-category').innerHTML = bars(d.by_category, 'name', 'count');
    document.getElementById('top-vendors').innerHTML = bars(d.top_vendors, 'name', 'bookings', function (r) {
      return r.bookings + (r.collected !== undefined ? ' / ' + C.money(r.collected) : '');
    });

    document.getElementById('recent').innerHTML = C.table([
      { label: 'Reference', render: function (r) { return '<b>' + esc(r.reference) + '</b>'; } },
      { label: 'Customer', key: 'customer' },
      { label: 'Vendor', key: 'vendor' },
      { label: 'Visit', render: function (r) { return C.date(r.date); } },
      { label: 'Status', render: function (r) { return C.badge(r.status, r.status_label); } },
      { label: 'Total', num: true, render: function (r) { return C.money(r.total); } },
    ], d.recent, { empty: 'No bookings in this period.' });
  }

  async function load() {
    const res = await C.get(api, 'overview', C.readFilters(form));
    if (!res.success) { document.getElementById('kpis').innerHTML = C.empty(res.error || 'Could not load the dashboard.', 'bi-exclamation-circle'); return; }
    render(res.data);
  }

  async function init() {
    const opt = await C.get(api, 'options');
    const o = opt.success ? opt.data : { statuses: [], categories: [], vendors: [] };
    o.statuses.forEach(function (s) { STATUS_LABELS[s.value] = s.label; });
    form.innerHTML =
      C.dateF('date_from', 'From', C.daysAgo(29)) + C.dateF('date_to', 'To', C.today()) +
      C.sel('vendor', 'Vendor', C.options(o.vendors, 'id', 'name')) +
      C.sel('category', 'Category', C.options(o.categories)) +
      C.sel('status', 'Status', C.options(o.statuses)) + C.resetBtn();
    C.bindFilters(form, load);
    load();
  }
  init();
})();
