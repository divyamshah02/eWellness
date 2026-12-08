(function () {
  'use strict';
  const root = document.getElementById('vap');
  const body = document.getElementById('vap-body');
  const esc = EW.esc;
  const V = EW.v;
  const id = Number(root.dataset.id);
  let data = null;

  function rows(list) {
    return '<div class="v-rows">' + list.filter(Boolean).map(function (r) {
      return '<div class="v-row' + (r[2] ? ' is-total' : '') + '"><span>' + esc(r[0]) + '</span><b>' + r[1] + '</b></div>';
    }).join('') + '</div>';
  }
  const panel = function (title, inner) { return '<section class="account-card mb-3"><h2 class="h4 fw-bold mb-2 mt-4">' + title + '</h2>' + inner + '<hr></section>'; };

  function docUrl(d) { return root.dataset.document + '?appointment_id=' + id + '&document_id=' + d.id; }

  function actionsPanel(a) {
    const buttons = [];
    if (a.can_accept) buttons.push('<button class="btn btn-ew" data-act="accept"><i class="bi bi-check2-circle me-1"></i>Approve booking</button>');
    if (a.can_answer_reschedule) {
      buttons.push('<button class="btn btn-ew" data-act="approve-time"><i class="bi bi-check2-circle me-1"></i>Approve new time</button>');
      const counter = data.pending_reschedule && data.pending_reschedule.is_counter;
      if (!counter) buttons.push('<button class="btn btn-ew-outline" data-act="decline-time"><i class="bi bi-x-circle me-1"></i>Decline</button>');
      buttons.push('<button class="btn btn-ew-outline" data-act="reschedule"><i class="bi bi-calendar2-week me-1"></i>Suggest another time</button>');
    }
    if (a.can_mark_visit) {
      buttons.push('<button class="btn btn-ew" data-act="visited"><i class="bi bi-person-check me-1"></i>Patient visited</button>');
      buttons.push('<button class="btn btn-ew-danger" data-act="not-visited"><i class="bi bi-person-x me-1"></i>Did not visit</button>');
    }
    if (a.can_reschedule) buttons.push('<button class="btn btn-ew-outline" data-act="reschedule"><i class="bi bi-calendar2-week me-1"></i>Reschedule</button>');
    if (!buttons.length && !a.mark_visit_hint) return '';
    return panel('Actions', (buttons.length ? '<div class="v-actions">' + buttons.join('') + '</div>' : '') +
      (a.mark_visit_hint && !a.can_mark_visit && data.status === 'confirmed' ? '<p class="v-help">' + esc(a.mark_visit_hint) + '</p>' : ''));
  }

  function documentsPanel() {
    const a = data.actions;
    const list = data.documents.length ? data.documents.map(function (d) {
      return '<div class="v-doc"><i class="bi ' + (d.is_image ? 'bi-file-earmark-image' : 'bi-file-earmark-pdf') + '"></i>' +
        '<div class="v-doc__body"><strong>' + esc(d.title) + '</strong><small>' + esc(d.type_label) + ' &middot; ' + esc(d.size) + ' &middot; ' + esc(d.uploaded_at) + '</small>' +
        (d.remarks ? '<small>' + esc(d.remarks) + '</small>' : '') + '</div>' +
        '<button type="button" class="v-iconbtn" data-view="' + d.id + '" aria-label="View ' + esc(d.title) + '"><i class="bi bi-eye"></i></button>' +
        '<a class="v-iconbtn" href="' + docUrl(d) + '&download=1" download aria-label="Download ' + esc(d.title) + '"><i class="bi bi-download"></i></a>' +
        (a.can_upload ? '<button type="button" class="v-iconbtn is-danger" data-del="' + d.id + '" aria-label="Remove ' + esc(d.title) + '"><i class="bi bi-trash"></i></button>' : '') + '</div>';
    }).join('') : V.empty('bi-folder2-open', a.can_upload ? 'No files yet. Upload the prescription and report.' : 'Files can be uploaded after the visit is marked.');
    const upload = a.can_upload
      ? '<div class="v-actions mt-3"><button class="btn btn-ew-outline" data-act="upload"><i class="bi bi-upload me-1"></i>Upload file</button>' +
        '<button class="btn btn-ew" data-act="submit"><i class="bi bi-send-check me-1"></i>Submit report</button></div>' +
        '<p class="v-help">Upload at least one report file, then submit. Prescriptions and notes are optional.</p>' : '';
    const done = a.report_locked ? '<div class="v-banner mt-3" style="background:#e3f6ea;color:#17613a"><i class="bi bi-patch-check"></i><div>Report submitted: ' + esc(data.report_label) + '.</div></div>' : '';
    return panel('Prescription, reports and files', list + upload + done);
  }

  function render() {
    const d = data;
    document.getElementById('vap-title').textContent = d.reference;
    document.getElementById('vap-sub').textContent = d.category;
    document.getElementById('vap-status').innerHTML = V.badge(d.status_label, d.status);

    const pr = d.pending_reschedule;
    const pending = pr
      ? '<div class="v-banner"><i class="bi bi-hourglass-split"></i><div>' +
        '<strong>' + (pr.by === 'customer'
          ? (pr.is_counter ? 'The customer suggested another time instead of yours' : 'The customer asked to reschedule')
          : 'Waiting for the customer to answer your new time') + '</strong><br>' +
        'Current: <s>' + esc(pr.old_date_label) + ', ' + esc(pr.old_time) + '</s><br>' +
        (pr.by === 'customer' ? 'Requested: <b>' : 'Proposed: <b>') + esc(pr.date_label) + ', ' + esc(pr.time) + '</b>' +
        (pr.reason ? '<br>Reason: ' + esc(pr.reason) : '') + '</div></div>' : '';
    const cancelled = d.cancellation
      ? '<div class="v-banner is-bad"><i class="bi bi-x-circle"></i><div><strong>Cancelled by ' + esc(d.cancellation.by_label) + '</strong>' +
        (d.cancellation.at ? '<br>' + esc(d.cancellation.at) : '') +
        (d.cancellation.reason ? '<br>Reason: ' + esc(d.cancellation.reason) : '') +
        '<br>The slot is free again. You do not need to do anything.</div></div>' : '';
    const reschedInfo = d.reschedule_count ? '<p class="v-help">Rescheduled ' + d.reschedule_count + ' time(s). Originally ' + esc(d.original) + '.</p>' : '';

    const main =
      cancelled + pending +
      actionsPanel(d.actions) +
      panel('Visit Details', rows([
        ['Date', esc(d.date_label)], ['Time', esc(d.time)],
        ['Visit', esc(d.visit_label || 'Not marked yet')], ['Report', esc(d.report_label || '-')],
      ]) + reschedInfo) +      
      panel('Patient', rows([
        ['Name', esc(d.patient.name)], ['Age', esc(d.patient.age || '-')], ['Gender', esc(d.patient.gender || '-')],
        ['Mobile', d.patient.mobile ? '<a href="tel:' + esc(d.patient.mobile) + '">' + esc(d.patient.mobile) + '</a>' : '-'],
        ['Booked by', esc(d.customer.name)],
      ]) + (d.customer_notes ? '<p class="v-help"><b>Customer note:</b> ' + esc(d.customer_notes) + '</p>' : '')) +
      panel('Tests booked (your rate before GST)', d.items.map(function (i) {
        return '<div class="v-row"><span>' + esc(i.name) + (i.quantity > 1 ? ' x' + i.quantity : '') +
          (i.fasting ? '<br><small class="text-danger">Fasting required</small>' : '') +
          (i.preparation ? '<br><small>' + esc(i.preparation) + '</small>' : '') + '</span><b>' + EW.rupee(i.rate) + '</b></div>';
      }).join('') +
        (d.gst > 0 ? '<div class="v-row"><span>Total before GST</span><b>' + EW.rupee(d.taxable) + '</b></div><div class="v-row"><span>GST</span><b>' + EW.rupee(d.gst) + '</b></div>' : '') +
        '<div class="v-row is-total"><span>Your payable' + (d.gst > 0 ? ' (incl. GST)' : '') + '</span><b>' + EW.rupee(d.payable) + '</b></div>' +
        (d.settled ? '<p class="v-help">Included in a payout.</p>' : '')) +
      documentsPanel();

    const side =
      panel('Notes and remarks',
        '<textarea id="remarks" class="v-input" rows="4" maxlength="2000" placeholder="Add remarks about this appointment" aria-label="Remarks"' +
        (d.actions.can_edit_notes ? '' : ' disabled') + '>' + esc(d.vendor_remarks) + '</textarea>' +
        (d.actions.can_edit_notes ? '<button class="btn btn-ew-outline mt-2" data-act="save-remarks">Save remarks</button>' : '')) +
      panel('Timeline', d.timeline.length ? '<ol class="v-timeline">' + d.timeline.slice().reverse().map(function (t, i) {
        return '<li class="v-tl' + (i === 0 ? ' is-latest' : '') + '"><span class="v-tl__dot" aria-hidden="true"></span>' +
          '<div class="v-tl__body"><strong>' + esc(t.label) + '</strong>' +
          (t.note ? '<p>' + esc(t.note) + '</p>' : '') +
          '<time>' + esc(t.at) + '</time></div></li>';
      }).join('') + '</ol>' : '<p class="v-help">No activity yet.</p>');

    body.innerHTML = '<div class="v-cols v-cols--detail"><div>' + main + '</div><div>' + side + '</div></div>';
  }

  async function post(url, payload, button, busyLabel) {
    EW.setBusy(button, true, busyLabel);
    const api_data = payload instanceof FormData ? payload : Object.assign({ appointment_id: id }, payload || {});
    const res = await EW.api(url, { method: 'POST', data: api_data });
    EW.setBusy(button, false);
    if (!res.success) { EW.toast(res.error || 'Could not complete that.'); return null; }
    data = res.data;
    render();
    return res;
  }

  function visitModal(visited) {
    const m = V.modal(visited ? 'Patient visited' : 'Patient did not visit',
      (visited ? '' : V.field('Reason (required)', '<select id="m-reason" class="v-input"><option value="">Select a reason</option><option>Patient did not arrive</option><option>Patient cancelled at the centre</option><option>Patient was unwell</option><option>Other</option></select>') +
        V.field('Details', '<input id="m-reason-text" class="v-input" maxlength="200" placeholder="Add more detail (optional)">')) +
      V.field('Remarks', '<textarea id="m-remarks" class="v-input" maxlength="2000" placeholder="Anything we should know?"></textarea>'),
      '<button class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button><button class="btn btn-ew" id="m-save">Confirm</button>');
    m.el.querySelector('#m-save').addEventListener('click', async function (e) {
      const reason = visited ? '' : [m.el.querySelector('#m-reason').value, m.el.querySelector('#m-reason-text').value.trim()].filter(Boolean).join(': ');
      if (!visited && reason.length < 3) { EW.toast('Please select the reason the patient did not visit.'); return; }
      const ok = await post(root.dataset.visit, { visited: visited, reason: reason, remarks: m.el.querySelector('#m-remarks').value.trim() }, e.currentTarget, 'Saving');
      if (ok) m.close();
    });
  }

  function declineTimeModal() {
    const m = V.modal('Decline the new time',
      '<p class="v-help">The customer keeps the original slot and receives your reason by email.</p>' +
      V.field('Reason (required)', '<input id="d-reason" class="v-input" maxlength="200" placeholder="e.g. That slot is already full">'),
      '<button class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button><button class="btn btn-ew-danger" id="d-save">Decline</button>');
    m.el.querySelector('#d-save').addEventListener('click', async function (e) {
      const reason = m.el.querySelector('#d-reason').value.trim();
      if (reason.length < 3) { EW.toast('Please add a short reason.'); return; }
      const ok = await post(root.dataset.rescheduleAnswer, { accept: false, reason: reason }, e.currentTarget, 'Declining');
      if (ok) { m.close(); EW.toast('Request declined.'); }
    });
  }

  function rescheduleModal() {
    const m = V.modal('Reschedule appointment',
      '<div class="date-strip" id="r-dates" style="display:flex;gap:.5rem;overflow-x:auto;padding-bottom:.5rem"></div><div id="r-slots" class="mt-2"></div>' +
      V.field('Reason', '<input id="r-reason" class="v-input" maxlength="200" placeholder="Why does this need to move?">'),
      '<button class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button><button class="btn btn-ew" id="r-save" disabled>Propose time</button>');
    const save = m.el.querySelector('#r-save');
    const picker = EW.schedulePicker({
      url: root.dataset.slots, vendorId: 0, appointmentId: id,
      dateEl: m.el.querySelector('#r-dates'), slotEl: m.el.querySelector('#r-slots'),
      onChange: function (s) { save.disabled = !s.time; },
    });
    picker.load();
    save.addEventListener('click', async function () {
      const ok = await post(root.dataset.reschedule, { date: picker.state.date, time: picker.state.time, reason: m.el.querySelector('#r-reason').value.trim() }, save, 'Sending');
      if (ok) { m.close(); EW.toast('Reschedule sent.'); }
    });
  }

  function uploadModal() {
    const m = V.modal('Upload a file',
      V.field('Type', '<select id="u-type" class="v-input"><option value="report">Report</option><option value="prescription">Prescription</option><option value="other">Other</option></select>') +
      V.field('File', '<input type="file" id="u-file" class="v-input" accept=".pdf,.jpg,.jpeg,.png,.webp">', 'PDF or image, up to 10 MB') +
      V.field('Title', '<input id="u-title" class="v-input" maxlength="200" placeholder="e.g. CBC report">') +
      V.field('Remarks', '<input id="u-remarks" class="v-input" maxlength="1000" placeholder="Optional note">'),
      '<button class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button><button class="btn btn-ew" id="u-save">Upload</button>');
    m.el.querySelector('#u-save').addEventListener('click', async function (e) {
      const file = m.el.querySelector('#u-file').files[0];
      if (!file) { EW.toast('Choose a file to upload.'); return; }
      const form = new FormData();
      form.append('appointment_id', id);
      form.append('file', file);
      form.append('document_type', m.el.querySelector('#u-type').value);
      form.append('title', m.el.querySelector('#u-title').value.trim());
      form.append('remarks', m.el.querySelector('#u-remarks').value.trim());
      const ok = await post(root.dataset.upload, form, e.currentTarget, 'Uploading');
      if (ok) m.close();
    });
  }

  body.addEventListener('click', async function (e) {
    const view = e.target.closest('[data-view]');
    if (view) {
      const doc = data.documents.filter(function (d) { return String(d.id) === view.dataset.view; })[0];
      if (doc) {
        EW.openDocument({
          url: docUrl(doc), downloadUrl: docUrl(doc) + '&download=1', title: doc.title,
          subtitle: doc.type_label + ' \u00b7 ' + doc.size, filename: doc.filename,
          type: doc.is_pdf ? 'pdf' : (doc.is_image ? 'image' : undefined),
        });
      }
      return;
    }
    const del = e.target.closest('[data-del]');
    if (del) {
      if (await V.confirm('Remove file', 'This file will be removed from the appointment.', 'Remove')) {
        await post(root.dataset.deleteDoc, { document_id: Number(del.dataset.del) });
      }
      return;
    }
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    switch (btn.dataset.act) {
      case 'accept': post(root.dataset.accept, {}, btn, 'Approving').then(function (r) { if (r) EW.toast('Booking approved. The customer has been emailed.'); }); break;
      case 'approve-time':
        post(root.dataset.rescheduleAnswer, { accept: true }, btn, 'Approving').then(function (r) { if (r) EW.toast('New time approved.'); });
        break;
      case 'decline-time': declineTimeModal(); break;
      case 'visited': visitModal(true); break;
      case 'not-visited': visitModal(false); break;
      case 'reschedule': rescheduleModal(); break;
      case 'upload': uploadModal(); break;
      case 'save-remarks': post(root.dataset.remarks, { remarks: document.getElementById('remarks').value }, btn, 'Saving').then(function (r) { if (r) EW.toast('Remarks saved.'); }); break;
      case 'submit':
        if (await V.confirm('Submit report', 'Once submitted you cannot change the files. Continue?', 'Submit')) {
          post(root.dataset.submit, {}, btn, 'Submitting').then(function (r) { if (r) EW.toast('Report submitted.'); });
        }
        break;
    }
  });

  EW.api(root.dataset.detail + '?appointment_id=' + id).then(function (res) {
    if (!res.success) { body.innerHTML = V.error(res.error); return; }
    data = res.data;
    render();
  });
})();
