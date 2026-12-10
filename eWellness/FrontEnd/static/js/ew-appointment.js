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
      case 'awaiting_vendor': return 'Your payment is received. The appointment is booked once the care center approves it, and we will notify you.';
      case 'confirmed': return 'The care center approved your appointment. Please arrive 10 minutes early.';
      case 'reschedule_pending':
        return a.pending_reschedule && a.pending_reschedule.by === 'vendor'
          ? 'The care center is not available at your original time and proposed a new one. Accept it, or suggest another time.'
          : 'Your new time is waiting for the care center to approve it.';
      case 'cancelled': return 'This appointment was cancelled.';
      case 'expired': return 'The payment window closed and the slot was released.';
      default: return 'Reference ' + a.reference;
    }
  }

  function row(icon, label, value) {
    return '<div class="detail-row"><i class="bi ' + icon + '"></i><div><small>' + label + '</small><strong>' + esc(value) + '</strong></div></div>';
  }

  function documentUrl(d, download) {
    return root.dataset.documentUrl + '?appointment_id=' + data.id + '&document_id=' + d.id + (download ? '&download=1' : '');
  }

  function reportsPanel(a) {
    const docs = a.documents || [];
    if (!docs.length) {
      return a.status === 'completed'
        ? '<section class="panel" id="reports"><h2>Reports</h2><p class="report-empty">Your report will appear here as soon as the centre submits it.</p></section>'
        : '';
    }
    return '<section class="panel" id="reports"><h2>Your reports</h2><div class="report-list">' + docs.map(function (d) {
      return '<div class="report-item"><i class="bi ' + (d.is_image ? 'bi-file-earmark-image' : 'bi-file-earmark-pdf') + '" aria-hidden="true"></i>' +
        '<div class="report-item__body"><strong>' + esc(d.title) + '</strong><small>' + esc(d.type_label) + ' &middot; ' + esc(d.size) + ' &middot; ' + esc(d.uploaded_at) + '</small>' +
        (d.remarks ? '<small>' + esc(d.remarks) + '</small>' : '') + '</div>' +
        '<div class="report-item__actions"><button type="button" class="btn btn-ew" data-view-doc="' + d.id + '"><i class="bi bi-eye"></i>View</button>' +
        '<a class="btn btn-ew-outline" href="' + esc(documentUrl(d, true)) + '" download aria-label="Download ' + esc(d.title) + '"><i class="bi bi-download"></i></a></div></div>';
    }).join('') + '</div></section>';
  }

  function refundCopy(c) {
    const r = c.refund;
    if (r.state === 'pending') return 'Your refund of ' + EW.rupee(r.amount) + ' is being processed. It usually reaches your original payment method within 5 to 7 working days.';
    if (r.state === 'completed') return 'Your refund of ' + EW.rupee(r.amount) + ' was completed' + (r.completed_at ? ' on ' + r.completed_at : '') + (r.reference ? '. Reference ' + r.reference : '') + '.';
    if (r.state === 'failed') return 'We could not complete your refund yet. Our team will contact you.';
    return c.paid > 0 ? 'No refund is due. The cancellation charge covers the amount you paid.' : 'No payment was taken, so there is nothing to refund.';
  }

  function cancellationPanel(a) {
    const c = a.cancellation;
    if (!c) return '';
    return '<section class="panel cancel-panel"><h2>Cancellation</h2><div class="detail-list">' +
      row('bi-x-circle', 'Cancelled by', c.by_label + (c.at ? ' on ' + c.at : '')) +
      (c.reason ? row('bi-chat-left-text', 'Reason', c.reason) : '') +
      (c.paid > 0 ? row('bi-wallet2', 'You paid', EW.rupee(c.paid)) : '') +
      (c.charge > 0 ? row('bi-percent', 'Cancellation charge', EW.rupee(c.charge)) : '') + '</div>' +
      (c.paid > 0 || c.refund.state !== 'none'
        ? '<div class="refund-status is-' + esc(c.refund.state) + '"><span class="refund-status__tag">' + esc(c.refund.label) + '</span><p>' + esc(refundCopy(c)) + '</p></div>'
        : '') + '</section>';
  }

  function render(a) {
    data = a;
    refEl.textContent = a.reference;
    const bad = a.status === 'cancelled' || a.status === 'expired';
    const good = a.payment_status === 'paid' && !bad;
    const patient = a.patient.name + (a.patient.age != null ? ', ' + a.patient.age + ' yrs' : '') + (a.patient.gender ? ', ' + a.patient.gender : '');

    const pr = a.pending_reschedule;
    const asksCustomer = !!pr && pr.by === 'vendor';
    const changeBanner = pr
      ? '<section class="panel approval-panel"><h2>' + (asksCustomer ? 'Care center proposed a new time' : 'Waiting for care center approval') + '</h2>' +
        '<div class="approval-card__times"><div><dt>Current</dt><dd class="is-old">' + esc(pr.old_date_label + ', ' + pr.old_time) + '</dd></div>' +
        '<div><dt>' + (asksCustomer ? 'Proposed' : 'You asked for') + '</dt><dd class="is-new">' + esc(pr.date_label + ', ' + pr.time) + '</dd></div></div>' +
        (pr.reason ? '<p class="approval-card__reason">&ldquo;' + esc(pr.reason) + '&rdquo;</p>' : '') +
        (asksCustomer
          ? '<p class="approval-card__reason">The original time is no longer available with the care center.</p>' +
            '<div class="approval-card__actions"><button type="button" class="btn btn-ew" data-respond="1">Accept new time</button>' +
            '<button type="button" class="btn btn-ew-outline" data-bs-toggle="offcanvas" data-bs-target="#resched-sheet">Suggest another time</button></div>'
          : (pr.is_counter
            ? '<p class="approval-card__reason">The care center will approve your suggested time. We will email you as soon as they answer.</p>'
            : '<div class="approval-card__actions"><button type="button" class="btn btn-ew-outline" data-respond="0">Withdraw request</button></div>')) +
        '</section>'
      : '';

    const actions = [];
    const reports = (a.documents || []);
    const mainReport = reports.filter(function (d) { return d.type === 'report'; })[0] || reports[0];
    if (mainReport) actions.push('<button class="btn btn-ew" type="button" data-view-doc="' + mainReport.id + '"><i class="bi bi-file-earmark-medical me-2"></i>View report</button>');
    if (a.pay_url) actions.push('<a class="btn btn-ew btn-ew-lg" data-pay-link href="' + esc(a.pay_url) + '"' + (EW.OPEN_NEW_TAB ? ' target="_blank" rel="noopener"' : '') + '><i class="bi bi-credit-card me-2"></i>Complete payment</a>');
    if (a.can_reschedule) actions.push('<button class="btn btn-ew-outline btn" type="button" data-bs-toggle="offcanvas" data-bs-target="#resched-sheet"><i class="bi bi-calendar2-week me-1"></i>Reschedule</button>');
    if (a.can_cancel) actions.push('<button class="btn btn-ew-outline btn btn-cancel-outline" type="button" data-bs-toggle="offcanvas" data-bs-target="#cancel-sheet"><i class="bi bi-x-circle me-1"></i>Cancel appointment</button>');
    if (a.vendor.phone) actions.push('<a class="btn btn-ew-outline btn" href="tel:' + esc(a.vendor.phone) + '"><i class="bi bi-telephone-fill me-1"></i>Call care center</a>');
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
      '<p>Cancellation, refunds, a wrong detail or a change the care center cannot make: our team will sort it out. Quote reference ' + esc(a.reference) + '.</p>' +
      (support.length ? '<div class="action-row">' + support.join('') + '</div>' : '<p class="mb-0">Support contact details are not available right now.</p>') + '</section>';

    body.innerHTML =
      '<section class="status-hero' + (good ? ' is-success' : '') + (bad ? ' is-warn' : '') + '">' +
      '<div class="status-hero__icon"><i class="bi ' + (ICONS[a.status] || 'bi-calendar-check') + '"></i></div>' +
      '<h1>' + esc(a.status_label) + '</h1><p>' + esc(heroCopy(a)) + '</p></section>' +
      '<div class="book-layout mt-3"><div>' + changeBanner + cancellationPanel(a) + reportsPanel(a) +
      '<section class="panel"><h2>Visit details</h2><div class="detail-list">' +
      row('bi-hospital', 'Care center', a.vendor.name) +
      row('bi-calendar-check', 'When', a.date_label + ', ' + a.time) +
      row('bi-geo-alt', 'Address', a.vendor.address) +
      row('bi-person', 'Patient', patient) +
      row('bi-clipboard2-pulse', 'Service', a.category) +
      (a.notes ? row('bi-chat-left-text', 'Notes', a.notes) : '') +
      (a.gst_claim ? row('bi-receipt', 'GST invoice', a.gst_claim.number + ', ' + a.gst_claim.address) : '') + '</div>' +
      (a.fasting ? '<div class="notice"><i class="bi bi-exclamation-triangle-fill"></i><span>Fasting is required for this appointment. Check your test preparation instructions.</span></div>' : '') +
      (!a.can_reschedule && a.reschedule_blocked_reason && !bad && a.status !== 'completed' ? '<div class="notice"><i class="bi bi-info-circle-fill"></i><span>' + esc(a.reschedule_blocked_reason) + '</span></div>' : '') +
      (a.cancel_blocked_reason ? '<div class="notice"><i class="bi bi-info-circle-fill"></i><span>' + esc(a.cancel_blocked_reason) + '</span></div>' : '') +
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
    const wantsSuggest = new URLSearchParams(window.location.search).get('suggest') === '1';
    const pr = res.data.pending_reschedule;
    if (wantsSuggest && pr && pr.by === 'vendor') bootstrap.Offcanvas.getOrCreateInstance(sheetEl).show();
  }

  body.addEventListener('click', function (event) {
    const view = event.target.closest('[data-view-doc]');
    if (!view || !data) return;
    const doc = (data.documents || []).filter(function (d) { return String(d.id) === view.dataset.viewDoc; })[0];
    if (!doc) return;
    EW.openDocument({
      url: documentUrl(doc), downloadUrl: documentUrl(doc, true), title: doc.title,
      subtitle: doc.type_label + ' \u00b7 ' + doc.size, filename: doc.filename,
      type: doc.is_pdf ? 'pdf' : (doc.is_image ? 'image' : undefined),
    });
  });

  body.addEventListener('click', async function (event) {
    const btn = event.target.closest('button[data-respond]');
    if (!btn || !data) return;
    const accept = btn.dataset.respond === '1';
    body.querySelectorAll('button[data-respond]').forEach(function (b) { b.disabled = true; });
    const res = await EW.api(root.dataset.respondUrl, { method: 'POST', data: { appointment_id: data.id, accept: accept } });
    if (!res.success) {
      body.querySelectorAll('button[data-respond]').forEach(function (b) { b.disabled = false; });
      EW.toast(res.error || 'Could not save your answer. Please try again.');
      return;
    }
    render(res.data);
    EW.toast(accept ? 'New time accepted.' : 'Done.');
  });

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

  const cancelSheet = document.getElementById('cancel-sheet');
  const cancelBtn = document.getElementById('cancel-confirm');
  const cancelReason = document.getElementById('cancel-reason');

  cancelSheet.addEventListener('show.bs.offcanvas', function () {
    const p = data && data.cancel_preview;
    let html = '<p class="mb-2">' + esc(data.category) + ' at ' + esc(data.vendor.name) + ', ' + esc(data.date_label) + ' at ' + esc(data.time) + '.</p>';
    if (p && p.paid > 0) {
      html += '<div class="summary-line"><span>You paid</span><span>' + EW.rupee(p.paid) + '</span></div>' +
        (p.charge > 0 ? '<div class="summary-line"><span>Cancellation charge</span><span>- ' + EW.rupee(p.charge) + '</span></div>' : '') +
        '<div class="summary-line is-total"><span>' + (p.charge > 0 ? 'You get back' : 'Full refund') + '</span><span>' + EW.rupee(p.refund) + '</span></div>' +
        (p.refund > 0 ? '<p class="text-muted mt-2 mb-0">The refund goes to your original payment method within 5 to 7 working days.</p>' : '');
    } else {
      html += '<p class="text-muted mb-0">No payment was taken for this booking, so there is nothing to refund.</p>';
    }
    document.getElementById('cancel-summary').innerHTML = html;
    cancelReason.value = '';
  });

  cancelBtn.addEventListener('click', async function () {
    EW.setBusy(cancelBtn, true, 'Cancelling');
    const res = await EW.api(root.dataset.cancelUrl, { method: 'POST', data: { appointment_id: data.id, reason: cancelReason.value.trim() } });
    EW.setBusy(cancelBtn, false);
    if (!res.success) {
      EW.toast(res.error || 'Could not cancel this appointment. Please try again.');
      return;
    }
    bootstrap.Offcanvas.getOrCreateInstance(cancelSheet).hide();
    render(res.data);
    EW.toast('Appointment cancelled.');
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
    EW.toast(res.data.status === 'reschedule_pending' ? 'Sent to the care center for approval.' : 'Appointment rescheduled.');
  });

  load();
})();
