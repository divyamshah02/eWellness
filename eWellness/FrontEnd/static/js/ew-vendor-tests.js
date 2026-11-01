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

  function card(s) {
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
      '<div class="v-svc__prices"><div><small>MRP</small><b>' + EW.rupee(s.mrp) + '</b></div><div><small>Your rate</small><b>' + EW.rupee(s.vendor_price) + '</b></div>' +
      '<div><small>GST</small><b>' + (s.gst_percent > 0 ? s.gst_percent + '%' + (s.price_includes_gst ? ' incl.' : ' extra') : 'None') + '</b></div></div>' + note +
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
    const v = s || { service_type: 'test', gst_percent: options.default_gst, price_includes_gst: false, duration_minutes: 30, includes: [] };
    const m = V.modal(editing ? 'Edit test' : 'Add a test',
      '<form id="svc-form" novalidate>' +
      V.field('Name', '<input name="name" class="v-input" maxlength="250" required value="' + esc(v.name || '') + '">') +
      '<div class="v-grid-2">' +
      V.field('Service type', '<select name="service_category_id" class="v-input">' + V.options(options.service_categories, s && s.service_category.id, 'id', 'name') + '</select>') +
      V.field('Kind', '<select name="service_type" class="v-input">' + V.options(options.types, v.service_type) + '</select>') +
      V.field('Test group', '<select name="category_id" class="v-input"><option value="">None</option>' + V.options(options.test_categories, s && s.category && s.category.id, 'id', 'name') + '</select>') +
      V.field('Code', '<input name="code" class="v-input" maxlength="60" value="' + esc(v.code || '') + '">') +
      V.field('MRP (Rs)', '<input name="mrp" type="number" min="0" step="0.01" class="v-input" required value="' + esc(v.mrp || '') + '">') +
      V.field('Your rate (Rs)', '<input name="vendor_price" type="number" min="0" step="0.01" class="v-input" required value="' + esc(v.vendor_price || '') + '">', 'The amount you receive. Cannot exceed MRP.') +
      V.field('GST %', '<input name="gst_percent" type="number" min="0" max="100" step="0.01" class="v-input" value="' + esc(v.gst_percent) + '">') +
      V.field('Duration (minutes)', '<input name="duration_minutes" type="number" min="5" max="480" class="v-input" value="' + esc(v.duration_minutes) + '">') +
      V.field('Report time (hours)', '<input name="report_tat_hours" type="number" min="0" class="v-input" value="' + esc(v.report_tat_hours == null ? '' : v.report_tat_hours) + '">') +
      V.field('Sample type', '<input name="sample_type" class="v-input" maxlength="80" value="' + esc(v.sample_type || '') + '" placeholder="e.g. Blood">') + '</div>' +
      V.field('What is included (one per line)', '<textarea name="includes" class="v-input" rows="3">' + esc((v.includes || []).join('\n')) + '</textarea>') +
      V.field('Description', '<textarea name="description" class="v-input" rows="3" maxlength="3000">' + esc(v.description || '') + '</textarea>') +
      V.field('Preparation instructions', '<textarea name="preparation_instructions" class="v-input" rows="2" maxlength="1000">' + esc(v.preparation_instructions || '') + '</textarea>') +
      '<div class="v-field v-field--check"><input type="checkbox" name="fasting_required" id="c1"' + (v.fasting_required ? ' checked' : '') + '><label for="c1" class="form-label m-0">Fasting required</label></div>' +
      '<div class="v-field v-field--check"><input type="checkbox" name="home_collection_available" id="c2"' + (v.home_collection_available ? ' checked' : '') + '><label for="c2" class="form-label m-0">Home collection available</label></div>' +
      '<div class="v-field v-field--check"><input type="checkbox" name="price_includes_gst" id="c3"' + (v.price_includes_gst ? ' checked' : '') + '><label for="c3" class="form-label m-0">My rate already includes GST</label></div>' +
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
        price_includes_gst: f.elements.price_includes_gst.checked,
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
    if (b.dataset.act === 'edit') formModal(s);
    else if (b.dataset.act === 'toggle') act(root.dataset.active, { service_id: s.id, active: !s.active }, s.active ? 'Test deactivated.' : 'Test activated.');
    else if (b.dataset.act === 'discard') {
      if (await V.confirm('Discard edits', 'Your pending changes will be removed. The live rates stay as they are.', 'Discard')) act(root.dataset.discard, { service_id: s.id }, 'Edits discarded.');
    } else if (b.dataset.act === 'delete') {
      if (await V.confirm('Delete test', 'Tests with bookings are deactivated instead of deleted.', 'Delete')) act(root.dataset.delete, { service_id: s.id }, 'Test removed.');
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

  drawTabs();
  EW.api(root.dataset.options).then(function (res) {
    if (!res.success) { els.list.innerHTML = V.error(res.error); return; }
    options = res.data;
    els.category.insertAdjacentHTML('beforeend', V.options(options.service_categories, '', 'code', 'name'));
    els.type.insertAdjacentHTML('beforeend', V.options(options.types, ''));
    load();
  });
})();
