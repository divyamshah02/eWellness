(function () {
  'use strict';

  const root = document.getElementById('appt');
  if (!root) return;

  const esc = EW.esc;
  const body = document.getElementById('appt-body');
  const refEl = document.getElementById('appt-ref');
  const sheetEl = document.getElementById('resched-sheet');
  const confirmBtn = document.getElementById('rs-confirm');
  const justPaid = root.dataset.paid === '1';

  const ICONS = {
    pending_payment: 'bi-hourglass-split', awaiting_vendor: 'bi-clock-history', confirmed: 'bi-check-lg',
    completed: 'bi-patch-check', cancelled: 'bi-x-lg', expired: 'bi-x-lg',
  };

  let data = null;
  let picker = null;

  function heroCopy(a) {
    if (justPaid && a.payment_status === 'paid') return 'Payment received. Your booking reference is ' + a.reference + '.';
    switch (a.status) {
      case 'pending_payment': return 'Complete the payment to confirm your slot.';
      case 'awaiting_vendor': return 'The partner is confirming your slot. We will notify you.';
      case 'confirmed': return 'Your slot is confirmed. Please arrive 10 minutes early.';
      case 'cancelled': return 'This appointment was cancelled.';
      case 'expired': return 'The payment window closed and the slot was released.';
      default: return 'Reference ' + a.reference;
    }
  }

  function row(icon, label, value) {
    return '<div class="detail-row"><i class="bi ' + icon + '"></i><div><small>' + label + '</small><strong>' + esc(value) + '</strong></div></div>';
  }

  function render(a) {
    data = a;
    refEl.textContent = a.reference;
    const bad = a.status === 'cancelled' || a.status === 'expired';
    const good = a.payment_status === 'paid' && !bad;
    const patient = a.patient.name + (a.patient.age != null ? ', ' + a.patient.age + ' yrs' : '') + (a.patient.gender ? ', ' + a.patient.gender : '');

    const actions = [];
    if (a.pay_url) actions.push('<a class="btn btn-ew btn-ew-lg" href="' + esc(a.pay_url) + '"><i class="bi bi-credit-card me-2"></i>Complete payment</a>');
    if (a.can_reschedule) actions.push('<button class="btn btn-ew-outline btn" type="button" data-bs-toggle="offcanvas" data-bs-target="#resched-sheet"><i class="bi bi-calendar2-week me-1"></i>Reschedule</button>');
    if (a.vendor.phone) actions.push('<a class="btn btn-ew-outline btn" href="tel:' + esc(a.vendor.phone) + '"><i class="bi bi-telephone-fill me-1"></i>Call partner</a>');
    actions.push('<a class="btn btn-ew-outline btn" href="' + esc(EW.directionsUrl(a.vendor)) + '" target="_blank" rel="noopener"><i class="bi bi-sign-turn-right-fill me-1"></i>Directions</a>');

    const timeline = a.timeline.length
      ? '<section class="panel"><h2>Progress</h2><ol class="timeline">' + a.timeline.map(function (t) {
        return '<li>' + esc(t.label) + '<small>' + esc(t.at) + (t.note ? ' &middot; ' + esc(t.note) : '') + '</small></li>';
      }).join('') + '</ol></section>' : '';

    const support = [];
    if (a.support && a.support.phone) support.push('<a class="btn btn-ew-outline btn" href="tel:' + esc(a.support.phone) + '"><i class="bi bi-headset me-1"></i>Call support</a>');
    if (a.support && a.support.whatsapp) {
      const text = encodeURIComponent('Hi, I need help with my appointment ' + a.reference + ' at ' + a.vendor.name + ' on ' + a.date_label + ', ' + a.time + '.');
      support.push('<a class="btn btn-ew-outline btn" href="https://wa.me/' + esc(String(a.support.whatsapp).replace(/\D/g, '')) + '?text=' + text + '" target="_blank" rel="noopener"><i class="bi bi-whatsapp me-1"></i>WhatsApp</a>');
    }
    const help = '<section class="help-block"><h3>Need help with this booking?</h3>' +
      '<p>Cancellation, refunds, a wrong detail or a change the partner cannot make: our team will sort it out. Quote reference ' + esc(a.reference) + '.</p>' +
      (support.length ? '<div class="action-row">' + support.join('') + '</div>' : '<p class="mb-0">Support contact details are not available right now.</p>') + '</section>';

    body.innerHTML =
      '<section class="status-hero' + (good ? ' is-success' : '') + (bad ? ' is-warn' : '') + '">' +
      '<div class="status-hero__icon"><i class="bi ' + (ICONS[a.status] || 'bi-calendar-check') + '"></i></div>' +
      '<h1>' + esc(a.status_label) + '</h1><p>' + esc(heroCopy(a)) + '</p></section>' +
      '<div class="book-layout mt-3"><div>' +
      '<section class="panel"><h2>Visit details</h2><div class="detail-list">' +
      row('bi-hospital', 'Partner', a.vendor.name) +
      row('bi-calendar-check', 'When', a.date_label + ', ' + a.time) +
      row('bi-geo-alt', 'Address', a.vendor.address) +
      row('bi-person', 'Patient', patient) +
      row('bi-clipboard2-pulse', 'Service', a.category) +
      (a.notes ? row('bi-chat-left-text', 'Notes', a.notes) : '') + '</div>' +
      (a.fasting ? '<div class="notice"><i class="bi bi-exclamation-triangle-fill"></i><span>Fasting is required for this appointment. Check your test preparation instructions.</span></div>' : '') +
      (!a.can_reschedule && a.reschedule_blocked_reason && !bad && a.status !== 'completed' ? '<div class="notice"><i class="bi bi-info-circle-fill"></i><span>' + esc(a.reschedule_blocked_reason) + '</span></div>' : '') +
      '<div class="action-row">' + actions.join('') + '</div></section>' + timeline + '</div>' +
      '<aside><div class="summary-card"><h2>Payment</h2>' +
      '<div class="summary-vendor">' + esc(a.payment_status_label) + '</div>' +
      a.items.map(function (i) { return '<div class="summary-line"><span>' + esc(i.name) + '</span><span>' + EW.rupee(i.price) + '</span></div>'; }).join('') +
      (a.amounts.gst ? '<div class="summary-line"><span>GST</span><span>' + EW.rupee(a.amounts.gst) + '</span></div>' : '') +
      '<div class="summary-line is-total"><span>Total</span><span>' + EW.rupee(a.amounts.total) + '</span></div>' +
      (a.amounts.paid ? '<div class="summary-line is-saving"><span>Paid</span><span>' + EW.rupee(a.amounts.paid) + '</span></div>' : '') +
      '</div>' + help + '</aside></div>';
  }

  async function load() {
    const res = await EW.api(root.dataset.url + '?appointment_id=' + root.dataset.id);
    if (!res.success) {
      body.innerHTML = '<div class="empty-state"><i class="bi bi-emoji-frown"></i>' + esc(res.error || 'Appointment not found.') +
        '<br><a class="btn btn-ew" href="' + root.dataset.homeUrl + '">Go home</a></div>';
      return;
    }
    render(res.data);
  }

  sheetEl.addEventListener('show.bs.offcanvas', function () {
    if (!picker) {
      picker = EW.schedulePicker({
        dateEl: document.getElementById('rs-dates'), slotEl: document.getElementById('rs-slots'), vendorId: data.vendor.id,
        appointmentId: data.id, url: root.dataset.scheduleUrl,
        onChange: function (s) { confirmBtn.disabled = !(s.date && s.time); },
      });
    }
    confirmBtn.disabled = true;
    picker.load();
  });

  confirmBtn.addEventListener('click', async function () {
    const s = picker.state;
    if (!s.date || !s.time) return;
    EW.setBusy(confirmBtn, true, 'Rescheduling');
    const res = await EW.api(root.dataset.rescheduleUrl, { method: 'POST', data: { appointment_id: data.id, date: s.date, time: s.time, reason: '' } });
    EW.setBusy(confirmBtn, false);
    if (!res.success) {
      EW.toast(res.error || 'Could not reschedule. Please try another slot.');
      return;
    }
    bootstrap.Offcanvas.getOrCreateInstance(sheetEl).hide();
    render(res.data);
    EW.toast('Appointment rescheduled.');
  });

  load();
})();
