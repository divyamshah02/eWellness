(function () {
  'use strict';

  const root = document.getElementById('book');
  if (!root) return;

  const esc = EW.esc;
  const ids = (EW.param('s') || '').split(',').map(Number).filter(Boolean);
  if (!ids.length) {
    window.location.replace(root.dataset.partnerUrl);
    return;
  }

  const $ = function (id) { return document.getElementById(id); };
  const el = {
    sub: $('book-sub'), back: $('book-back'), summary: $('book-summary'), action: $('book-action'), barTotal: $('bar-total'),
    name: $('p-name'), age: $('p-age'), mobile: $('p-mobile'), notes: $('p-notes'), error: $('step-2-error'),
    review: $('review-list'), fasting: $('review-fasting'),
    gstToggle: $('gst-toggle'), gstFields: $('gst-fields'), gstNumber: $('g-number'), gstAddress: $('g-address'),
  };
  const GSTIN = /^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$/;
  const panels = { 1: $('step-1'), 2: $('step-2'), 3: $('step-3') };
  const stepItems = document.querySelectorAll('.stepper__item');
  const ACTION_LABEL = { 1: 'Continue', 2: 'Continue', 3: 'Confirm & get payment link' };

  const state = { step: 1, vendor: null, quote: null, gender: '', who: 'self', busy: false };

  const picker = EW.schedulePicker({
    dateEl: $('date-strip'), slotEl: $('slot-area'), vendorId: root.dataset.vendorId, url: root.dataset.scheduleUrl,
    onChange: function () { renderSummary(); updateAction(); },
  });

  function patient() {
    return {
      name: el.name.value.trim(),
      age: el.age.value === '' ? null : Number(el.age.value),
      gender: state.gender,
      mobile: el.mobile.value.replace(/\s+/g, ''),
      notes: el.notes.value.trim(),
    };
  }

  // A closed GST section means no claim, whatever was typed before it was closed.
  function gstClaim() {
    if (el.gstFields.hidden) return null;
    const number = el.gstNumber.value.trim().toUpperCase();
    const address = el.gstAddress.value.trim();
    return number || address ? { number: number, address: address } : null;
  }

  function gstError() {
    const g = gstClaim();
    if (!g) return '';
    if (!GSTIN.test(g.number)) return 'Enter a valid 15 character GST number.';
    if (g.address.length < 8) return 'Enter the address registered with this GST number.';
    return '';
  }

  function patientError() {
    const p = patient();
    if (p.name.length < 2) return 'Enter the patient name.';
    if (p.age != null && (isNaN(p.age) || p.age < 0 || p.age > 120)) return 'Enter a valid age.';
    if (p.mobile && !/^\+?\d{10,14}$/.test(p.mobile)) return 'Enter a valid mobile number.';
    return gstError();
  }

  function stepValid() {
    if (state.step === 1) return Boolean(picker.state.date && picker.state.time);
    if (state.step === 2) return !patientError();
    return true;
  }

  function updateAction() {
    el.action.disabled = state.busy || !state.quote || !stepValid();
  }

  function renderSummary() {
    const q = state.quote;
    if (!q) return;
    const lines = q.items.map(function (i) {
      return '<div class="summary-line"><span>' + esc(i.name) + '</span><span>' + EW.rupee(i.price) + '</span></div>';
    }).join('');
    const when = picker.state.date && picker.state.time
      ? '<div class="summary-when"><i class="bi bi-calendar-check"></i><span>' + esc(formatDate(picker.state.date)) + ', ' + esc(picker.state.label) + '</span></div>' : '';
    el.summary.innerHTML = '<h2>Booking summary</h2>' +
      '<div class="summary-vendor">' + esc(state.vendor ? state.vendor.name : '') + ' &middot; ' + esc(q.category) + '</div>' + lines +
      (q.gst ? '<div class="summary-line"><span>GST</span><span>' + EW.rupee(q.gst) + '</span></div>' : '') +
      (q.savings ? '<div class="summary-line is-saving"><span>You save</span><span>' + EW.rupee(q.savings) + '</span></div>' : '') +
      '<div class="summary-line is-total"><span>Total</span><span>' + EW.rupee(q.total) + '</span></div>' + when;
    el.barTotal.textContent = EW.rupee(q.total);
  }

  function formatDate(iso) {
    const d = new Date(iso + 'T00:00:00');
    return d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
  }

  function renderReview() {
    const p = patient();
    const rows = [
      ['bi-hospital', 'Care center', state.vendor ? state.vendor.name : ''],
      ['bi-calendar-check', 'Date and time', formatDate(picker.state.date) + ', ' + picker.state.label],
      ['bi-person', 'Patient', p.name + (p.age != null ? ', ' + p.age + ' yrs' : '') + (p.gender ? ', ' + p.gender : '')],
    ];
    if (p.mobile) rows.push(['bi-telephone', 'Mobile', p.mobile]);
    if (p.notes) rows.push(['bi-chat-left-text', 'Notes', p.notes]);
    const g = gstClaim();
    if (g) rows.push(['bi-receipt', 'GST invoice', g.number + ', ' + g.address]);
    el.review.innerHTML = rows.map(function (r) {
      return '<div class="detail-row"><i class="bi ' + r[0] + '"></i><div><small>' + r[1] + '</small><strong>' + esc(r[2]) + '</strong></div></div>';
    }).join('');
    const prep = state.quote && Array.isArray(state.quote.preparation) ? state.quote.preparation : [];
    const note = state.quote && (state.quote.fasting || prep.length);
    el.fasting.hidden = !note;
    if (!note) return;
    const fastingLine = state.quote.fasting ? '<strong>Fasting is required for one or more selected tests.</strong>' : '<strong>Before you go</strong>';
    const lines = prep.map(function (p) {
      return '<li>' + (prep.length > 1 ? '<b>' + esc(p.name) + ':</b> ' : '') + esc(p.text) + '</li>';
    }).join('');
    el.fasting.querySelector('span').innerHTML = fastingLine + (lines ? '<ul class="notice__list">' + lines + '</ul>' : '');
  }

  function setStep(n) {
    if (state.payUrl) return;
    state.step = n;
    Object.keys(panels).forEach(function (k) { panels[k].hidden = Number(k) !== n; });
    stepItems.forEach(function (item) {
      const s = Number(item.dataset.step);
      item.classList.toggle('is-active', s === n);
      item.classList.toggle('is-done', s < n);
    });
    el.action.innerHTML = ACTION_LABEL[n] + (n === 3 ? ' <i class="bi bi-lock-fill ms-1"></i>' : ' <i class="bi bi-arrow-right ms-1"></i>');
    if (n === 3) renderReview();
    updateAction();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function submit() {
    const tab = EW.reserveTab();
    state.busy = true;
    updateAction();
    EW.setBusy(el.action, true, 'Reserving your slot');
    const p = patient();
    const g = gstClaim();
    const res = await EW.api(root.dataset.createUrl, {
      method: 'POST',
      data: {
        vendor_id: Number(root.dataset.vendorId), service_ids: ids, date: picker.state.date, time: picker.state.time,
        patient_name: p.name, patient_age: p.age, patient_gender: p.gender, patient_mobile: p.mobile, notes: p.notes,
        gst_number: g ? g.number : '', gst_address: g ? g.address : '',
      },
    });
    if (res.success) {
      state.payUrl = res.data.pay_url;
      state.busy = false;
      EW.setBusy(el.action, false);
      el.action.disabled = false;
      el.action.innerHTML = '<i class="bi bi-credit-card me-2"></i>Open payment page';
      if (EW.goToPayment(state.payUrl, tab)) EW.toast('Payment opened in a new tab. Finish it there and this page will update.');
      return;
    }
    if (tab) tab.close();
    state.busy = false;
    EW.setBusy(el.action, false);
    EW.toast(res.error || 'Could not create your booking. Please try again.');
    if (res.httpStatus === 409) {
      setStep(1);
      picker.load(picker.state.date);
    }
    updateAction();
  }

  el.action.addEventListener('click', function () {
    if (state.payUrl) { EW.goToPayment(state.payUrl); return; }
    if (state.busy || !stepValid()) return;
    if (state.step < 3) setStep(state.step + 1);
    else submit();
  });

  el.back.addEventListener('click', function (e) {
    if (state.step > 1) { e.preventDefault(); setStep(state.step - 1); }
  });

  document.querySelector('[data-who]').parentElement.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-who]');
    if (!btn) return;
    state.who = btn.dataset.who;
    this.querySelectorAll('button').forEach(function (b) { b.classList.toggle('is-active', b === btn); });
    el.name.value = state.who === 'self' ? root.dataset.name : '';
    el.mobile.value = state.who === 'self' ? root.dataset.mobile : '';
    updateAction();
  });

  $('p-gender').addEventListener('click', function (e) {
    const btn = e.target.closest('[data-gender]');
    if (!btn) return;
    state.gender = state.gender === btn.dataset.gender ? '' : btn.dataset.gender;
    this.querySelectorAll('button').forEach(function (b) { b.classList.toggle('is-active', b.dataset.gender === state.gender); });
  });

  [el.name, el.age, el.mobile, el.gstNumber, el.gstAddress].forEach(function (input) {
    input.addEventListener('input', function () {
      if (input === el.gstNumber) input.value = input.value.toUpperCase().replace(/[^A-Z0-9]/g, '');
      const message = patientError();
      el.error.hidden = !message || !input.value;
      el.error.textContent = message;
      updateAction();
    });
  });

  el.gstToggle.addEventListener('click', function () {
    const open = el.gstFields.hidden;
    el.gstFields.hidden = !open;
    el.gstToggle.setAttribute('aria-expanded', String(open));
    if (open) el.gstNumber.focus();
    else el.error.hidden = true;
    updateAction();
  });

  async function init() {
    el.name.value = root.dataset.name;
    el.mobile.value = root.dataset.mobile;
    const [vendorRes, quoteRes] = await Promise.all([
      EW.api(root.dataset.vendorUrl + '?vendor_id=' + root.dataset.vendorId),
      EW.api(root.dataset.quoteUrl, { method: 'POST', data: { vendor_id: Number(root.dataset.vendorId), service_ids: ids } }),
    ]);
    if (!quoteRes.success) {
      el.summary.innerHTML = '<div class="empty-state"><i class="bi bi-exclamation-circle"></i>' + esc(quoteRes.error || 'These services are not available to book.') +
        '<br><a class="btn btn-ew" href="' + root.dataset.partnerUrl + '">Choose services</a></div>';
      panels[1].hidden = true;
      el.action.disabled = true;
      return;
    }
    state.vendor = vendorRes.success ? vendorRes.data.vendor : null;
    state.quote = quoteRes.data;
    el.sub.textContent = state.vendor ? state.vendor.name : state.quote.category;
    renderSummary();
    picker.load();
  }

  init();
})();
