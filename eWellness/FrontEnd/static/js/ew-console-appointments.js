(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const form = document.getElementById('filters');
  const esc = EW.esc;
  let page = 1;
  let canFinance = false;
  let rows = [];

  const COLS = function () {
    const cols = [
      { label: 'Reference', render: function (r) { return '<b>' + esc(r.reference) + '</b><span class="sub">' + esc(C.dateTime(r.booked_at)) + '</span>'; } },
      { label: 'Customer', render: function (r) { return esc(r.customer) + '<span class="sub">' + esc(r.customer_mobile) + '</span>'; } },
      { label: 'Patient', key: 'patient' },
      { label: 'Vendor', render: function (r) { return esc(r.vendor) + '<span class="sub">' + esc(r.category) + '</span>'; } },
      { label: 'Tests', render: function (r) { return '<span style="max-width:220px;display:inline-block">' + esc(r.services) + '</span>'; } },
      { label: 'Visit', render: function (r) { return C.date(r.date) + '<span class="sub">' + esc(r.time) + '</span>'; } },
      { label: 'Status', render: function (r) { return C.badge(r.status, r.status_label); } },
      { label: 'Payment', render: function (r) { return C.badge(r.payment_status, r.payment_label); } },
      { label: 'Report', render: function (r) { return C.badge(r.report_status, r.report_label); } },
      { label: 'Total', num: true, render: function (r) { return C.money(r.total); } },
      { label: 'Paid', num: true, render: function (r) { return C.money(r.paid); } },
    ];
    if (canFinance) {
      cols.push({ label: 'Vendor payable', num: true, render: function (r) { return C.money(r.vendor_payable) + '<span class="sub">' + (r.settled ? 'Settled' : 'Open') + '</span>'; } });
    }
    return cols;
  };

  async function load() {
    document.getElementById('list').innerHTML = C.skeleton(240);
    const params = C.readFilters(form);
    params.page = page;
    const res = await C.get(api, 'list', params);
    if (!res.success) { document.getElementById('list').innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    rows = res.data.rows;
    document.getElementById('list-total').textContent = res.data.total + ' appointments, worth ' + C.money(res.data.total_amount);
    document.getElementById('list').innerHTML = C.table(COLS(), rows, { rowKey: 'id' });
    document.getElementById('pager').innerHTML = C.pager(res.data, 'appointments');
  }

  const bookingApi = 'console-booking-api';

  function actionsHtml(d) {
    let h = '';
    if (d.pay_link) {
      const url = location.origin + d.pay_link.path;
      h += '<div class="c-note"><b>Payment link</b> is waiting for the customer (valid until ' + esc(C.dateTime(d.pay_link.expires_at)) + ').' +
        '<div class="b-link mt-2"><input type="text" class="form-control" readonly id="pl-url" value="' + esc(url) + '" aria-label="Payment link">' +
        '<button type="button" class="c-btn c-btn--sm" data-act="copy"><i class="bi bi-clipboard"></i> Copy</button>' +
        '<button type="button" class="c-btn c-btn--green c-btn--sm" data-act="email"><i class="bi bi-envelope"></i> Email to customer</button></div>' +
        (d.pay_link.sent_via.length ? '<small class="text-muted">Already sent via ' + esc(d.pay_link.sent_via.join(', ')) + '.</small>' : '') + '</div>';
    }
    if (d.can_reschedule || d.can_cancel) {
      h += '<div class="b-action-row mb-3">' +
        (d.can_reschedule ? '<button type="button" class="c-btn c-btn--sm" data-act="reschedule"><i class="bi bi-calendar2-event"></i> Reschedule</button>' : '') +
        (d.can_cancel ? '<button type="button" class="c-btn c-btn--red c-btn--sm" data-act="cancel"><i class="bi bi-x-circle"></i> Cancel appointment</button>' : '') + '</div>';
    }
    return h;
  }

  function bindActions(m) {
    m.el.addEventListener('click', async function (e) {
      const b = e.target.closest('[data-act]');
      if (!b) return;
      const d = m.current;
      const act = b.dataset.act;
      if (act === 'copy') {
        const input = document.getElementById('pl-url');
        try { await navigator.clipboard.writeText(input.value); } catch (x) { input.select(); document.execCommand('copy'); }
        EW.toast('Link copied');
      } else if (act === 'email') {
        EW.setBusy(b, true, 'Sending');
        const r = await C.post(bookingApi, 'send-link', { channel: 'email' }, { appointment_id: d.id });
        EW.setBusy(b, false);
        EW.toast(r.success ? r.data.message : r.error);
      } else if (act === 'reschedule') {
        rescheduleDialog(d, m);
      } else if (act === 'cancel') {
        cancelDialog(d, m);
      }
    });
  }

  function cancelDialog(d, parent) {
    const refundable = Number(d.refundable || 0);
    const specs = [
      { name: 'reason', label: 'Reason for cancelling', type: 'textarea', full: true, required: true, help: 'Saved in the history and shown to the customer.' },
    ];
    if (refundable > 0) specs.push({ name: 'refund', label: 'Queue a refund of ' + C.money2(refundable), type: 'checkbox', value: true, full: true });
    specs.push({ name: 'notify', label: 'Email the customer and partner', type: 'checkbox', value: true, full: true });
    C.formModal('Cancel ' + d.reference, specs, function (v) {
      return C.post(api, 'cancel', { reason: v.reason, refund: refundable > 0 ? v.refund : false, notify: v.notify }, { appointment_id: d.id });
    }, {
      size: 'modal-md', cta: 'Cancel appointment',
      onDone: function () {
        EW.toast(refundable > 0 ? 'Cancelled. The refund is queued in Finance for processing.' : 'Appointment cancelled.');
        openDetail(d.id, parent); load();
      },
    });
  }

  function rescheduleDialog(d, parent) {
    const state = { date: d.date, time: '' };
    const m = C.modal('Reschedule ' + d.reference,
      '<div id="rs-err" class="c-note c-note--warn d-none"></div>' +
      '<p class="text-muted small mb-2">Currently ' + esc(C.date(d.date)) + ' at ' + esc(d.time) + '. Staff can move a visit at any time; the partner\'s open slots are shown below.</p>' +
      '<div id="rs-days" class="b-days"></div><h3 class="c-section">Time</h3><div id="rs-slots" class="b-slots"></div>' +
      '<form class="c-form mt-3" id="rs-form" novalidate>' +
      C.fieldHtml({ name: 'reason', label: 'Reason', type: 'textarea', full: true, required: true, rows: 2, help: 'Saved in the history and shown to the customer.' }) +
      C.fieldHtml({ name: 'notify', label: 'Email the customer and partner about the new time', type: 'checkbox', value: true, full: true }) + '</form>',
      { size: 'modal-lg', footer: '<span class="me-auto small" id="rs-pick">Choose a time slot</span><button type="button" class="c-btn c-btn--ghost" data-bs-dismiss="modal">Close</button><button type="button" class="c-btn" id="rs-go" disabled>Reschedule</button>' });

    async function loadDay(date) {
      const slots = C.$('#rs-slots', m.el);
      slots.innerHTML = C.skeleton(70);
      const res = await C.get(bookingApi, 'schedule', { vendor_id: d.vendor_id, date: date, appointment_id: d.id });
      if (!res.success) { slots.innerHTML = C.empty(res.error); return; }
      state.date = res.data.selected_date; state.time = '';
      C.$('#rs-go', m.el).disabled = true; C.$('#rs-pick', m.el).textContent = 'Choose a time slot';
      C.$('#rs-days', m.el).innerHTML = res.data.days.map(function (x) {
        return '<button type="button" class="b-day' + (x.date === state.date ? ' is-on' : '') + '" data-date="' + x.date + '"' + (x.open_slots ? '' : ' disabled') + '><small>' + esc(x.weekday) + '</small><b>' + esc(x.day) + '</b><small>' + esc(x.month) + '</small></button>';
      }).join('');
      slots.innerHTML = res.data.slots.length ? res.data.slots.map(function (s) {
        return '<button type="button" class="b-slot" data-time="' + s.time + '"' + (s.available ? '' : ' disabled') + '>' + esc(s.label) + '</button>';
      }).join('') : C.empty('No slots on this day.', 'bi-calendar-x');
    }
    m.el.addEventListener('click', async function (e) {
      const day = e.target.closest('[data-date]');
      if (day && !day.disabled) { loadDay(day.dataset.date); return; }
      const slot = e.target.closest('[data-time]');
      if (slot && !slot.disabled) {
        state.time = slot.dataset.time;
        C.$$('.b-slot', m.el).forEach(function (x) { x.classList.toggle('is-on', x === slot); });
        C.$('#rs-go', m.el).disabled = false;
        C.$('#rs-pick', m.el).innerHTML = '<b>' + esc(C.date(state.date)) + '</b> at <b>' + esc(state.time) + '</b>';
        return;
      }
      const go = e.target.closest('#rs-go');
      if (go) {
        const err = C.$('#rs-err', m.el);
        err.classList.add('d-none');
        const v = C.readForm(C.$('#rs-form', m.el));
        EW.setBusy(go, true, 'Saving');
        const r = await C.post(api, 'reschedule', { date: state.date, time: state.time, reason: v.reason, notify: v.notify }, { appointment_id: d.id });
        EW.setBusy(go, false);
        if (!r.success) { err.textContent = r.error; err.classList.remove('d-none'); return; }
        m.hide();
        EW.toast('Appointment rescheduled.');
        openDetail(d.id, parent); load();
      }
    });
    loadDay(d.date);
  }

  async function openDetail(id, reuse) {
    const m = reuse || C.modal('Appointment', C.skeleton(260), { size: 'modal-xl' });
    if (reuse) m.setBody(C.skeleton(260));
    const res = await C.get(api, 'detail', { appointment_id: id });
    if (!res.success) { m.setBody(C.empty(res.error)); return; }
    const d = res.data;
    d.id = id;
    m.current = d;
    if (!m.bound) { bindActions(m); m.bound = true; }
    let h = actionsHtml(d) + C.dl([
      ['Reference', d.reference], ['Status', C.badge(d.status, d.status_label), true], ['Payment', C.badge(d.payment_status, d.payment_label), true],
      ['Visit', C.badge(d.visit_status, d.visit_label), true], ['Report', C.badge(d.report_status, d.report_label), true], ['Source', d.source_label],
      ['Customer', d.customer + ' (' + d.customer_mobile + ')'], ['Patient', d.patient + (d.patient_age ? ', ' + d.patient_age + ' yrs' : '') + (d.patient_gender ? ', ' + d.patient_gender : '')],
      ['Patient mobile', d.patient_mobile], ['Vendor', d.vendor], ['Branch', d.branch], ['Category', d.category],
      ['Visit date', C.date(d.date) + ' ' + d.time], ['Booked at', C.dateTime(d.booked_at)], ['Paid at', C.dateTime(d.paid_at)],
      ['Vendor accepted', C.dateTime(d.vendor_accepted_at)], ['Visit marked', C.dateTime(d.visit_marked_at)], ['Rescheduled', d.reschedule_count + ' time(s)'],
      d.cancelled_at ? ['Cancelled at', C.dateTime(d.cancelled_at)] : null, d.cancellation_reason ? ['Cancel reason', d.cancellation_reason] : null,
    ]);
    if (d.customer_notes) h += '<div class="c-note"><b>Customer note:</b> ' + esc(d.customer_notes) + '</div>';
    if (d.gst_number) {
      h += '<h3 class="c-section">GST invoice details</h3>' + C.dl([
        ['GST number', d.gst_number], ['GST address', d.gst_address],
      ]) + '<div class="c-note">The customer asked for the GST invoice in this name to claim input tax credit.</div>';
    }
    if (d.vendor_remarks) h += '<div class="c-note"><b>Vendor remark:</b> ' + esc(d.vendor_remarks) + '</div>';

    h += '<h3 class="c-section">Tests booked</h3>' + C.table([
      { label: 'Test', key: 'name' }, { label: 'Qty', num: true, key: 'quantity' }, { label: 'Base', num: true, render: function (r) { return C.money2(r.base); } },
      { label: 'GST %', num: true, render: function (r) { return r.gst_percent + '%'; } }, { label: 'GST', num: true, render: function (r) { return C.money2(r.gst); } },
      { label: 'Total', num: true, render: function (r) { return C.money2(r.total); } },
    ].concat(d.finance ? [{ label: 'Vendor price', num: true, render: function (r) { return C.money2(r.vendor_price); } }] : []), d.items);

    if (d.finance) {
      const f = d.finance;
      h += '<h3 class="c-section">Finance</h3>' + C.dl(Object.keys(f).map(function (k) {
        return [k.replace(/_/g, ' ').replace(/^./, function (c) { return c.toUpperCase(); }), typeof f[k] === 'number' ? C.money2(f[k]) : f[k]];
      }).concat([['Payout', d.payout_ref || 'Not in a payout yet']]));
    }
    h += '<h3 class="c-section">Payments</h3>' + C.table([
      { label: 'Reference', key: 'ref' }, { label: 'Method', key: 'method' }, { label: 'Gateway id', key: 'gateway_id' },
      { label: 'Status', render: function (r) { return C.badge(r.status); } }, { label: 'Paid at', render: function (r) { return C.dateTime(r.paid_at); } },
      { label: 'Amount', num: true, render: function (r) { return C.money2(r.amount); } }, { label: 'Refunded', num: true, render: function (r) { return C.money2(r.refunded); } },
    ], d.payments, { empty: 'No payments recorded.' });
    if (d.refunds.length) {
      h += '<h3 class="c-section">Refunds</h3>' + C.table([
        { label: 'Reference', key: 'ref' }, { label: 'Reason', key: 'reason' }, { label: 'Status', render: function (r) { return C.badge(r.status); } },
        { label: 'When', render: function (r) { return C.dateTime(r.at); } }, { label: 'Amount', num: true, render: function (r) { return C.money2(r.amount); } },
      ], d.refunds);
    }
    h += '<h3 class="c-section">Timeline</h3><ul class="c-timeline">' + d.history.map(function (x) {
      return '<li><b>' + esc((x.from ? x.from.replace(/_/g, ' ') + ' to ' : '') + x.to.replace(/_/g, ' ')) + '</b>' + (x.note ? ' - ' + esc(x.note) : '') + '<small>' + esc(C.dateTime(x.at)) + ' by ' + esc(x.by || 'system') + '</small></li>';
    }).join('') + '</ul>';
    h += '<h3 class="c-section">Staff remarks</h3><textarea class="form-control" id="remarks" rows="3" placeholder="Internal note, never shown to customer or vendor">' + esc(d.staff_remarks) + '</textarea>' +
      '<div class="mt-2"><button type="button" class="c-btn" id="save-remarks">Save remarks</button></div>';
    m.setBody(h);
    document.getElementById('save-remarks').addEventListener('click', async function (e) {
      EW.setBusy(e.currentTarget, true, 'Saving');
      const r = await C.post(api, 'remarks', { remarks: document.getElementById('remarks').value }, { appointment_id: id });
      EW.setBusy(e.currentTarget, false);
      EW.toast(r.success ? 'Remarks saved' : r.error);
    });
  }

  document.getElementById('list').addEventListener('click', function (e) {
    const tr = e.target.closest('tr[data-row]');
    if (tr) openDetail(tr.dataset.row);
  });
  document.getElementById('pager').addEventListener('click', function (e) {
    const b = e.target.closest('[data-page]');
    if (b && !b.disabled) { page = Number(b.dataset.page); load(); window.scrollTo({ top: 0, behavior: 'smooth' }); }
  });

  async function init() {
    const opt = await C.get(api, 'options');
    const o = opt.success ? opt.data : {};
    const url = new URLSearchParams(location.search);
    canFinance = true;
    form.innerHTML =
      C.search('Reference, patient, mobile, vendor, test') +
      C.dateF('date_from', 'Visit from', url.get('date_from')) + C.dateF('date_to', 'Visit to', url.get('date_to')) +
      C.dateF('booked_from', 'Booked from') + C.dateF('booked_to', 'Booked to') +
      C.sel('status', 'Status', C.options(o.statuses)) + C.sel('payment_status', 'Payment', C.options(o.payment_statuses)) +
      C.sel('visit_status', 'Visit', C.options(o.visit_statuses)) + C.sel('report_status', 'Report', C.options(o.report_statuses)) +
      C.sel('vendor', 'Vendor', C.options(o.vendors, 'id', 'name')) + C.sel('category', 'Category', C.options(o.categories)) +
      C.sel('booking_source', 'Source', C.options(o.sources)) +
      C.sel('sort', 'Sort by', '<option value="">Visit, newest</option><option value="visit">Visit, oldest</option><option value="booked_desc">Booked, newest</option><option value="booked">Booked, oldest</option><option value="amount_desc">Highest amount</option>') +
      C.filterField('Unpaid attempts', '<div class="form-check form-switch pt-2"><input class="form-check-input" type="checkbox" role="switch" data-f="include_unpaid" id="inc-unpaid"><label class="form-check-label" for="inc-unpaid">Include</label></div>') +
      C.resetBtn();
    ['status', 'payment_status', 'visit_status', 'report_status'].forEach(function (k) {
      const el = form.querySelector('[data-f="' + k + '"]');
      if (el && url.get(k)) el.value = url.get(k);
    });
    C.bindFilters(form, function () { page = 1; load(); });
    load();
  }
  init();
})();
