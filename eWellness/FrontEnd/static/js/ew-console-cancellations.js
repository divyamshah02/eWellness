(function () {
  const root = document.getElementById('page');
  if (!root) return;
  const api = root.dataset.api;
  const form = document.getElementById('filters');
  const listEl = document.getElementById('list');
  const esc = EW.esc;
  const state = { state: 'pending', page: 1 };

  const TITLES = { pending: 'Pending refunds', completed: 'Refunded', none: 'No refund due', '': 'All cancellations' };
  const BY = [{ value: 'customer', label: 'Customer' }, { value: 'vendor', label: 'Care center' }, { value: 'staff', label: 'Staff' }];
  const TONE = { pending: 'pending', completed: 'completed', none: 'none', failed: 'failed' };

  async function counts() {
    const r = await C.get(api, 'summary');
    if (!r.success) return;
    const d = r.data;
    document.getElementById('counts').innerHTML = C.kpis([
      { label: 'Refunds waiting', value: d.pending_count, alert: d.pending_count > 0, icon: 'bi-hourglass-split' },
      { label: 'Amount to refund', value: C.money(d.pending_amount), alert: d.pending_amount > 0, icon: 'bi-cash-coin' },
      { label: 'Refunded this month', value: C.money(d.completed_month_amount), icon: 'bi-check-circle' },
      { label: 'Cancelled this month', value: d.cancelled_month, note: d.charges_month > 0 ? C.money(d.charges_month) + ' in charges kept' : '', icon: 'bi-x-octagon' },
    ]);
  }

  function filters() {
    return C.search('Booking, customer, care center') + C.sel('cancelled_by', 'Cancelled by', C.options(BY)) +
      C.dateF('date_from', 'Cancelled from') + C.dateF('date_to', 'Cancelled to') + C.resetBtn();
  }

  function action(r) {
    if (r.state === 'pending') {
      return '<button type="button" class="c-btn c-btn--green" data-complete="' + r.id + '">Mark refund completed</button>';
    }
    if (r.state === 'completed') {
      return '<span class="sub">' + (r.transaction_ref ? 'Ref ' + esc(r.transaction_ref) + '<br>' : '') +
        esc(r.completed_at ? C.date(r.completed_at) : '') + (r.completed_by ? ' by ' + esc(r.completed_by) : '') + '</span>';
    }
    return '<span class="sub">-</span>';
  }

  async function load() {
    listEl.innerHTML = C.skeleton(240);
    const params = C.readFilters(form);
    params.page = state.page;
    if (state.state) params.state = state.state;
    const res = await C.get(api, 'listing', params);
    if (!res.success) { listEl.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    listEl.innerHTML = C.table([
      { label: 'Booking', render: function (r) { return '<b>' + esc(r.reference) + '</b><span class="sub">' + esc(r.customer) + ' &middot; ' + esc(r.customer_mobile) + '</span>'; } },
      { label: 'Care center', render: function (r) { return esc(r.vendor) + '<span class="sub">' + esc(r.category) + ' &middot; ' + esc(C.date(r.visit_date)) + ', ' + esc(r.visit_time) + '</span>'; } },
      { label: 'Cancelled', render: function (r) {
        return esc(C.dateTime(r.cancelled_at)) + '<span class="sub">By ' + esc(r.cancelled_by) + (r.cancelled_by_role === 'staff' && r.cancelled_by_name ? ' (' + esc(r.cancelled_by_name) + ')' : '') +
          (r.reason ? ' &middot; ' + esc(r.reason) : '') + '</span>';
      } },
      { label: 'Paid', num: true, render: function (r) { return C.money2(r.paid); } },
      { label: 'Charge kept', num: true, render: function (r) { return r.charge > 0 ? C.money2(r.charge) : '-'; } },
      { label: 'Refund', num: true, render: function (r) { return r.refund_amount > 0 ? C.money2(r.refund_amount) : '-'; } },
      { label: 'Status', render: function (r) { return C.badge(TONE[r.state] || 'inactive', r.state_label); } },
      { label: '', render: action },
    ], d.rows, { empty: state.state === 'pending' ? 'No refunds are waiting. Everything is paid back.' : 'No cancellations match.' });
    document.getElementById('pager').innerHTML = C.pager(d, 'cancellations');
  }

  function complete(id) {
    C.prompt('Mark refund completed', [
      { name: 'reference', label: 'Bank, UPI or gateway reference (optional)', full: true },
    ], 'Mark completed', function (v) {
      return C.post(api, 'complete-refund', { reference: v.reference || '' }, { appointment_id: id });
    }, function () { EW.toast('Refund marked completed. The customer can see it on their account.'); counts(); load(); });
  }

  document.getElementById('tabs').addEventListener('click', function (e) {
    const b = e.target.closest('[data-state]');
    if (!b) return;
    state.state = b.dataset.state; state.page = 1;
    C.$$('[data-state]', e.currentTarget).forEach(function (t) { t.classList.toggle('is-active', t === b); });
    document.getElementById('list-title').textContent = TITLES[state.state];
    load();
  });
  document.getElementById('pager').addEventListener('click', function (e) {
    const b = e.target.closest('[data-page]');
    if (b && !b.disabled) { state.page = Number(b.dataset.page); load(); }
  });
  listEl.addEventListener('click', function (e) {
    const b = e.target.closest('[data-complete]');
    if (b) complete(b.dataset.complete);
  });

  form.innerHTML = filters();
  C.bindFilters(form, function () { state.page = 1; load(); });
  counts();
  load();
})();
