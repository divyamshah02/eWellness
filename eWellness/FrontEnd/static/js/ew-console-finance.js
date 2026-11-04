(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const form = document.getElementById('filters');
  const view = document.getElementById('view');
  const esc = EW.esc;
  const state = { tab: 'payables', page: 1, selected: {}, options: { vendors: [] } };

  // ---------- filters
  function vendorPicker(vendors) {
    return '<div class="c-f"><label>Vendors</label><div class="dropdown">' +
      '<button type="button" class="form-select text-start" data-bs-toggle="dropdown" data-bs-auto-close="outside" id="vp-label">All vendors</button>' +
      '<div class="dropdown-menu p-2" style="max-height:300px;overflow:auto;min-width:260px">' +
      '<input type="search" class="form-control form-control-sm mb-2" id="vp-search" placeholder="Search vendor">' +
      '<div id="vp-list">' + vendors.map(function (v) {
        return '<label class="d-flex gap-2 align-items-center py-1 small" data-name="' + esc(v.name.toLowerCase()) + '"><input type="checkbox" class="form-check-input mt-0" value="' + v.id + '"> ' + esc(v.name) + ' <span class="text-muted">' + esc(v.code || '') + '</span></label>';
      }).join('') + '</div></div></div><input type="hidden" data-f="vendor" id="vp-value"></div>';
  }

  function bindVendorPicker() {
    const list = document.getElementById('vp-list'), val = document.getElementById('vp-value'), label = document.getElementById('vp-label');
    list.addEventListener('change', function () {
      const ids = C.$$('input:checked', list).map(function (i) { return i.value; });
      val.value = ids.join(',');
      label.textContent = ids.length ? ids.length + ' vendor' + (ids.length > 1 ? 's' : '') + ' selected' : 'All vendors';
      val.dispatchEvent(new Event('input', { bubbles: true }));
    });
    document.getElementById('vp-search').addEventListener('input', function (e) {
      const q = e.target.value.toLowerCase();
      C.$$('label', list).forEach(function (l) { l.style.display = l.dataset.name.indexOf(q) >= 0 ? '' : 'none'; });
    });
    form.querySelector('[data-reset]').addEventListener('click', function () {
      C.$$('input:checked', list).forEach(function (i) { i.checked = false; });
      val.value = ''; label.textContent = 'All vendors';
    });
  }

  function presetButtons() {
    return '<div class="c-f c-f--wide"><label>Quick period</label><div class="d-flex gap-1 flex-wrap">' + [
      ['this', 'This month'], ['last', 'Last month'], ['7', 'Last 7 days'], ['30', 'Last 30 days'], ['fy', 'This financial year'],
    ].map(function (p) { return '<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-preset="' + p[0] + '">' + p[1] + '</button>'; }).join('') + '</div></div>';
  }

  function setPeriod(from, to) {
    form.querySelector('[data-f="date_from"]').value = from;
    form.querySelector('[data-f="date_to"]').value = to;
    reload();
  }

  function filters() {
    const f = C.readFilters(form);
    if (f.payout_status) { f.status_payout = f.payout_status; delete f.payout_status; }
    return f;
  }

  // ---------- views
  function exportUrl(kind, extra) {
    const f = filters();
    delete f.status_payout;
    return root.dataset.exportUrl + C.qs(Object.assign(f, { kind: kind }, extra || {}));
  }

  function exportBtn(kind, label) {
    return '<button type="button" class="c-btn c-btn--green" data-export="' + kind + '"><i class="bi bi-file-earmark-excel"></i> ' + esc(label) + '</button>';
  }

  async function renderOverview() {
    const p = filters(); delete p.status_payout;
    const [s, g] = await Promise.all([C.get(api, 'summary', p), C.get(api, 'gst', p)]);
    if (!s.success) { view.innerHTML = C.empty(s.error, 'bi-exclamation-circle'); return; }
    const d = s.data, t = d.completed_totals;
    let h = C.kpis([
      { label: 'Bookings in period', value: d.appointments, note: d.completed + ' completed' },
      { label: 'Collected from customers', value: C.money(d.collected) },
      { label: 'Refunded', value: C.money(d.refunded) },
      { label: 'Completed value (incl. GST)', value: C.money(t.total) },
      { label: 'Payable to vendors', value: C.money(t.vendor_payable), note: 'Completed visits' },
      { label: 'Still to pay vendors', value: C.money(d.to_pay_vendors), alert: d.to_pay_vendors > 0 },
      { label: 'Already in payouts', value: C.money(d.already_in_payouts) },
      { label: 'Platform share', value: C.money(t.platform_share), note: 'Before GST' },
      { label: 'Net GST to remit', value: C.money(t.net_gst), note: 'Collected minus vendor GST' },
    ]);
    h += '<section class="c-card"><div class="c-card__head"><h2>How a completed booking value is split</h2></div>' + C.table([
      { label: 'Component', key: 'name' }, { label: 'Amount', num: true, render: function (r) { return C.money2(r.v); } },
    ], [
      { name: 'Vendor taxable value', v: t.vendor_taxable }, { name: 'GST charged by vendors', v: t.vendor_gst },
      { name: 'Vendor payable (total to vendors)', v: t.vendor_payable }, { name: 'Platform share', v: t.platform_share },
      { name: 'Net GST (collected minus vendor GST)', v: t.net_gst }, { name: 'Customer total', v: t.total },
    ]) + '</section>';
    h += '<section class="c-card"><div class="c-card__head"><h2>GST summary by rate</h2></div>' + (g.success ? C.table([
      { label: 'GST rate', render: function (r) { return r.rate + '%'; } },
      { label: 'Taxable value', num: true, render: function (r) { return C.money2(r.taxable); } },
      { label: 'GST collected', num: true, render: function (r) { return C.money2(r.gst_collected); } },
      { label: 'GST charged by vendors', num: true, render: function (r) { return C.money2(r.vendor_gst); } },
      { label: 'Net GST', num: true, render: function (r) { return C.money2(r.net_gst); } },
    ], g.data, { empty: 'No completed bookings in this period.' }) : C.empty(g.error)) + '</section>';
    view.innerHTML = h;
  }

  async function renderAppointments() {
    const p = filters(); delete p.status_payout; p.page = state.page;
    view.innerHTML = C.skeleton(260);
    const res = await C.get(api, 'appointments', p);
    if (!res.success) { view.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data, t = d.totals;
    view.innerHTML = '<section class="c-card"><div class="c-card__head"><h2>' + d.total + ' appointments</h2>' + exportBtn('appointments', 'Download Excel') + '</div>' +
      C.table([
        { label: 'Reference', render: function (r) { return '<b>' + esc(r.reference) + '</b><span class="sub">' + esc(r.patient) + '</span>'; } },
        { label: 'Visit', render: function (r) { return C.date(r.date); } },
        { label: 'Vendor', render: function (r) { return esc(r.vendor) + '<span class="sub">' + esc(r.category) + '</span>'; } },
        { label: 'Status', render: function (r) { return C.badge(r.status, r.status_label); } },
        { label: 'Payment', render: function (r) { return C.badge(r.payment_status, r.payment_label); } },
        { label: 'Customer total', num: true, render: function (r) { return C.money2(r.total); } },
        { label: 'Refunded', num: true, render: function (r) { return C.money2(r.refunded); } },
        { label: 'Vendor payable', num: true, render: function (r) { return C.money2(r.vendor_payable); } },
        { label: 'Platform share', num: true, render: function (r) { return C.money2(r.platform_share); } },
        { label: 'Net GST', num: true, render: function (r) { return C.money2(r.net_gst); } },
        { label: 'Settlement', render: function (r) { return C.badge(r.settlement) + (r.payout_ref ? '<span class="sub">' + esc(r.payout_ref) + '</span>' : ''); } },
      ], d.rows, {
        foot: '<td colspan="5">Totals for all ' + d.total + ' rows</td><td class="num">' + C.money2(t.total) + '</td><td class="num">' + C.money2(t.refunded) + '</td><td class="num">' + C.money2(t.vendor_payable) + '</td><td class="num">' + C.money2(t.platform_share) + '</td><td class="num">' + C.money2(t.net_gst) + '</td><td></td>',
      }) + C.pager(d, 'appointments') + '</section>';
  }

  async function renderPayables() {
    const p = filters(); delete p.status_payout;
    view.innerHTML = C.skeleton(260);
    const res = await C.get(api, 'payables', p);
    if (!res.success) { view.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data, t = d.totals;
    state.payables = d.rows;
    view.innerHTML = '<section class="c-card"><div class="c-card__head"><div><h2>What to pay each vendor</h2><span class="text-muted small">' + C.date(d.period.from) + ' to ' + C.date(d.period.to) +
      ' &middot; completed visits not yet in a payout</span></div><div class="d-flex gap-2 flex-wrap">' + exportBtn('payables', 'Reconciled Excel for this period') +
      '<button type="button" class="c-btn" id="make-payouts"><i class="bi bi-cash-coin"></i> Create payouts for selected</button></div></div>' +
      C.table([
        { label: 'Select', headHtml: '<input type="checkbox" class="form-check-input" id="sel-all" aria-label="Select all">', render: function (r) { return '<input type="checkbox" class="form-check-input pick" value="' + r.vendor_id + '" aria-label="Select ' + esc(r.vendor) + '">'; } },
        { label: 'Vendor', render: function (r) { return '<b>' + esc(r.vendor) + '</b><span class="sub">' + esc(r.vendor_code) + (r.gst_number ? ' &middot; GST ' + esc(r.gst_number) : ' &middot; Not GST registered') + '</span>'; } },
        { label: 'Bookings', num: true, key: 'appointments' },
        { label: 'Customer total', num: true, render: function (r) { return C.money2(r.customer_total); } },
        { label: 'Taxable value', num: true, render: function (r) { return C.money2(r.taxable); } },
        { label: 'GST', num: true, render: function (r) { return C.money2(r.gst); } },
        { label: 'Gross payable', num: true, render: function (r) { return C.money2(r.gross_payable); } },
        { label: 'TDS', num: true, render: function (r) { return C.money2(r.tds) + '<span class="sub">' + r.tds_percent + '%</span>'; } },
        { label: 'Net to pay', num: true, render: function (r) { return '<b>' + C.money2(r.net_payable) + '</b>'; } },
        { label: 'Platform share', num: true, render: function (r) { return C.money2(r.platform_share); } },
        { label: 'Net GST', num: true, render: function (r) { return C.money2(r.net_gst); } },
        { label: 'Bank', render: function (r) { return r.bank_ready ? C.badge('active', 'Ready') : C.badge('pending', 'Missing'); } },
      ], d.rows, {
        empty: 'Nothing to pay in this period. Either every completed visit is already in a payout, or no visits were completed.',
        foot: '<td></td><td>Total</td><td class="num">' + t.appointments + '</td><td class="num">' + C.money2(t.customer_total) + '</td><td class="num">' + C.money2(t.taxable) + '</td><td class="num">' + C.money2(t.gst) + '</td><td class="num">' + C.money2(t.gross_payable) + '</td><td class="num">' + C.money2(t.tds) + '</td><td class="num">' + C.money2(t.net_payable) + '</td><td class="num">' + C.money2(t.platform_share) + '</td><td class="num">' + C.money2(t.net_gst) + '</td><td></td>',
      }) + '</section>';
  }

  async function renderPayouts() {
    const f = filters();
    const p = { date_from: f.date_from, date_to: f.date_to, vendor: f.vendor, q: f.q, status: f.status_payout, page: state.page };
    view.innerHTML = C.skeleton(260);
    const res = await C.get(api, 'payouts', p);
    if (!res.success) { view.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    view.innerHTML = '<section class="c-card"><div class="c-card__head"><h2>' + d.total + ' payout batches</h2><span class="text-muted small">Open amount: <b>' + C.money2(d.open_amount) + '</b></span></div>' +
      C.table([
        { label: 'Payout', render: function (r) { return '<b>' + esc(r.ref) + '</b><span class="sub">Created ' + C.date(r.created_at) + '</span>'; } },
        { label: 'Vendor', render: function (r) { return esc(r.vendor) + '<span class="sub">' + esc(r.vendor_code) + '</span>'; } },
        { label: 'Period', render: function (r) { return C.date(r.period_from) + ' to ' + C.date(r.period_to); } },
        { label: 'Bookings', num: true, key: 'appointments' },
        { label: 'Gross', num: true, render: function (r) { return C.money2(r.vendor_payable); } },
        { label: 'TDS', num: true, render: function (r) { return C.money2(r.tds); } },
        { label: 'Net', num: true, render: function (r) { return '<b>' + C.money2(r.net_payable) + '</b>'; } },
        { label: 'Status', render: function (r) { return C.badge(r.status, r.status_label) + (r.utr ? '<span class="sub">UTR ' + esc(r.utr) + '</span>' : ''); } },
      ], d.rows, { rowKey: 'id', empty: 'No payout batches yet.' }) + C.pager(d, 'payouts') + '</section>';
  }

  const RENDER = { payables: renderPayables, overview: renderOverview, appointments: renderAppointments, payouts: renderPayouts };
  function reload() { state.page = 1; RENDER[state.tab](); }

  // ---------- payout detail and actions
  async function openPayout(id) {
    const m = C.modal('Payout', C.skeleton(260), { size: 'modal-xl' });
    const res = await C.get(api, 'payout-detail', { payout_id: id });
    if (!res.success) { m.setBody(C.empty(res.error)); return; }
    const d = res.data;
    const ACTIONS = { approve: ['Approve', 'c-btn--green'], hold: ['Put on hold', 'c-btn--ghost'], cancel: ['Cancel payout', 'c-btn--red'], pay: ['Mark as paid', ''] };
    let h = C.dl([
      ['Payout', d.ref], ['Status', C.badge(d.status, d.status_label), true], ['Vendor', d.vendor + ' (' + d.vendor_code + ')'],
      ['Period', C.date(d.period_from) + ' to ' + C.date(d.period_to)], ['Bookings', d.appointments], ['Customer collected', C.money2(d.customer_collected)],
      ['Gross payable', C.money2(d.vendor_payable)], ['TDS', C.money2(d.tds)], ['Net to pay', C.money2(d.net_payable)], ['Platform share', C.money2(d.platform_share)],
      d.utr ? ['UTR', d.utr] : null, d.paid_at ? ['Paid on', C.date(d.paid_at)] : null, d.payment_mode ? ['Mode', d.payment_mode] : null,
    ]);
    h += '<h3 class="c-section">Pay to</h3>' + C.dl([['Account holder', d.bank.holder], ['Bank', d.bank.bank], ['Account number', d.bank.account], ['IFSC', d.bank.ifsc], ['UPI', d.bank.upi]]);
    if (d.notes) h += '<div class="c-note">' + esc(d.notes) + '</div>';
    h += '<h3 class="c-section">Bookings in this payout</h3>' + C.table([
      { label: 'Reference', key: 'reference' }, { label: 'Visit', render: function (r) { return C.date(r.date); } }, { label: 'Patient', key: 'patient' },
      { label: 'Taxable', num: true, render: function (r) { return C.money2(r.vendor_taxable); } }, { label: 'GST', num: true, render: function (r) { return C.money2(r.vendor_gst); } },
      { label: 'Payable', num: true, render: function (r) { return C.money2(r.vendor_payable); } },
    ], d.rows);
    h += '<div class="d-flex gap-2 flex-wrap mt-3">' + exportBtn('payables', 'Download this payout as Excel').replace('data-export="payables"', 'data-payout-export="' + d.id + '"') +
      d.actions.map(function (a) { return '<button type="button" class="c-btn ' + ACTIONS[a][1] + '" data-act="' + a + '">' + ACTIONS[a][0] + '</button>'; }).join('') + '</div>';
    m.setBody(h);

    m.body.addEventListener('click', function (e) {
      const ex = e.target.closest('button[data-payout-export]');
      if (ex) { C.download(root.dataset.exportUrl + C.qs({ payout_id: d.id }), ex); return; }
      const b = e.target.closest('[data-act]');
      if (!b) return;
      const act = b.dataset.act;
      const specs = act === 'pay' ? [
        { name: 'utr', label: 'Bank reference (UTR)', required: true, full: true },
        { name: 'payment_mode', label: 'Mode', type: 'select', options: ['NEFT', 'IMPS', 'RTGS', 'UPI', 'Cheque'] },
        { name: 'paid_on', label: 'Paid on', type: 'date', value: C.today() },
        { name: 'notes', label: 'Note', type: 'textarea', full: true },
      ] : [{ name: 'notes', label: act === 'cancel' ? 'Reason (the bookings go back to unsettled)' : 'Note', type: 'textarea', full: true }];
      C.prompt(ACTIONS[act][0] + ' ' + d.ref, specs, ACTIONS[act][0], function (v) {
        return C.post(api, 'payout-action', Object.assign({ action: act }, v), { payout_id: d.id });
      }, function () { m.hide(); EW.toast('Payout updated'); RENDER[state.tab](); });
    });
  }

  // ---------- events
  document.getElementById('tabs').addEventListener('click', function (e) {
    const b = e.target.closest('[data-tab]');
    if (!b) return;
    C.$$('[data-tab]', e.currentTarget).forEach(function (t) { t.classList.toggle('is-active', t === b); });
    state.tab = b.dataset.tab; state.page = 1;
    RENDER[state.tab]();
  });

  view.addEventListener('click', function (e) {
    const ex = e.target.closest('button[data-export]');
    if (ex) { C.download(exportUrl(ex.dataset.export), ex); return; }
    const pg = e.target.closest('[data-page]');
    if (pg && !pg.disabled) { state.page = Number(pg.dataset.page); RENDER[state.tab](); return; }
    const row = e.target.closest('tr[data-row]');
    if (row && state.tab === 'payouts') { openPayout(row.dataset.row); return; }
    if (e.target.id === 'make-payouts') makePayouts(e.target);
  });
  view.addEventListener('change', function (e) {
    if (e.target.id === 'sel-all') C.$$('.pick', view).forEach(function (c) { c.checked = e.target.checked; });
  });

  function makePayouts(btn) {
    const ids = C.$$('.pick:checked', view).map(function (c) { return Number(c.value); });
    if (!ids.length) { EW.toast('Tick at least one vendor first.'); return; }
    const rows = (state.payables || []).filter(function (r) { return ids.indexOf(r.vendor_id) >= 0; });
    const net = rows.reduce(function (s, r) { return s + r.net_payable; }, 0);
    const f = filters(); delete f.status_payout;
    C.formModal('Create payouts', [
      { name: 'notes', label: 'Note for these payouts (optional)', type: 'textarea', full: true },
    ], function (v) {
      return C.post(api, 'create-payouts', Object.assign({}, f, { vendor_ids: ids, notes: v.notes }));
    }, {
      size: 'modal-md', cta: 'Create ' + ids.length + ' payout' + (ids.length > 1 ? 's' : ''),
      onOpen: function (formEl) {
        formEl.insertAdjacentHTML('afterbegin', '<div class="c-full c-note">This groups the completed visits of <b>' + ids.length + ' vendor' + (ids.length > 1 ? 's' : '') + '</b> from ' + C.date(f.date_from) + ' to ' + C.date(f.date_to) +
          ' into draft payouts worth <b>' + C.money2(net) + '</b> net. You can approve and mark them paid from the Payout batches tab.</div>');
      },
      onDone: function (created) {
        EW.toast(created.length + ' payout' + (created.length > 1 ? 's' : '') + ' created');
        const tab = document.querySelector('[data-tab="payouts"]');
        tab.click();
      },
    });
  }

  // ---------- init
  async function init() {
    const [o, d] = await Promise.all([C.get(api, 'options'), C.get('console-dashboard-api', 'options')]);
    const opts = o.success ? o.data : { vendors: [], payout_statuses: [], payment_statuses: [] };
    const cats = d.success ? d.data.categories : [];
    const now = new Date();
    const fyStart = (now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1) + '-04-01';
    state.fyStart = fyStart;
    form.innerHTML =
      C.dateF('date_from', 'From', C.monthStart()) + C.dateF('date_to', 'To', C.today()) + presetButtons() +
      vendorPicker(opts.vendors) +
      C.sel('category', 'Category', C.options(cats)) +
      C.sel('payment_status', 'Payment status', C.options(opts.payment_statuses)) +
      C.sel('settlement', 'Settlement', '<option value="">Default for tab</option><option value="unsettled">Not yet in payout</option><option value="settled">In a payout</option><option value="paid">Paid to vendor</option>') +
      C.sel('payout_status', 'Payout status (batches)', C.options(opts.payout_statuses)) +
      C.search('Reference, patient, vendor') + C.resetBtn();
    bindVendorPicker();
    form.addEventListener('click', function (e) {
      const b = e.target.closest('[data-preset]');
      if (!b) return;
      const p = b.dataset.preset;
      if (p === 'this') setPeriod(C.monthStart(), C.today());
      else if (p === 'last') setPeriod(C.monthStart(-1), C.monthEnd(-1));
      else if (p === 'fy') setPeriod(state.fyStart, C.today());
      else setPeriod(C.daysAgo(Number(p) - 1), C.today());
    });
    C.bindFilters(form, reload);
    renderPayables();
  }
  init();
})();
