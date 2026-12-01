(function () {
  'use strict';
  const root = document.getElementById('tests');
  const esc = EW.esc;
  const V = EW.v;
  const TABS = [['all', 'All'], ['approved', 'Live'], ['pending', 'In review'], ['changes', 'Edits pending'], ['rejected', 'Rejected'], ['inactive', 'Inactive']];
  const state = { status: EW.param('status') || 'all', page: 1 };
  const els = {
    tabs: document.getElementById('t-tabs'), list: document.getElementById('t-list'), pager: document.getElementById('t-pager'),
    q: document.getElementById('t-q'), category: document.getElementById('t-category'), type: document.getElementById('t-type'), sort: document.getElementById('t-sort'),
  };
  let options = null, seq = 0, rowsById = {};

  function drawTabs(counts) {
    els.tabs.innerHTML = TABS.map(function (t) {
      const active = state.status === t[0];
      return '<button type="button" class="filter-chip' + (active ? ' is-active' : '') + '" data-tab="' + t[0] + '" role="tab" aria-selected="' + active + '">' + t[1] +
        (counts ? '<span class="v-count">' + (counts[t[0]] || 0) + '</span>' : '') + '</button>';
    }).join('');
  }

  function statusNote(s) {
    const changes = Object.keys(s.pending_changes).length;
    return s.status === 'rejected'
      ? '<div class="v-svc__note is-bad">Rejected' + (s.rejection_reason ? ': ' + esc(s.rejection_reason) : '') + '. Edit and resubmit.</div>'
      : changes ? '<div class="v-svc__note">Your edits are waiting for approval. The current rates stay live until then.</div>'
      : s.status === 'pending' ? '<div class="v-svc__note">Waiting for approval before customers can book this.</div>' : '';
  }

  function doctorRow(d) {
    rowsById[d.id] = d;
    const info = d.doctor || {};
    const about = [info.qualification, info.experience_years ? info.experience_years + ' yrs experience' : '', info.languages].filter(Boolean).join(' \u00b7 ');
    const changes = Object.keys(d.pending_changes).length;
    return '<div class="v-dr"><div class="v-dr__top"><div class="v-dr__who"><strong>' + esc(info.name || d.name) + '</strong>' +
      (about ? '<small>' + esc(about) + '</small>' : '') + '</div>' +
      V.badge(!d.active ? 'Inactive' : d.status_label, !d.active ? 'rejected' : d.status) + '</div>' +
      '<div class="v-svc__prices"><div><small>MRP (customer pays)</small><b>' + EW.rupee(d.mrp) + '</b></div>' +
      '<div><small>Your rate (excl. GST)</small><b>' + EW.rupee(d.vendor_price) + '</b></div>' +
      '<div><small>GST ' + (d.gst_percent > 0 ? d.gst_percent + '%' : '') + '</small><b>' + (d.gst_amount > 0 ? EW.rupee(d.gst_amount) : 'None') + '</b></div>' +
      '<div><small>You receive</small><b>' + EW.rupee(d.payable) + '</b></div></div>' + statusNote(d) +
      '<div class="v-svc__actions"><button class="btn btn-ew-outline" data-act="edit" data-id="' + d.id + '"><i class="bi bi-pencil me-1"></i>Edit</button>' +
      '<button class="btn btn-ew-outline" data-act="toggle" data-id="' + d.id + '">' + (d.active ? 'Deactivate' : 'Activate') + '</button>' +
      (changes ? '<button class="btn btn-ew-outline" data-act="discard" data-id="' + d.id + '">Discard edits</button>' : '') +
      '<button class="btn btn-ew-danger" data-act="delete" data-id="' + d.id + '" aria-label="Remove ' + esc(info.name || d.name) + '"><i class="bi bi-trash"></i></button></div></div>';
  }

  function groupCard(s) {
    const doctors = s.doctors || [];
    return '<article class="v-svc v-group"><div class="v-svc__top"><strong>' + esc(s.name) + '</strong>' +
      V.badge(!s.active ? 'Inactive' : s.status_label, !s.active ? 'rejected' : s.status) + '</div>' +
      '<div class="v-svc__meta"><span>Consultation with doctors</span><span>' + esc(s.service_category.name) + '</span>' +
      '<span>' + doctors.length + (doctors.length === 1 ? ' doctor' : ' doctors') + '</span></div>' +
      (s.description ? '<p class="v-group__about">' + esc(s.description) + '</p>' : '') + statusNote(s) +
      '<div class="v-group__doctors">' + (doctors.length ? doctors.map(doctorRow).join('') :
        '<div class="v-group__empty"><i class="bi bi-person-plus"></i>No doctors yet. Add the doctors who see patients for this consultation, each with their own rate.</div>') + '</div>' +
      '<div class="v-svc__actions"><button class="btn btn-ew" data-act="add-doctor" data-id="' + s.id + '"><i class="bi bi-person-plus me-1"></i>Add doctor</button>' +
      '<button class="btn btn-ew-outline" data-act="edit" data-id="' + s.id + '"><i class="bi bi-pencil me-1"></i>Edit</button>' +
      '<button class="btn btn-ew-outline" data-act="toggle" data-id="' + s.id + '">' + (s.active ? 'Deactivate' : 'Activate') + '</button>' +
      '<button class="btn btn-ew-danger" data-act="delete" data-id="' + s.id + '" aria-label="Delete ' + esc(s.name) + '"><i class="bi bi-trash"></i></button></div></article>';
  }

  function card(s) {
    if (s.is_group) { rowsById[s.id] = s; return groupCard(s); }
    rowsById[s.id] = s;
    const changes = Object.keys(s.pending_changes).length;
    const note = s.status === 'rejected'
      ? '<div class="v-svc__note is-bad">Rejected' + (s.rejection_reason ? ': ' + esc(s.rejection_reason) : '') + '. Edit and resubmit.</div>'
      : changes ? '<div class="v-svc__note">Your edits are waiting for approval. The current rates stay live until then.</div>'
      : s.status === 'pending' ? '<div class="v-svc__note">Waiting for approval before customers can book this.</div>' : '';
    return '<article class="v-svc"><div class="v-svc__top"><strong>' + esc(s.name) + '</strong>' +
      V.badge(!s.active ? 'Inactive' : s.status_label, !s.active ? 'rejected' : s.status) + '</div>' +
      '<div class="v-svc__meta"><span>' + esc(s.service_type_label) + '</span><span>' + esc(s.service_category.name) + '</span>' +
      (s.code ? '<span>Code ' + esc(s.code) + '</span>' : '') + (s.fasting_required ? '<span>Fasting</span>' : '') +
      (s.home_collection_available ? '<span>Home collection</span>' : '') + (s.report_tat_hours ? '<span>Report in ' + s.report_tat_hours + 'h</span>' : '') + '</div>' +
      '<div class="v-svc__prices"><div><small>MRP (customer pays)</small><b>' + EW.rupee(s.mrp) + '</b></div><div><small>Your rate (excl. GST)</small><b>' + EW.rupee(s.vendor_price) + '</b></div>' +
      '<div><small>GST ' + (s.gst_percent > 0 ? s.gst_percent + '%' : '') + '</small><b>' + (s.gst_amount > 0 ? EW.rupee(s.gst_amount) : 'None') + '</b></div>' +
      '<div><small>You receive</small><b>' + EW.rupee(s.payable) + '</b></div></div>' + note +
      '<div class="v-svc__actions"><button class="btn btn-ew-outline" data-act="edit" data-id="' + s.id + '"><i class="bi bi-pencil me-1"></i>Edit</button>' +
      '<button class="btn btn-ew-outline" data-act="toggle" data-id="' + s.id + '">' + (s.active ? 'Deactivate' : 'Activate') + '</button>' +
      (changes ? '<button class="btn btn-ew-outline" data-act="discard" data-id="' + s.id + '">Discard edits</button>' : '') +
      '<button class="btn btn-ew-danger" data-act="delete" data-id="' + s.id + '"><i class="bi bi-trash"></i></button></div></article>';
  }

  async function load() {
    const mine = ++seq;
    els.list.innerHTML = V.skeleton(4);
    const res = await EW.api(root.dataset.list + '?' + V.qs({
      status: state.status, page: state.page, q: els.q.value.trim(), category: els.category.value, type: els.type.value, sort: els.sort.value,
    }));
    if (mine !== seq) return;
    if (!res.success) { els.list.innerHTML = V.error(res.error); els.pager.innerHTML = ''; return; }
    drawTabs(res.data.counts);
    rowsById = {};
    els.list.innerHTML = res.data.services.length ? res.data.services.map(card).join('') : V.empty('bi-clipboard2-x', 'No tests found. Add your first test with the button above.');
    V.pager(els.pager, res.data, function (p) { state.page = p; load(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  }

  function formModal(s) {
    const editing = !!s;
    const v = s || { service_type: 'test', gst_percent: options.default_gst, duration_minutes: 30, includes: [] };
    const m = V.modal(editing ? 'Edit test' : 'Add a test',
      '<form id="svc-form" novalidate>' +
      V.field('Name', '<input name="name" class="v-input" maxlength="250" required value="' + esc(v.name || '') + '">') +
      '<div class="v-grid-2">' +
      V.field('Service type', '<select name="service_category_id" class="v-input">' + V.options(options.service_categories, s && s.service_category.id, 'id', 'name') + '</select>') +
      V.field('Kind', '<select name="service_type" class="v-input">' + V.options(options.types, v.service_type) + '</select>') +
      V.field('Test group', '<select name="category_id" class="v-input"><option value="">None</option>' + V.options(options.test_categories, s && s.category && s.category.id, 'id', 'name') + '</select>') +
      V.field('Code', '<input name="code" class="v-input" maxlength="60" value="' + esc(v.code || '') + '">') +
      V.field('MRP (Rs)', '<input name="mrp" type="number" min="0.01" step="0.01" class="v-input" required value="' + esc(v.mrp || '') + '">', 'The price the customer pays, before GST. GST is added on top at checkout.') +
      V.field('Your rate before GST (Rs)', '<input name="vendor_price" type="number" min="0" step="0.01" class="v-input" required value="' + esc(v.vendor_price || '') + '">', 'What you receive from E-Wellness, before GST. GST is added on top if your centre is GST registered. Cannot exceed MRP.') +
      V.field('GST %', '<input name="gst_percent" type="number" min="0" max="100" step="0.01" class="v-input" value="' + esc(v.gst_percent) + '">') +
      V.field('Duration (minutes)', '<input name="duration_minutes" type="number" min="5" max="480" class="v-input" value="' + esc(v.duration_minutes) + '">') +
      V.field('Report time (hours)', '<input name="report_tat_hours" type="number" min="0" class="v-input" value="' + esc(v.report_tat_hours == null ? '' : v.report_tat_hours) + '">') +
      V.field('Sample type', '<input name="sample_type" class="v-input" maxlength="80" value="' + esc(v.sample_type || '') + '" placeholder="e.g. Blood">') + '</div>' +
      V.field('What is included (one per line)', '<textarea name="includes" class="v-input" rows="3">' + esc((v.includes || []).join('\n')) + '</textarea>') +
      V.field('Description', '<textarea name="description" class="v-input" rows="3" maxlength="3000">' + esc(v.description || '') + '</textarea>') +
      V.field('Preparation instructions', '<textarea name="preparation_instructions" class="v-input" rows="2" maxlength="1000">' + esc(v.preparation_instructions || '') + '</textarea>') +
      '<div class="v-field v-field--check"><input type="checkbox" name="fasting_required" id="c1"' + (v.fasting_required ? ' checked' : '') + '><label for="c1" class="form-label m-0">Fasting required</label></div>' +
      '<div class="v-field v-field--check"><input type="checkbox" name="home_collection_available" id="c2"' + (v.home_collection_available ? ' checked' : '') + '><label for="c2" class="form-label m-0">Home collection available</label></div>' +
      '<p class="v-help">' + (options.auto_approve ? 'Changes go live straight away.' : 'New tests and rate changes are reviewed before customers see them.') + '</p></form>',
      '<button class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button><button class="btn btn-ew" id="svc-save">' + (editing ? 'Save changes' : 'Add test') + '</button>');

    m.el.querySelector('#svc-save').addEventListener('click', async function (e) {
      const f = m.el.querySelector('#svc-form');
      const val = function (n) { return f.elements[n].value.trim(); };
      const num = function (n) { return val(n) === '' ? null : Number(val(n)); };
      if (!val('name') || val('mrp') === '' || val('vendor_price') === '') { EW.toast('Name, MRP and your rate are required.'); return; }
      const payload = {
        name: val('name'), service_category_id: Number(val('service_category_id')), category_id: num('category_id'),
        service_type: val('service_type'), code: val('code'), description: val('description'),
        includes: val('includes').split('\n').map(function (l) { return l.trim(); }).filter(Boolean),
        preparation_instructions: val('preparation_instructions'), sample_type: val('sample_type'),
        fasting_required: f.elements.fasting_required.checked, home_collection_available: f.elements.home_collection_available.checked,
        report_tat_hours: num('report_tat_hours'), duration_minutes: num('duration_minutes') || 30,
        mrp: val('mrp'), vendor_price: val('vendor_price'), gst_percent: val('gst_percent') || '0',
      };
      if (editing) payload.service_id = s.id;
      EW.setBusy(e.currentTarget, true, 'Saving');
      const res = await EW.api(editing ? root.dataset.update : root.dataset.create, { method: 'POST', data: payload });
      EW.setBusy(e.currentTarget, false);
      if (!res.success) { EW.toast(res.error || 'Could not save this test.'); return; }
      m.close();
      EW.toast(editing ? 'Test updated.' : 'Test added.');
      load();
    });
  }

  function groupModal(s) {
    const editing = !!s;
    const opd = options.service_categories.find(function (c) { return c.code === 'opd'; });
    const selected = s ? s.service_category.id : (opd || options.service_categories[0] || {}).id;
    const m = V.modal(editing ? 'Edit consultation' : 'Add a consultation',
      '<form id="grp-form" novalidate>' +
      V.field('Consultation name', '<input name="name" class="v-input" maxlength="250" required placeholder="e.g. Cardiologist Consultation" value="' + esc(s ? s.name : '') + '">') +
      V.field('Service type', '<select name="service_category_id" class="v-input">' + V.options(options.service_categories, selected, 'id', 'name') + '</select>') +
      V.field('Description', '<textarea name="description" class="v-input" rows="3" maxlength="3000" placeholder="What this specialist sees patients for">' + esc(s ? s.description : '') + '</textarea>', 'Shown to customers above the list of doctors.') +
      '<p class="v-help">After saving, add the doctors for this consultation. Each doctor has their own MRP, rate and GST, and this consultation itself has no price.' +
      (options.auto_approve ? '' : ' It is reviewed before customers see it.') + '</p></form>',
      '<button class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button><button class="btn btn-ew" id="grp-save">' + (editing ? 'Save changes' : 'Add consultation') + '</button>');

    m.el.querySelector('#grp-save').addEventListener('click', async function (e) {
      const f = m.el.querySelector('#grp-form');
      const name = f.elements.name.value.trim();
      if (!name) { EW.toast('Enter a name for this consultation.'); return; }
      const payload = {
        is_group: true, name: name, service_type: 'consultation', service_category_id: Number(f.elements.service_category_id.value),
        description: f.elements.description.value.trim(),
      };
      if (editing) payload.service_id = s.id;
      EW.setBusy(e.currentTarget, true, 'Saving');
      const res = await EW.api(editing ? root.dataset.update : root.dataset.create, { method: 'POST', data: payload });
      EW.setBusy(e.currentTarget, false);
      if (!res.success) { EW.toast(res.error || 'Could not save this consultation.'); return; }
      m.close();
      EW.toast(editing ? 'Consultation updated.' : 'Consultation added. Now add its doctors.');
      load();
    });
  }

  function doctorModal(group, s) {
    const editing = !!s;
    const v = s || { gst_percent: options.default_gst, duration_minutes: 15 };
    const d = (s && s.doctor) || {};
    const m = V.modal((editing ? 'Edit doctor' : 'Add a doctor') + ' \u00b7 ' + group.name,
      '<form id="doc-form" novalidate>' +
      V.field('Doctor name', '<input name="doctor_name" class="v-input" maxlength="150" required placeholder="e.g. Dr. Meera Shah" value="' + esc(d.name || '') + '">') +
      '<div class="v-grid-2">' +
      V.field('Qualification', '<input name="doctor_qualification" class="v-input" maxlength="200" placeholder="e.g. MD, DM Cardiology" value="' + esc(d.qualification || '') + '">') +
      V.field('Experience (years)', '<input name="doctor_experience_years" type="number" min="0" max="80" class="v-input" value="' + esc(d.experience_years == null ? '' : d.experience_years) + '">') +
      V.field('Registration number', '<input name="doctor_registration_no" class="v-input" maxlength="60" value="' + esc(d.registration_no || '') + '">') +
      V.field('Languages', '<input name="doctor_languages" class="v-input" maxlength="200" placeholder="e.g. English, Hindi, Gujarati" value="' + esc(d.languages || '') + '">') +
      V.field('MRP (Rs)', '<input name="mrp" type="number" min="0.01" step="0.01" class="v-input" required value="' + esc(v.mrp || '') + '">', 'The consultation fee the customer pays, before GST. GST is added on top at checkout.') +
      V.field('Your rate before GST (Rs)', '<input name="vendor_price" type="number" min="0" step="0.01" class="v-input" required value="' + esc(v.vendor_price || '') + '">', 'What you receive from E-Wellness, before GST. GST is added on top if your centre is GST registered. Cannot exceed MRP.') +
      V.field('GST %', '<input name="gst_percent" type="number" min="0" max="100" step="0.01" class="v-input" value="' + esc(v.gst_percent) + '">') +
      V.field('Appointment length (minutes)', '<input name="duration_minutes" type="number" min="5" max="480" class="v-input" value="' + esc(v.duration_minutes) + '">') + '</div>' +
      V.field('About the doctor', '<textarea name="description" class="v-input" rows="3" maxlength="3000" placeholder="Areas of focus, achievements">' + esc(v.description || '') + '</textarea>') +
      '<p class="v-help">' + (options.auto_approve ? 'Changes go live straight away.' : 'New doctors and rate changes are reviewed before customers see them.') + '</p></form>',
      '<button class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button><button class="btn btn-ew" id="doc-save">' + (editing ? 'Save changes' : 'Add doctor') + '</button>');

    m.el.querySelector('#doc-save').addEventListener('click', async function (e) {
      const f = m.el.querySelector('#doc-form');
      const val = function (n) { return f.elements[n].value.trim(); };
      if (!val('doctor_name') || val('mrp') === '' || val('vendor_price') === '') { EW.toast('Doctor name, MRP and your rate are required.'); return; }
      const years = val('doctor_experience_years');
      const payload = {
        parent_id: group.id, is_group: false, name: val('doctor_name'), doctor_name: val('doctor_name'), service_type: 'consultation',
        service_category_id: group.service_category.id, doctor_qualification: val('doctor_qualification'),
        doctor_experience_years: years === '' ? null : Number(years), doctor_registration_no: val('doctor_registration_no'),
        doctor_languages: val('doctor_languages'), description: val('description'),
        mrp: val('mrp'), vendor_price: val('vendor_price'), gst_percent: val('gst_percent') || '0',
        duration_minutes: Number(val('duration_minutes')) || 15,
      };
      if (editing) payload.service_id = s.id;
      EW.setBusy(e.currentTarget, true, 'Saving');
      const res = await EW.api(editing ? root.dataset.update : root.dataset.create, { method: 'POST', data: payload });
      EW.setBusy(e.currentTarget, false);
      if (!res.success) { EW.toast(res.error || 'Could not save this doctor.'); return; }
      m.close();
      EW.toast(editing ? 'Doctor updated.' : 'Doctor added.');
      load();
    });
  }

  function openEditor(s) {
    if (s.is_group) groupModal(s);
    else if (s.parent_id) doctorModal(rowsById[s.parent_id], s);
    else formModal(s);
  }

  async function act(url, payload, message) {
    const res = await EW.api(url, { method: 'POST', data: payload });
    EW.toast(res.success ? message : (res.error || 'Something went wrong.'));
    if (res.success) load();
  }

  els.list.addEventListener('click', async function (e) {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const s = rowsById[b.dataset.id];
    if (!s) return;
    if (b.dataset.act === 'edit') openEditor(s);
    else if (b.dataset.act === 'add-doctor') doctorModal(s, null);
    else if (b.dataset.act === 'toggle') act(root.dataset.active, { service_id: s.id, active: !s.active }, s.active ? 'Test deactivated.' : 'Test activated.');
    else if (b.dataset.act === 'discard') {
      if (await V.confirm('Discard edits', 'Your pending changes will be removed. The live rates stay as they are.', 'Discard')) act(root.dataset.discard, { service_id: s.id }, 'Edits discarded.');
    } else if (b.dataset.act === 'delete') {
      const what = s.is_group ? 'consultation' : s.parent_id ? 'doctor' : 'test';
      const warning = s.is_group ? 'This also removes its doctors. A consultation with bookings is deactivated instead of deleted.'
        : 'Anything with bookings is deactivated instead of deleted.';
      if (await V.confirm('Delete ' + what, warning, 'Delete')) act(root.dataset.delete, { service_id: s.id }, what.charAt(0).toUpperCase() + what.slice(1) + ' removed.');
    }
  });

  els.tabs.addEventListener('click', function (e) {
    const b = e.target.closest('[data-tab]');
    if (!b) return;
    state.status = b.dataset.tab; state.page = 1; drawTabs(); load();
  });
  const reset = function () { state.page = 1; load(); };
  els.q.addEventListener('input', V.debounce(reset, 350));
  [els.category, els.type, els.sort].forEach(function (el) { el.addEventListener('change', reset); });

  document.getElementById('t-new').addEventListener('click', function () { if (options) formModal(null); });
  document.getElementById('t-new-group').addEventListener('click', function () { if (options) groupModal(null); });

  drawTabs();
  EW.api(root.dataset.options).then(function (res) {
    if (!res.success) { els.list.innerHTML = V.error(res.error); return; }
    options = res.data;
    els.category.insertAdjacentHTML('beforeend', V.options(options.service_categories, '', 'code', 'name'));
    els.type.insertAdjacentHTML('beforeend', V.options(options.types, ''));
    load();
  });
})();
