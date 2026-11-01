(function () {
  'use strict';
  const root = document.getElementById('fin');
  const esc = EW.esc;
  const V = EW.v;
  const state = { view: 'payouts', page: 1 };
  const els = {
    kpis: document.getElementById('fin-kpis'), banner: document.getElementById('fin-banner'), tabs: document.getElementById('fin-tabs'),
    q: document.getElementById('fl-q'), status: document.getElementById('fl-status'), from: document.getElementById('fl-from'), to: document.getElementById('fl-to'),
    total: document.getElementById('fin-total'), list: document.getElementById('fin-list'), pager: document.getElementById('fin-pager'),
  };
  let seq = 0, statusReady = false;
  const detail = function (id) { return root.dataset.detailUrl.replace(/0\/?$/, id + '/'); };

  function kpi(label, value, icon) {
    return '<div class="v-kpi"><i class="bi ' + icon + '"></i><b>' + EW.rupee(value) + '</b><small>' + esc(label) + '</small></div>';
  }

  async function loadSummary() {
    const res = await EW.api(root.dataset.summary);
    if (!res.success) { els.kpis.innerHTML = V.error(res.error); return; }
    const s = res.data;
    els.kpis.innerHTML = kpi('To be settled', s.unsettled, 'bi-hourglass-split') + kpi('In process', s.in_process, 'bi-arrow-repeat') +
      kpi('Paid this month', s.paid_this_month, 'bi-cash-coin') + kpi('Total paid', s.paid_total, 'bi-wallet2') +
      kpi('On hold', s.on_hold, 'bi-pause-circle') + kpi('Upcoming (' + s.upcoming_count + ')', s.upcoming_value, 'bi-calendar2-check');
    els.banner.innerHTML = s.bank_ready ? '' :
      '<a class="v-banner" href="' + root.dataset.profileUrl + '"><i class="bi bi-bank"></i><div>Add your bank account or UPI ID in your profile so we can pay you.</div></a>';
  }

  function payoutRow(p) {
    return '<button type="button" class="v-card w-100 text-start border-0" data-payout="' + p.id + '">' +
      '<div class="v-card__body"><strong>' + esc(p.ref) + '</strong><span class="meta">' + esc(p.period) + ' &middot; ' + p.appointments + ' appointments</span>' +
      (p.paid_at ? '<span class="meta">Paid ' + esc(p.paid_at) + (p.utr ? ' &middot; UTR ' + esc(p.utr) : '') + '</span>' : '') + '</div>' +
      '<div class="v-card__side">' + V.badge(p.status_label, p.status) + '<span>' + EW.rupee(p.net) + '</span></div></button>';
  }

  function earningRow(a) {
    return '<a class="v-card" href="' + detail(a.id) + '"><div class="v-card__date"><b>' + esc(a.day) + '</b><small>' + esc(a.month) + '</small></div>' +
      '<div class="v-card__body"><strong>' + esc(a.services.slice(0, 2).join(', ') || a.category) + '</strong>' +
      '<span class="meta">' + esc(a.reference) + ' &middot; ' + esc(a.patient_name) + '</span></div>' +
      '<div class="v-card__side"><span>' + EW.rupee(a.payable) + '</span>' +
      (a.settled ? '<span class="meta">' + esc(a.payout_ref) + '</span>' : V.badge('Pending', 'pending')) + '</div></a>';
  }

  async function load() {
    const mine = ++seq;
    els.list.innerHTML = V.skeleton(4);
    els.total.innerHTML = '';
    const payouts = state.view === 'payouts';
    const res = await EW.api((payouts ? root.dataset.payouts : root.dataset.earnings) + '?' + V.qs({
      page: state.page, q: els.q.value.trim(), date_from: els.from.value, date_to: els.to.value,
      status: payouts ? els.status.value : '', settlement: payouts ? '' : els.status.value,
    }));
    if (mine !== seq) return;
    if (!res.success) { els.list.innerHTML = V.error(res.error); els.pager.innerHTML = ''; return; }
    const d = res.data;
    if (payouts) {
      els.list.innerHTML = d.payouts.length ? d.payouts.map(payoutRow).join('') : V.empty('bi-wallet2', 'No payouts match these filters.');
    } else {
      els.total.innerHTML = '<div class="v-total-bar"><span>Total for these filters</span><span>' + EW.rupee(d.filtered_total) + '</span></div>';
      els.list.innerHTML = d.earnings.length ? d.earnings.map(earningRow).join('') : V.empty('bi-receipt', 'No earnings match these filters.');
    }
    V.pager(els.pager, d, function (p) { state.page = p; load(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
    if (payouts && !statusReady) {
      statusReady = true;
      state.statuses = d.statuses;
    }
  }

  function setStatusOptions() {
    els.status.innerHTML = state.view === 'payouts'
      ? '<option value="">All statuses</option>' + V.options(state.statuses || [], '')
      : '<option value="">All earnings</option><option value="unsettled">Not settled yet</option><option value="settled">Settled</option>';
  }

  async function openPayout(id) {
    const m = V.modal('Payout', V.skeleton(2));
    const res = await EW.api(root.dataset.payout + '?payout_id=' + id);
    const bodyEl = m.el.querySelector('.modal-body');
    if (!res.success) { bodyEl.innerHTML = V.error(res.error); return; }
    const p = res.data;
    const r = function (l, v, total) { return '<div class="v-row' + (total ? ' is-total' : '') + '"><span>' + l + '</span><b>' + v + '</b></div>'; };
    bodyEl.innerHTML = '<div class="mb-3">' + V.badge(p.status_label, p.status) + ' <span class="ms-2 fw-bold">' + esc(p.ref) + '</span></div><div class="v-rows">' +
      r('Period', esc(p.period)) + r('Appointments', p.appointments) + r('Gross payable', EW.rupee(p.gross)) +
      (Number(p.event_expenses) ? r('Event expenses', '- ' + EW.rupee(p.event_expenses)) : '') +
      (Number(p.refund_adjustments) ? r('Refund adjustments', '- ' + EW.rupee(p.refund_adjustments)) : '') +
      r('TDS', '- ' + EW.rupee(p.tds)) + r('Net payout', EW.rupee(p.net), true) +
      (p.paid_at ? r('Paid on', esc(p.paid_at)) : '') + (p.utr ? r('UTR', esc(p.utr)) : '') + (p.mode ? r('Mode', esc(p.mode)) : '') +
      (p.invoice_number ? r('Invoice', esc(p.invoice_number)) : '') + '</div>' +
      (p.notes ? '<p class="v-help">' + esc(p.notes) + '</p>' : '') +
      '<h3 class="h6 fw-bold mt-3">Appointments in this payout</h3><div class="v-list">' + p.appointment_rows.map(earningRow).join('') + '</div>';
  }

  els.tabs.addEventListener('click', function (e) {
    const b = e.target.closest('[data-view]');
    if (!b) return;
    state.view = b.dataset.view; state.page = 1;
    els.tabs.querySelectorAll('.filter-chip').forEach(function (c) {
      const on = c === b; c.classList.toggle('is-active', on); c.setAttribute('aria-selected', on);
    });
    els.q.value = ''; els.from.value = ''; els.to.value = '';
    setStatusOptions(); load();
  });
  els.list.addEventListener('click', function (e) {
    const b = e.target.closest('[data-payout]');
    if (b) openPayout(b.dataset.payout);
  });
  const reset = function () { state.page = 1; load(); };
  els.q.addEventListener('input', V.debounce(reset, 350));
  [els.status, els.from, els.to].forEach(function (el) { el.addEventListener('change', reset); });

  els.status.innerHTML = '<option value="">All statuses</option>';
  loadSummary();
  load().then(setStatusOptions);
})();
