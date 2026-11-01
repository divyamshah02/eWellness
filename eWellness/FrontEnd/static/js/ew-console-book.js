(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const stage = document.getElementById('b-stage');
  const stepsEl = document.getElementById('b-steps');
  const esc = EW.esc;

  const STEPS = ['Customer', 'Partner and tests', 'Date and details', 'Share payment link'];
  const state = {
    step: 0, customer: null, vendor: null, allowMultiple: true, services: [], selected: [], quote: null,
    date: '', time: '', schedule: null, result: null,
  };

  function renderSteps() {
    stepsEl.innerHTML = STEPS.map(function (label, i) {
      const cls = i < state.step ? 'is-done' : (i === state.step ? 'is-current' : '');
      return '<li class="' + cls + '"' + (i === state.step ? ' aria-current="step"' : '') + '><span>' +
        (i < state.step ? '<i class="bi bi-check-lg"></i>' : (i + 1)) + '</span>' + esc(label) + '</li>';
    }).join('');
  }

  function go(step) {
    state.step = step;
    renderSteps();
    [stepCustomer, stepTests, stepSchedule, stepLink][step]();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function reset() {
    stopWatching();
    state.customer = null; state.vendor = null; state.services = []; state.selected = [];
    state.quote = null; state.date = ''; state.time = ''; state.schedule = null; state.result = null;
    go(0);
  }

  // ------------------------------------------------------------ step 1: customer
  function stepCustomer() {
    if (state.customer) { renderCustomerCard(); return; }
    stage.innerHTML =
      '<section class="c-card"><div class="c-card__head"><h2>Find the customer</h2></div>' +
      '<p class="text-muted small mb-3">Search by mobile number, name, email or customer ID. For privacy, details are shown only after the customer confirms their first and last name.</p>' +
      '<form class="b-search" id="b-cs" role="search"><input type="search" class="form-control" id="b-cs-q" placeholder="Mobile number, name, email or customer ID" autocomplete="off" aria-label="Search customer">' +
      '<button class="c-btn" type="submit"><i class="bi bi-search"></i> Search</button></form>' +
      '<div id="b-cs-out" class="mt-3"></div></section>';
    const form = document.getElementById('b-cs');
    const input = document.getElementById('b-cs-q');
    const out = document.getElementById('b-cs-out');

    async function search() {
      out.innerHTML = C.skeleton(80);
      const res = await C.get(api, 'customers', { q: input.value });
      if (!res.success) { out.innerHTML = '<div class="c-note c-note--warn">' + esc(res.error) + '</div>'; return; }
      const list = res.data.customers;
      if (!list.length) { out.innerHTML = C.empty('No customer found. Ask them to register in the app first.', 'bi-person-x'); return; }
      out.innerHTML = '<div class="b-list">' + list.map(function (c) {
        return '<button type="button" class="b-person" data-id="' + c.id + '"><span class="b-avatar">' + esc(c.initial) + '</span>' +
          '<span class="b-person__txt"><b>' + esc(c.mobile_masked) + '</b><small>' +
          esc([c.customer_id, c.city, c.name_hint ? 'Name starts ' + c.name_hint : 'Name not on file'].filter(Boolean).join(' / ')) +
          '</small></span><i class="bi bi-chevron-right"></i></button>';
      }).join('') + '</div>';
    }
    form.addEventListener('submit', function (e) { e.preventDefault(); search(); });
    out.addEventListener('click', function (e) {
      const b = e.target.closest('[data-id]');
      if (b) askName(Number(b.dataset.id), b.querySelector('.b-person__txt').innerHTML);
    });
    input.focus();
  }

  function askName(id, summary) {
    const stageEl = document.getElementById('b-cs-out');
    stageEl.innerHTML =
      '<div class="b-verify"><div class="b-person is-static"><span class="b-avatar"><i class="bi bi-person"></i></span><span class="b-person__txt">' + summary + '</span></div>' +
      '<h3 class="c-section">Confirm the customer</h3>' +
      '<p class="text-muted small">Ask the caller for their first and last name and enter it exactly as they say it. If no name is on file yet, it is saved to their profile.</p>' +
      '<div id="b-vf-err" class="c-note c-note--warn d-none"></div>' +
      '<form class="c-form" id="b-vf" novalidate>' +
      C.fieldHtml({ name: 'first_name', label: 'First name', required: true }) +
      C.fieldHtml({ name: 'last_name', label: 'Last name', required: true }) +
      '<div class="c-full d-flex gap-2"><button type="submit" class="c-btn" id="b-vf-go">Verify and show details</button>' +
      '<button type="button" class="c-btn c-btn--ghost" id="b-vf-back">Back to results</button></div></form></div>';
    const form = document.getElementById('b-vf');
    const err = document.getElementById('b-vf-err');
    form.elements.first_name.focus();
    document.getElementById('b-vf-back').addEventListener('click', function () { document.getElementById('b-cs').requestSubmit(); });
    form.addEventListener('submit', async function (e) {
      e.preventDefault();
      err.classList.add('d-none');
      const btn = document.getElementById('b-vf-go');
      EW.setBusy(btn, true, 'Checking');
      const res = await C.post(api, 'verify', C.readForm(form), { customer_id: id });
      EW.setBusy(btn, false);
      if (!res.success) { err.textContent = res.error; err.classList.remove('d-none'); return; }
      state.customer = res.data;
      renderCustomerCard();
    });
  }

  function renderCustomerCard() {
    const c = state.customer;
    const a = c.address || {};
    stage.innerHTML =
      '<section class="c-card"><div class="c-card__head"><h2>Customer verified</h2><button type="button" class="c-btn c-btn--ghost c-btn--sm" id="b-change">Change customer</button></div>' +
      (c.name_saved_now ? '<div class="c-note c-note--ok">No name was on file, so this name has been saved to the customer profile.</div>' : '') +
      C.dl([
        ['Name', c.full_name], ['Customer ID', c.customer_id], ['Mobile', c.mobile], ['Email', c.email || 'Not on file'],
        ['Address', a.text || 'Not on file'],
      ]) +
      (c.email ? '' : '<div class="c-note c-note--warn">This customer has no email. The payment link can be copied but not emailed.</div>') +
      '<div class="mt-3"><button type="button" class="c-btn" id="b-next">Continue to partner and tests <i class="bi bi-arrow-right"></i></button></div></section>';
    document.getElementById('b-next').addEventListener('click', function () { go(1); });
    document.getElementById('b-change').addEventListener('click', reset);
  }

  // ------------------------------------------------------------ step 2: partner and tests
  function stepTests() {
    stage.innerHTML =
      '<div class="b-cols"><section class="c-card"><div class="c-card__head"><h2>Partner</h2></div>' +
      '<form class="b-search" id="b-vs" role="search"><input type="search" class="form-control" id="b-vs-q" placeholder="Partner, area or test name" aria-label="Search partner or test">' +
      '<button class="c-btn" type="submit"><i class="bi bi-search"></i></button></form>' +
      '<div id="b-vs-out" class="mt-3"></div></section>' +
      '<section class="c-card" id="b-tests-card"><div class="c-card__head"><h2>Tests</h2></div>' +
      '<div id="b-tests">' + C.empty('Choose a partner to see its tests.', 'bi-hospital') + '</div></section></div>' +
      '<div class="b-bar" id="b-bar"></div>';
    const q = document.getElementById('b-vs-q');
    const out = document.getElementById('b-vs-out');

    async function searchVendors() {
      out.innerHTML = C.skeleton(120);
      const res = await C.get(api, 'vendors', { q: q.value });
      if (!res.success) { out.innerHTML = C.empty(res.error); return; }
      const list = res.data.vendors;
      out.innerHTML = list.length ? '<div class="b-list">' + list.map(function (v) {
        return '<button type="button" class="b-person' + (state.vendor && state.vendor.id === v.id ? ' is-on' : '') + '" data-id="' + v.id + '">' +
          '<span class="b-avatar"><i class="bi bi-hospital"></i></span><span class="b-person__txt"><b>' + esc(v.name) + '</b><small>' +
          esc([v.area, v.city].filter(Boolean).join(', ')) + (v.matching_tests.length ? ' / ' + esc(v.matching_tests.join(', ')) : '') +
          '</small></span></button>';
      }).join('') + '</div>' : C.empty('No partner matched.', 'bi-search');
    }
    document.getElementById('b-vs').addEventListener('submit', function (e) { e.preventDefault(); searchVendors(); });
    out.addEventListener('click', function (e) {
      const b = e.target.closest('[data-id]');
      if (b) loadTests(Number(b.dataset.id), '');
    });
    searchVendors();
    if (state.vendor) loadTests(state.vendor.id, '');
    renderBar();
  }

  async function loadTests(vendorId, query) {
    const box = document.getElementById('b-tests');
    box.innerHTML = C.skeleton(160);
    const res = await C.get(api, 'tests', { vendor_id: vendorId, q: query });
    if (!res.success) { box.innerHTML = C.empty(res.error); return; }
    if (!state.vendor || state.vendor.id !== res.data.vendor.id) { state.selected = []; state.quote = null; }
    state.vendor = res.data.vendor;
    state.allowMultiple = res.data.allow_multiple;
    state.services = res.data.services;
    box.innerHTML =
      '<p class="mb-2"><b>' + esc(state.vendor.name) + '</b> <span class="text-muted small">' + esc(state.vendor.city || '') + '</span></p>' +
      '<input type="search" class="form-control mb-2" id="b-ts-q" placeholder="Filter tests" value="' + esc(query) + '" aria-label="Filter tests">' +
      '<div class="b-list" id="b-ts-list"></div>';
    paintTests();
    document.getElementById('b-ts-q').addEventListener('input', C.debounce(function (e) { loadTests(vendorId, e.target.value); }, 400));
    renderBar();
    // Re-highlight the chosen partner in the left column.
    C.$$('#b-vs-out .b-person').forEach(function (el) { el.classList.toggle('is-on', Number(el.dataset.id) === state.vendor.id); });
  }

  function paintTests() {
    const list = document.getElementById('b-ts-list');
    if (!state.services.length) { list.innerHTML = C.empty('No tests available.', 'bi-clipboard2-x'); return; }
    list.innerHTML = state.services.map(function (s) {
      const on = state.selected.indexOf(s.id) !== -1;
      return '<label class="b-test' + (on ? ' is-on' : '') + '"><input type="' + (state.allowMultiple ? 'checkbox' : 'radio') + '" name="b-test" value="' + s.id + '"' + (on ? ' checked' : '') + '>' +
        '<span class="b-test__txt"><b>' + esc(s.name) + '</b><small>' + esc(s.service_type_label || '') + (s.fasting_required ? ' / Fasting required' : '') +
        (s.duration_minutes ? ' / ' + s.duration_minutes + ' min' : '') + '</small></span><span class="b-test__price">' + C.money(s.price) + '</span></label>';
    }).join('');
    list.onchange = function (e) {
      const id = Number(e.target.value);
      if (state.allowMultiple) {
        state.selected = e.target.checked ? state.selected.concat(id) : state.selected.filter(function (x) { return x !== id; });
      } else { state.selected = [id]; }
      paintTests();
      refreshQuote();
    };
  }

  async function refreshQuote() {
    if (!state.selected.length) { state.quote = null; renderBar(); return; }
    const res = await C.post(api, 'quote', { vendor_id: state.vendor.id, service_ids: state.selected });
    state.quote = res.success ? res.data : null;
    if (!res.success) EW.toast(res.error);
    renderBar();
  }

  function renderBar() {
    const bar = document.getElementById('b-bar');
    if (!bar) return;
    const q = state.quote;
    bar.innerHTML = '<button type="button" class="c-btn c-btn--ghost" id="b-back">Back</button>' +
      '<div class="b-bar__sum">' + (q ? '<b>' + q.items.length + ' test' + (q.items.length > 1 ? 's' : '') + '</b> / GST ' + C.money2(q.gst) + ' / <b>Total ' + C.money2(q.total) + '</b>' +
        (q.fasting ? ' / <span class="text-danger">Fasting needed</span>' : '') : 'Select at least one test') + '</div>' +
      '<button type="button" class="c-btn" id="b-fwd"' + (q ? '' : ' disabled') + '>Continue <i class="bi bi-arrow-right"></i></button>';
    document.getElementById('b-back').addEventListener('click', function () { go(0); });
    document.getElementById('b-fwd').addEventListener('click', function () { go(2); });
  }

  // ------------------------------------------------------------ step 3: schedule and details
  async function stepSchedule() {
    stage.innerHTML = '<section class="c-card">' + C.skeleton(260) + '</section>';
    const c = state.customer, q = state.quote;
    stage.innerHTML =
      '<div class="b-cols"><section class="c-card"><div class="c-card__head"><h2>Pick a date and time</h2></div>' +
      '<div id="b-days" class="b-days" role="listbox" aria-label="Dates"></div>' +
      '<h3 class="c-section">Time</h3><div id="b-slots" class="b-slots"></div></section>' +
      '<section class="c-card"><div class="c-card__head"><h2>Patient details</h2></div>' +
      '<div id="b-bk-err" class="c-note c-note--warn d-none"></div>' +
      '<form class="c-form" id="b-bk" novalidate>' +
      C.fieldHtml({ name: 'patient_name', label: 'Patient name', value: c.full_name, full: true, required: true }) +
      C.fieldHtml({ name: 'patient_age', label: 'Age', type: 'number' }) +
      C.fieldHtml({ name: 'patient_gender', label: 'Gender', type: 'select', options: [{ value: '', label: 'Not specified' }, { value: 'male', label: 'Male' }, { value: 'female', label: 'Female' }, { value: 'other', label: 'Other' }], value: c.gender || '' }) +
      C.fieldHtml({ name: 'patient_mobile', label: 'Patient mobile', value: c.mobile, full: true }) +
      C.fieldHtml({ name: 'notes', label: 'Notes for the partner', type: 'textarea', full: true, rows: 2 }) +
      '</form>' +
      '<div class="b-recap"><b>' + esc(state.vendor.name) + '</b><span>' + q.items.map(function (i) { return esc(i.name); }).join(', ') + '</span>' +
      '<span>Total <b>' + C.money2(q.total) + '</b></span></div></section></div>' +
      '<div class="b-bar"><button type="button" class="c-btn c-btn--ghost" id="b-back">Back</button>' +
      '<div class="b-bar__sum" id="b-pick">Choose a time slot</div>' +
      '<button type="button" class="c-btn" id="b-create" disabled>Create booking and link</button></div>';
    document.getElementById('b-back').addEventListener('click', function () { go(1); });
    document.getElementById('b-create').addEventListener('click', createBooking);
    state.time = '';
    loadSchedule(state.date || '');
  }

  async function loadSchedule(date) {
    const slotsEl = document.getElementById('b-slots');
    slotsEl.innerHTML = C.skeleton(80);
    const res = await C.get(api, 'schedule', { vendor_id: state.vendor.id, date: date });
    if (!res.success) { slotsEl.innerHTML = C.empty(res.error); return; }
    state.schedule = res.data;
    state.date = res.data.selected_date;
    state.time = '';
    paintPick();
    document.getElementById('b-days').innerHTML = res.data.days.map(function (d) {
      return '<button type="button" role="option" class="b-day' + (d.date === state.date ? ' is-on' : '') + '" data-date="' + d.date + '"' + (d.open_slots ? '' : ' disabled') + ' aria-selected="' + (d.date === state.date) + '">' +
        '<small>' + esc(d.weekday) + '</small><b>' + esc(d.day) + '</b><small>' + esc(d.month) + '</small></button>';
    }).join('');
    document.getElementById('b-days').onclick = function (e) {
      const b = e.target.closest('[data-date]');
      if (b && !b.disabled) loadSchedule(b.dataset.date);
    };
    slotsEl.innerHTML = res.data.slots.length ? res.data.slots.map(function (s) {
      return '<button type="button" class="b-slot" data-time="' + s.time + '"' + (s.available ? '' : ' disabled') + '>' + esc(s.label) + '</button>';
    }).join('') : C.empty('No slots on this day.', 'bi-calendar-x');
    slotsEl.onclick = function (e) {
      const b = e.target.closest('[data-time]');
      if (!b || b.disabled) return;
      state.time = b.dataset.time;
      C.$$('.b-slot', slotsEl).forEach(function (x) { x.classList.toggle('is-on', x === b); });
      paintPick();
    };
  }

  function paintPick() {
    const pick = document.getElementById('b-pick');
    const btn = document.getElementById('b-create');
    if (!pick) return;
    pick.innerHTML = state.time ? '<b>' + esc(C.date(state.date)) + '</b> at <b>' + esc(state.time) + '</b>' : 'Choose a time slot';
    btn.disabled = !state.time;
  }

  async function createBooking(e) {
    const err = document.getElementById('b-bk-err');
    err.classList.add('d-none');
    const btn = e.currentTarget;
    EW.setBusy(btn, true, 'Booking');
    const body = Object.assign(C.readForm(document.getElementById('b-bk')), {
      customer_id: state.customer.id, vendor_id: state.vendor.id, service_ids: state.selected, date: state.date, time: state.time,
    });
    const res = await C.post(api, 'create', body);
    EW.setBusy(btn, false);
    if (!res.success) { err.textContent = res.error; err.classList.remove('d-none'); err.scrollIntoView({ behavior: 'smooth', block: 'center' }); return; }
    state.result = res.data;
    go(3);
  }

  // ------------------------------------------------------------ step 4: share link
  function stepLink() {
    const r = state.result;
    const emailOk = !!r.customer.email;
    stage.innerHTML =
      '<section class="c-card"><div class="c-card__head"><h2>Booking created</h2>' + C.badge('pending_payment', 'Waiting for payment') + '</div>' +
      C.dl([['Reference', r.reference], ['Customer', r.customer.name], ['Partner', r.vendor_name], ['Visit', r.when], ['Amount to pay', C.money2(r.total)], ['Link valid until', C.dateTime(r.expires_at)]]) +
      '<div class="b-pay" id="b-pay" role="status" aria-live="polite"></div>' +
      '<h3 class="c-section">Payment link</h3>' +
      '<p class="text-muted small">The slot is held until the link expires. The customer opens the link, signs in automatically and pays.</p>' +
      '<div class="b-link"><input type="text" class="form-control" id="b-url" readonly value="' + esc(r.pay_url) + '" aria-label="Payment link">' +
      '<button type="button" class="c-btn" id="b-copy"><i class="bi bi-clipboard"></i> Copy link</button></div>' +
      '<div class="b-send"><button type="button" class="c-btn c-btn--green" id="b-email"' + (emailOk ? '' : ' disabled') + '><i class="bi bi-envelope"></i> Send by email' + (emailOk ? ' to ' + esc(r.customer.email) : '') + '</button>' +
      '<button type="button" class="c-btn c-btn--ghost" disabled title="SMS is coming soon"><i class="bi bi-chat-dots"></i> Send by SMS (soon)</button></div>' +
      (emailOk ? '' : '<div class="c-note c-note--warn mt-2">This customer has no email on file. Copy the link and share it another way.</div>') +
      (r.email_enabled ? '' : '<div class="c-note mt-2">Email notifications are currently switched off in settings, so nothing will be delivered until they are enabled.</div>') +
      '<div id="b-sent" class="mt-2">' + sentLine(r) + '</div>' +
      '<div class="mt-3 d-flex gap-2 flex-wrap"><a class="c-btn c-btn--ghost" id="b-appts" href="' + esc(root.dataset.appointmentsUrl) + '">View appointments</a>' +
      '<button type="button" class="c-btn" id="b-again">Book another</button></div></section>';

    document.getElementById('b-copy').addEventListener('click', async function (e) {
      const input = document.getElementById('b-url');
      try { await navigator.clipboard.writeText(input.value); } catch (x) { input.select(); document.execCommand('copy'); }
      EW.toast('Link copied');
      e.currentTarget.innerHTML = '<i class="bi bi-check2"></i> Copied';
    });
    document.getElementById('b-url').addEventListener('focus', function (e) { e.target.select(); });
    document.getElementById('b-again').addEventListener('click', function () {
      if (confirmLeave()) reset();
    });
    document.getElementById('b-appts').addEventListener('click', function (e) {
      if (!confirmLeave()) e.preventDefault();
    });
    startWatching(r);
    const mail = document.getElementById('b-email');
    mail.addEventListener('click', async function () {
      EW.setBusy(mail, true, 'Sending');
      const res = await C.post(api, 'send-link', { channel: 'email' }, { appointment_id: r.appointment_id });
      EW.setBusy(mail, false);
      if (!res.success) { EW.toast(res.error); return; }
      state.result = Object.assign({}, r, res.data);
      document.getElementById('b-sent').innerHTML = sentLine(state.result);
      EW.toast(res.data.message);
    });
  }

  // ------------------------------------------------------------ payment watcher
  // Every 5s we read our own database (cheap). Every 30s, and on the manual button, the server also asks
  // Razorpay directly, so a payment is found even if the customer closed the tab and the webhook is late.
  const POLL_SECONDS = 5;
  const GATEWAY_CHECK_SECONDS = 30;
  const watch = { timer: null, ticks: 0, busy: false, deadline: 0, status: null, appointmentId: null };

  function leaveGuard(e) {
    e.preventDefault();
    e.returnValue = '';
  }

  function confirmLeave() {
    if (!watch.timer) return true;
    return window.confirm('The customer has not paid yet. If you leave, you will stop seeing the payment status. The payment link stays valid and the booking remains under Appointments. Leave this page?');
  }

  function stopWatching() {
    clearInterval(watch.timer);
    watch.timer = null;
    window.removeEventListener('beforeunload', leaveGuard);
    document.removeEventListener('visibilitychange', onVisible);
  }

  function onVisible() { if (!document.hidden) checkPayment(false); }

  function startWatching(r) {
    stopWatching();
    watch.ticks = 0;
    watch.status = null;
    watch.appointmentId = r.appointment_id;
    watch.deadline = r.expires_at ? new Date(r.expires_at).getTime() : 0;
    paintPay();
    window.addEventListener('beforeunload', leaveGuard);
    document.addEventListener('visibilitychange', onVisible);
    watch.timer = setInterval(function () {
      watch.ticks += 1;
      paintCountdown();
      if (document.hidden) return;
      if (watch.ticks % GATEWAY_CHECK_SECONDS === 0) checkPayment(true);
      else if (watch.ticks % POLL_SECONDS === 0) checkPayment(false);
    }, 1000);
  }

  async function checkPayment(refresh, button) {
    if (watch.busy || !watch.appointmentId) return;
    watch.busy = true;
    if (button) EW.setBusy(button, true, 'Checking');
    const res = await C.get(api, 'payment-status', { appointment_id: watch.appointmentId, refresh: refresh ? 'true' : 'false' });
    watch.busy = false;
    if (button) EW.setBusy(button, false);
    if (!res.success) {
      if (button) EW.toast(res.error);
      return;
    }
    watch.status = res.data;
    if (res.data.seconds_left) watch.deadline = Date.now() + res.data.seconds_left * 1000;
    if (res.data.state !== 'pending') {
      stopWatching();
      if (res.data.state === 'paid') EW.toast('Payment received');
    }
    paintPay();
    if (button && res.data.state === 'pending') EW.toast('Not paid yet');
  }

  function formatCountdown(ms) {
    const total = Math.max(Math.floor(ms / 1000), 0);
    const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
    const pad = function (n) { return String(n).padStart(2, '0'); };
    return (h ? h + ':' + pad(m) : m) + ':' + pad(s);
  }

  function paintCountdown() {
    const el = document.getElementById('b-left');
    if (el && watch.deadline) el.textContent = formatCountdown(watch.deadline - Date.now());
  }

  function paintPay() {
    const box = document.getElementById('b-pay');
    if (!box) return;
    const s = watch.status;
    const state = s ? s.state : 'pending';
    const checked = s ? new Date(s.checked_at).toLocaleTimeString() : '';
    let html;
    if (state === 'paid') {
      html = '<div class="b-pay__ico"><i class="bi bi-check-circle-fill"></i></div><div class="b-pay__txt"><b>Payment received</b>' +
        '<small>' + C.money2(s.amount_paid) + ' paid' + (s.paid_at ? ' on ' + esc(C.dateTime(s.paid_at)) : '') + '. The booking is now ' + esc(String(s.appointment_status).replace(/_/g, ' ')) + '.</small></div>';
    } else if (state === 'expired' || state === 'cancelled') {
      html = '<div class="b-pay__ico"><i class="bi bi-x-circle-fill"></i></div><div class="b-pay__txt"><b>' +
        (state === 'expired' ? 'Payment link expired' : 'Booking cancelled') + '</b><small>The slot has been released. Create a new booking to continue.</small></div>';
    } else {
      html = '<div class="b-pay__ico"><span class="b-pulse"></span></div><div class="b-pay__txt"><b>Waiting for payment</b>' +
        '<small>Checking automatically every ' + POLL_SECONDS + ' seconds' + (checked ? ' / last checked ' + esc(checked) : '') +
        ' / link expires in <span id="b-left">' + formatCountdown(watch.deadline - Date.now()) + '</span>' +
        (s && s.test_mode ? ' / test mode, the customer pays with the demo button' : '') + '</small></div>' +
        '<button type="button" class="c-btn c-btn--ghost c-btn--sm" id="b-check"><i class="bi bi-arrow-repeat"></i> Check status</button>';
    }
    box.className = 'b-pay is-' + state;
    box.innerHTML = html;
    const check = document.getElementById('b-check');
    if (check) check.addEventListener('click', function () { checkPayment(true, check); });
    if (state !== 'pending') {
      const mailBtn = document.getElementById('b-email');
      if (mailBtn) mailBtn.disabled = true;
    }
  }

  function sentLine(r) {
    return (r.sent_via && r.sent_via.length) ? '<div class="c-note c-note--ok">Sent via ' + esc(r.sent_via.join(', ')) + (r.sent_at ? ' on ' + esc(C.dateTime(r.sent_at)) : '') + '.</div>' : '';
  }

  go(0);
})();
