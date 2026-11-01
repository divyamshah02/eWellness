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
  const panel = function (title, inner) { return '<section class="account-card mb-3"><h2 class="h6 fw-bold mb-3">' + title + '</h2>' + inner + '</section>'; };

  function docUrl(d) { return root.dataset.document + '?appointment_id=' + id + '&document_id=' + d.id; }

  function actionsPanel(a) {
    const buttons = [];
    if (a.can_accept) buttons.push('<button class="btn btn-ew" data-act="accept"><i class="bi bi-check2-circle me-1"></i>Accept booking</button>');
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
        '<a class="v-iconbtn" href="' + docUrl(d) + '" target="_blank" rel="noopener" aria-label="Open ' + esc(d.title) + '"><i class="bi bi-box-arrow-up-right"></i></a>' +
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

    const pending = d.pending_reschedule
      ? '<div class="v-banner"><i class="bi bi-hourglass-split"></i><div>New time proposed: ' + esc(d.pending_reschedule.date_label) + ', ' + esc(d.pending_reschedule.time) + '. Waiting for the customer to confirm.</div></div>' : '';
    const reschedInfo = d.reschedule_count ? '<p class="v-help">Rescheduled ' + d.reschedule_count + ' time(s). Originally ' + esc(d.original) + '.</p>' : '';

    const main =
      pending +
      panel('Visit', rows([
        ['Date', esc(d.date_label)], ['Time', esc(d.time)],
        ['Visit', esc(d.visit_label || 'Not marked yet')], ['Report', esc(d.report_label || '-')],
      ]) + reschedInfo) +
      actionsPanel(d.actions) +
      panel('Tests booked', d.items.map(function (i) {
        return '<div class="v-row"><span>' + esc(i.name) + (i.quantity > 1 ? ' x' + i.quantity : '') +
          (i.fasting ? '<br><small class="text-danger">Fasting required</small>' : '') +
          (i.preparation ? '<br><small>' + esc(i.preparation) + '</small>' : '') + '</span><b>' + EW.rupee(i.rate) + '</b></div>';
      }).join('') + '<div class="v-row is-total"><span>Your payable</span><b>' + EW.rupee(d.payable) + '</b></div>' +
        (d.settled ? '<p class="v-help">Included in a payout.</p>' : '')) +
      documentsPanel();

    const side =
      panel('Patient', rows([
        ['Name', esc(d.patient.name)], ['Age', esc(d.patient.age || '-')], ['Gender', esc(d.patient.gender || '-')],
        ['Mobile', d.patient.mobile ? '<a href="tel:' + esc(d.patient.mobile) + '">' + esc(d.patient.mobile) + '</a>' : '-'],
        ['Booked by', esc(d.customer.name)],
      ]) + (d.customer_notes ? '<p class="v-help"><b>Customer note:</b> ' + esc(d.customer_notes) + '</p>' : '')) +
      panel('Notes and remarks',
        '<textarea id="remarks" class="v-input" rows="4" maxlength="2000" placeholder="Add remarks about this appointment" aria-label="Remarks"' +
        (d.actions.can_edit_notes ? '' : ' disabled') + '>' + esc(d.vendor_remarks) + '</textarea>' +
        (d.actions.can_edit_notes ? '<button class="btn btn-ew-outline mt-2" data-act="save-remarks">Save remarks</button>' : '')) +
      panel('Timeline', d.timeline.length ? '<div class="v-rows">' + d.timeline.map(function (t) {
        return '<div class="v-row"><span>' + esc(t.label) + (t.note ? '<br><small>' + esc(t.note) + '</small>' : '') + '</span><b>' + esc(t.at) + '</b></div>';
      }).join('') + '</div>' : '<p class="v-help">No activity yet.</p>');

    body.innerHTML = '<div class="v-cols v-cols--detail"><div>' + main + '</div><div>' + side + '</div></div>';
  }

  async function post(url, payload, button, busyLabel) {
    EW.setBusy(button, true, busyLabel);
    const res = await EW.api(url, { method: 'POST', data: Object.assign({ appointment_id: id }, payload || {}) });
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
      case 'accept': post(root.dataset.accept, {}, btn, 'Accepting'); break;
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
