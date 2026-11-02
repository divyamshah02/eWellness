(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const form = document.getElementById('filters');
  const esc = EW.esc;
  const state = { tab: 'vendors', page: 1 };
  let o = { approvals: [], categories: [], sources: [], service_categories: [], test_categories: [], service_statuses: [], service_types: [], service_sources: [], markup_types: [], scopes: [], vendors: [], default_gst: 5 };
  const url = new URLSearchParams(location.search);

  const TABS = {
    vendors: { title: 'Vendors', path: 'list', filters: vendorFilters, table: vendorTable, label: 'vendors' },
    tests: { title: 'Tests and prices', path: 'services', filters: testFilters, table: testTable, label: 'tests' },
    keys: { title: 'API keys', path: 'tokens', filters: keyFilters, table: keyTable, label: 'keys' },
  };

  // ---------- filters
  function vendorFilters() {
    return C.search('Name, code, mobile, email, GST') +
      C.sel('approval', 'Approval', C.options(o.approvals)) + C.sel('category', 'Type', C.options(o.categories)) +
      C.sel('service_category', 'Service', C.options(o.service_categories, 'code', 'name')) +
      C.sel('source', 'Added via', C.options(o.sources)) +
      C.sel('active', 'Active', '<option value="">All</option><option value="1">Active</option><option value="0">Switched off</option>') +
      C.filterField('City', '<input class="form-control" data-f="city" placeholder="City">') + C.resetBtn();
  }
  function testFilters() {
    return C.search('Test, code, vendor') + C.sel('vendor', 'Vendor', C.options(o.vendors, 'id', 'name')) +
      C.sel('status', 'Approval', C.options(o.service_statuses)) + C.sel('type', 'Kind', C.options(o.service_types)) +
      C.sel('category', 'Service', C.options(o.service_categories, 'code', 'name')) + C.sel('source', 'Added via', C.options(o.service_sources)) +
      C.sel('has_pending', 'Vendor edits waiting', '<option value="">All</option><option value="1">Waiting</option><option value="0">None</option>') +
      C.sel('active', 'Listed', '<option value="">All</option><option value="1">Listed</option><option value="0">Hidden</option>') + C.resetBtn();
  }
  function keyFilters() {
    return C.sel('kind', 'Belongs to', '<option value="">All</option><option value="vendor">Vendor</option><option value="partner">Third party</option>') +
      C.sel('vendor', 'Vendor', C.options(o.vendors, 'id', 'name')) + C.resetBtn();
  }

  // ---------- tables
  function vendorTable(rows) {
    return C.table([
      { label: 'Vendor', render: function (r) { return '<b>' + esc(r.name) + '</b><span class="sub">' + esc(r.code) + '</span>'; } },
      { label: 'Type', render: function (r) { return esc(r.category_label) + '<span class="sub">' + esc(r.city) + '</span>'; } },
      { label: 'Contact', key: 'contact' },
      { label: 'Approval', render: function (r) { return C.badge(r.approval, r.approval_label) + (r.active ? '' : '<span class="sub">Switched off</span>'); } },
      { label: 'Added via', render: function (r) { return esc(r.source_label) + (r.partner_name ? '<span class="sub">' + esc(r.partner_name) + '</span>' : ''); } },
      { label: 'Live tests', num: true, key: 'tests_live' },
      { label: 'Tests waiting', num: true, render: function (r) { return r.tests_pending ? '<b class="text-warning">' + r.tests_pending + '</b>' : '0'; } },
      { label: 'Bookings', num: true, key: 'bookings' },
    ], rows, { rowKey: 'id' });
  }
  function testTable(rows) {
    return C.table([
      { label: 'Test', render: function (r) { return '<b>' + esc(r.name) + '</b><span class="sub">' + esc(r.code) + ' &middot; ' + esc(r.type_label) + '</span>'; } },
      { label: 'Vendor', key: 'vendor' }, { label: 'Service', key: 'category' },
      { label: 'MRP', num: true, render: function (r) { return C.money(r.mrp); } },
      { label: 'Vendor price', num: true, render: function (r) { return C.money(r.vendor_price); } },
      { label: 'Customer price', num: true, render: function (r) { return C.money(r.customer_price); } },
      { label: 'GST', num: true, render: function (r) { return r.gst_percent + '%'; } },
      { label: 'Approval', render: function (r) { return C.badge(r.status, r.status_label) + (r.has_pending ? '<span class="sub text-warning">Edit waiting</span>' : '') + (r.active ? '' : '<span class="sub">Hidden</span>'); } },
      { label: 'Added via', key: 'source_label' },
    ], rows, { rowKey: 'id' });
  }
  function keyTable(rows) { return C.tokenTable(rows); }

  // ---------- load
  async function load() {
    const t = TABS[state.tab];
    document.getElementById('list').innerHTML = C.skeleton(240);
    const params = C.readFilters(form);
    params.page = state.page;
    const res = await C.get(api, t.path, params);
    if (!res.success) { document.getElementById('list').innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    if (state.tab === 'vendors' && d.counts) {
      document.getElementById('counts').innerHTML = C.kpis(o.approvals.map(function (a) { return { label: a.label, value: d.counts[a.value] || 0, alert: a.value === 'pending' && (d.counts.pending || 0) > 0 }; }));
    }
    document.getElementById('list-title').textContent = d.total + ' ' + t.label;
    document.getElementById('list').innerHTML = t.table(d.rows);
    document.getElementById('pager').innerHTML = C.pager(d, t.label);
    if (state.tab === 'keys') C.bindRevokeOnce();
  }

  function setActions() {
    const a = document.getElementById('actions');
    a.innerHTML = state.tab === 'vendors' ? '<button type="button" class="c-btn" id="add-vendor"><i class="bi bi-plus-lg"></i> Add vendor</button>' :
      state.tab === 'tests' ? '<button type="button" class="c-btn" id="add-test"><i class="bi bi-plus-lg"></i> Add test</button><a class="c-btn c-btn--ghost" href="' + root.dataset.approvalsUrl + '">Approval queue</a>' :
        '<button type="button" class="c-btn" id="add-key"><i class="bi bi-key"></i> Issue vendor key</button>';
    const on = function (id, fn) { const el = document.getElementById(id); if (el) el.addEventListener('click', fn); };
    on('add-vendor', function () { vendorForm(); });
    on('add-test', function () { testForm(); });
    on('add-key', function () { C.issueKey({ kind: 'vendor', vendors: o.vendors, scopes: o.scopes, onDone: load }); });
  }

  let revokeBound = false;
  C.bindRevokeOnce = function () { if (!revokeBound) { C.bindRevoke(document.getElementById('list'), load); revokeBound = true; } };

  function switchTab(tab) {
    state.tab = tab; state.page = 1;
    C.$$('[data-tab]', document.getElementById('tabs')).forEach(function (t) { t.classList.toggle('is-active', t.dataset.tab === tab); });
    form.innerHTML = TABS[tab].filters();
    C.bindFilters(form, function () { state.page = 1; load(); });
    setActions();
    document.getElementById('counts').innerHTML = '';
    load();
  }

  // ---------- vendor form
  function yesNo(v) { return [{ value: '', label: 'No' }]; }
  function vendorSpecs(v, creating) {
    v = v || {};
    const s = [
      { heading: 'Business' },
      { name: 'name', label: 'Display name', required: true, value: v.name },
      { name: 'legal_name', label: 'Legal name', value: v.legal_name },
      { name: 'category', label: 'Type', type: 'select', value: v.category, options: o.categories },
      { name: 'partner_name', label: 'Third party (if brought by one)', value: v.partner_name },
      { name: 'description', label: 'About', type: 'textarea', full: true, value: v.description },
      { heading: 'Contact' },
    ];
    if (creating) s.push({ name: 'login_mobile', label: 'Login mobile number', max: 10, help: 'Creates the vendor login. Leave blank to add it later.' });
    s.push(
      { name: 'contact_number', label: 'Phone', value: v.contact_number }, { name: 'email', label: 'Email', type: 'email', value: v.email },
      { name: 'contact_person_name', label: 'Contact person', value: v.contact_person_name }, { name: 'contact_person_phone', label: 'Contact person phone', value: v.contact_person_phone },
      { name: 'address_line1', label: 'Address', full: true, value: v.address_line1 },
      { name: 'city', label: 'City', value: v.city }, { name: 'state', label: 'State', value: v.state }, { name: 'pincode', label: 'Pincode', value: v.pincode },
      { heading: 'Map location' },
      { name: 'latitude', label: 'Latitude', type: 'number', step: 'any', value: v.latitude, help: 'Customers only see vendors near their location, so every live vendor needs coordinates.' },
      { name: 'longitude', label: 'Longitude', type: 'number', step: 'any', value: v.longitude },
      { heading: 'Tax and payout' },
      { name: 'gst_registered', label: 'GST registered', type: 'checkbox', value: v.gst_registered },
      { name: 'gst_number', label: 'GST number', value: v.gst_number }, { name: 'pan_number', label: 'PAN', value: v.pan_number },
      { name: 'tds_percent', label: 'TDS %', type: 'number', step: '0.01', value: v.tds_percent || 0 },
      { name: 'bank_account_name', label: 'Account holder', value: v.bank_account_name }, { name: 'bank_name', label: 'Bank', value: v.bank_name },
      { name: 'bank_account_number', label: 'Account number', value: v.bank_account_number }, { name: 'bank_ifsc', label: 'IFSC', value: v.bank_ifsc },
      { name: 'upi_id', label: 'UPI id', value: v.upi_id },
      { name: 'internal_notes', label: 'Internal notes', type: 'textarea', full: true, value: v.internal_notes }
    );
    if (!creating) s.push({ name: 'active', label: 'Vendor is active (can take bookings)', type: 'checkbox', value: v.active, full: true });
    return s;
  }

  function serviceCategoryBlock(selected) {
    return '<div class="c-full"><label>Services this vendor offers</label><div class="c-perms">' + o.service_categories.map(function (c) {
      return '<label><input type="checkbox" class="form-check-input svc-cat" value="' + c.id + '"' + ((selected || []).indexOf(c.id) >= 0 ? ' checked' : '') + '> ' + esc(c.name) + '</label>';
    }).join('') + '</div></div>';
  }

  function addLocateButton(f) {
    const lng = f.querySelector('[name="longitude"]');
    if (!lng) return;
    const holder = document.createElement('div');
    holder.className = 'c-full';
    holder.innerHTML = '<button type="button" class="btn btn-sm btn-outline-secondary" id="locate-btn"><i class="bi bi-geo-alt"></i> Find coordinates from address</button> <span class="small text-muted" id="locate-note"></span>';
    (lng.closest('.c-field') || lng.parentElement).insertAdjacentElement('afterend', holder);
    holder.querySelector('#locate-btn').addEventListener('click', async function () {
      const val = function (n) { const el = f.querySelector('[name="' + n + '"]'); return el ? el.value.trim() : ''; };
      const address = [val('address_line1'), val('city'), val('state'), val('pincode')].filter(Boolean).join(', ');
      const note = holder.querySelector('#locate-note');
      note.textContent = 'Looking up...';
      const res = await C.post(api, 'geocode', { address: address });
      if (!res.success) { note.textContent = res.error; return; }
      f.querySelector('[name="latitude"]').value = res.data.latitude;
      lng.value = res.data.longitude;
      note.textContent = 'Found: ' + res.data.formatted_address;
    });
  }

  function vendorForm(v) {
    const creating = !v;
    const m = C.formModal(creating ? 'Add vendor' : 'Edit ' + v.name, vendorSpecs(v, creating), function (vals) {
      vals.service_category_ids = C.$$('.svc-cat:checked', m.el).map(function (c) { return Number(c.value); });
      return creating ? C.post(api, 'create', vals) : C.post(api, 'update', vals, { vendor_id: v.id });
    }, {
      size: 'modal-xl', cta: creating ? 'Create vendor' : 'Save changes',
      onOpen: function (f) {
        f.insertAdjacentHTML('beforeend', serviceCategoryBlock(v && v.service_category_ids));
        addLocateButton(f);
      },
      onDone: function (data) { EW.toast(creating ? 'Vendor created and approved' : 'Saved'); load(); if (creating) openVendor(data.id); },
    });
  }

  async function openVendor(id) {
    const m = C.modal('Vendor', C.skeleton(260), { size: 'modal-xl' });
    const res = await C.get(api, 'detail', { vendor_id: id });
    if (!res.success) { m.setBody(C.empty(res.error)); return; }
    const v = res.data;
    let h = C.dl([
      ['Vendor', v.name], ['Code', v.code], ['Type', v.category_label], ['Approval', C.badge(v.approval, v.approval_label), true],
      ['Added via', v.source_label + (v.partner_name ? ' (' + v.partner_name + ')' : '')], ['Active', C.yn(v.active)],
      ['Login mobile', v.login_mobile], ['Phone', v.contact_number], ['Email', v.email], ['Contact person', v.contact_person_name + ' ' + v.contact_person_phone],
      ['Address', [v.address_line1, v.city, v.state, v.pincode].filter(Boolean).join(', ')],
      ['GST', v.gst_registered ? v.gst_number || 'Registered, number missing' : 'Not registered'], ['PAN', v.pan_number], ['TDS', v.tds_percent + '%'],
      ['Bank', [v.bank_account_name, v.bank_name, v.bank_account_number, v.bank_ifsc].filter(Boolean).join(' / ')], ['UPI', v.upi_id],
      ['Live tests', v.tests_live], ['Tests waiting', v.tests_pending], ['Bookings', v.bookings],
    ]);
    if (v.rejection_reason) h += '<div class="c-note c-note--warn"><b>Rejected:</b> ' + esc(v.rejection_reason) + '</div>';
    if (v.internal_notes) h += '<div class="c-note"><b>Notes:</b> ' + esc(v.internal_notes) + '</div>';
    h += '<h3 class="c-section">API keys</h3><div id="vk">' + C.tokenTable(v.tokens) + '</div>';
    h += '<div class="d-flex gap-2 flex-wrap mt-3"><button type="button" class="c-btn" id="v-edit"><i class="bi bi-pencil"></i> Edit</button>' +
      '<button type="button" class="c-btn c-btn--ghost" id="v-key"><i class="bi bi-key"></i> Issue API key</button>' +
      '<button type="button" class="c-btn c-btn--ghost" id="v-test"><i class="bi bi-plus-lg"></i> Add a test</button>' +
      (v.approval !== 'approved' ? '<button type="button" class="c-btn c-btn--green" id="v-approve">Approve</button>' : '') +
      (v.approval !== 'rejected' ? '<button type="button" class="c-btn c-btn--red" id="v-reject">Reject</button>' : '') + '</div>';
    m.setBody(h);
    C.bindRevoke(m.body, function () { m.hide(); load(); });
    const on = function (i, fn) { const el = m.el.querySelector('#' + i); if (el) el.addEventListener('click', fn); };
    on('v-edit', function () { m.hide(); vendorForm(v); });
    on('v-key', function () { m.hide(); C.issueKey({ kind: 'vendor', vendors: o.vendors, scopes: o.scopes, vendor_id: v.id, onDone: load }); });
    on('v-test', function () { m.hide(); testForm(null, v.id); });
    on('v-approve', async function () { const r = await C.post(api, 'review', { approve: true }, { vendor_id: id }); EW.toast(r.success ? 'Vendor approved' : r.error); if (r.success) { m.hide(); load(); } });
    on('v-reject', function () {
      C.prompt('Reject ' + v.name, [{ name: 'reason', label: 'Reason (shown to the vendor)', type: 'textarea', required: true, full: true }], 'Reject vendor',
        function (x) { return C.post(api, 'review', { approve: false, reason: x.reason }, { vendor_id: id }); }, function () { m.hide(); load(); });
    });
  }

  // ---------- test form
  function testSpecs(s, vendorId) {
    s = s || {};
    const creating = !s.id;
    const sel = function (list, valueKey, labelKey, blank) { return [{ value: '', label: blank }].concat(list.map(function (x) { return { value: x[valueKey], label: x[labelKey] }; })); };
    const out = [];
    if (creating) out.push({ name: 'vendor_id', label: 'Vendor', type: 'select', required: true, value: vendorId || '', options: sel(o.vendors, 'id', 'name', 'Choose vendor'), full: true });
    out.push(
      { name: 'name', label: 'Test name', required: true, value: s.name }, { name: 'code', label: 'Code', value: s.code },
      { name: 'service_type', label: 'Kind', type: 'select', value: s.service_type, options: o.service_types },
      { name: 'service_category_id', label: 'Service', type: 'select', value: s.service_category_id || '', options: sel(o.service_categories, 'id', 'name', 'Vendor default') },
      { name: 'test_category_id', label: 'Test group', type: 'select', value: s.test_category_id || '', options: sel(o.test_categories, 'id', 'name', 'None') },
      { name: 'sample_type', label: 'Sample', value: s.sample_type }, { name: 'report_tat_hours', label: 'Report in (hours)', type: 'number', value: s.report_tat_hours },
      { name: 'duration_minutes', label: 'Visit length (minutes)', type: 'number', value: s.duration_minutes || 30 },
      { name: 'fasting_required', label: 'Fasting needed', type: 'checkbox', value: s.fasting_required }, { name: 'home_collection_available', label: 'Home collection', type: 'checkbox', value: s.home_collection_available },
      { heading: 'Pricing' },
      { name: 'mrp', label: 'MRP (customer pays, before GST)', type: 'number', step: '0.01', required: true, value: s.mrp, help: 'GST is added on top. Example: 500 becomes 590 with 18% GST.' },
      { name: 'vendor_price', label: 'Vendor rate (we pay, before GST)', type: 'number', step: '0.01', required: true, value: s.vendor_price, help: 'The vendor also charges GST on top if GST registered. Example: 350 becomes 413 with 18% GST.' },
      { name: 'gst_percent', label: 'GST %', type: 'number', step: '0.01', value: s.gst_percent === undefined ? o.default_gst : s.gst_percent },
      { name: 'description', label: 'Description', type: 'textarea', full: true, value: s.description },
      { name: 'preparation_instructions', label: 'Preparation', type: 'textarea', full: true, value: s.preparation_instructions },
      { name: 'is_featured', label: 'Feature on home', type: 'checkbox', value: s.is_featured }
    );
    if (!creating) out.push({ name: 'active', label: 'Listed for customers', type: 'checkbox', value: s.active }, { name: 'reason', label: 'Reason for price change', full: true });
    return out;
  }

  function testForm(s, vendorId) {
    const creating = !s;
    C.formModal(creating ? 'Add test' : 'Edit ' + s.name, testSpecs(s, vendorId), function (v) {
      ['report_tat_hours', 'service_category_id', 'test_category_id'].forEach(function (k) { if (v[k] === '') delete v[k]; });
      return creating ? C.post(api, 'service-create', v) : C.post(api, 'service-update', v, { service_id: s.id });
    }, { size: 'modal-xl', cta: creating ? 'Add test' : 'Save changes', onDone: function () { EW.toast(creating ? 'Test added and live' : 'Saved'); load(); } });
  }

  async function openTest(id) {
    const m = C.modal('Test', C.skeleton(260), { size: 'modal-xl' });
    const res = await C.get(api, 'service-detail', { service_id: id });
    if (!res.success) { m.setBody(C.empty(res.error)); return; }
    const s = res.data;
    let h = C.dl([
      ['Test', s.name], ['Code', s.code], ['Vendor', s.vendor], ['Kind', s.type_label], ['Service', s.category], ['Approval', C.badge(s.status, s.status_label), true],
      ['Listed', C.yn(s.active)], ['Added via', s.source_label], ['MRP (customer pays, before GST)', C.money2(s.mrp)], ['Vendor rate (we pay, before GST)', C.money2(s.vendor_price)],
      ['GST rate', s.gst_percent + '% on top of both prices'],
      ['Customer pays', C.money2(s.pricing.customer_total) + ' (' + C.money2(s.pricing.customer_base) + ' + ' + C.money2(s.pricing.customer_gst) + ' GST)'],
      ['Vendor payable', C.money2(s.pricing.vendor_payable) + (s.pricing.vendor_gst_registered ? ' (' + C.money2(s.pricing.vendor_rate) + ' + ' + C.money2(s.pricing.vendor_gst) + ' GST)' : ' (vendor not GST registered, no GST)')],
      ['Platform share', C.money2(s.pricing.platform_share)], ['Net GST', C.money2(s.pricing.net_gst)],
      ['Sample', s.sample_type], ['Report in', s.report_tat_hours ? s.report_tat_hours + ' hours' : '-'], ['Fasting', C.yn(s.fasting_required)], ['Home collection', C.yn(s.home_collection_available)],
    ]);
    if (s.description) h += '<p class="mt-3">' + esc(s.description) + '</p>';
    if (s.rejection_reason) h += '<div class="c-note c-note--warn"><b>Rejected:</b> ' + esc(s.rejection_reason) + '</div>';
    const pc = s.pending_changes || {};
    if (Object.keys(pc).length) {
      h += '<h3 class="c-section">Vendor edit waiting for approval</h3>' + C.table([
        { label: 'Field', render: function (r) { return esc(r[0].replace(/_/g, ' ')); } }, { label: 'Now', render: function (r) { return esc(s[r[0]] == null ? '-' : s[r[0]]); } }, { label: 'Requested', render: function (r) { return '<b>' + esc(r[1]) + '</b>'; } },
      ], Object.keys(pc).map(function (k) { return [k, pc[k]]; }));
    }
    if (s.history.length) {
      h += '<h3 class="c-section">Price history</h3>' + C.table([
        { label: 'When', render: function (r) { return C.dateTime(r.at); } }, { label: 'By', key: 'by' },
        { label: 'Vendor price', num: true, render: function (r) { return (r.old_vendor_price == null ? '' : C.money2(r.old_vendor_price) + ' to ') + C.money2(r.new_vendor_price); } },
        { label: 'Customer price', num: true, render: function (r) { return C.money2(r.new_customer_price); } }, { label: 'Reason', key: 'reason' },
      ], s.history);
    }
    const needs = s.status === 'pending' || Object.keys(pc).length;
    h += '<div class="d-flex gap-2 flex-wrap mt-3"><button type="button" class="c-btn" id="t-edit"><i class="bi bi-pencil"></i> Edit</button>' +
      (needs ? '<button type="button" class="c-btn c-btn--green" id="t-approve">Approve' + (Object.keys(pc).length ? ' the edit' : '') + '</button><button type="button" class="c-btn c-btn--red" id="t-reject">Reject</button>' : '') + '</div>';
    m.setBody(h);
    const on = function (i, fn) { const el = m.el.querySelector('#' + i); if (el) el.addEventListener('click', fn); };
    on('t-edit', function () { m.hide(); testForm(s); });
    on('t-approve', async function () { const r = await C.post(api, 'service-review', { approve: true }, { service_id: id }); EW.toast(r.success ? 'Approved' : r.error); if (r.success) { m.hide(); load(); } });
    on('t-reject', function () {
      C.prompt('Reject ' + s.name, [{ name: 'reason', label: 'Reason (shown to the vendor)', type: 'textarea', required: true, full: true }], 'Reject',
        function (x) { return C.post(api, 'service-review', { approve: false, reason: x.reason }, { service_id: id }); }, function () { m.hide(); load(); });
    });
  }

  // ---------- events
  document.getElementById('tabs').addEventListener('click', function (e) { const b = e.target.closest('[data-tab]'); if (b) switchTab(b.dataset.tab); });
  document.getElementById('list').addEventListener('click', function (e) {
    const tr = e.target.closest('tr[data-row]');
    if (!tr) return;
    if (state.tab === 'vendors') openVendor(tr.dataset.row); else if (state.tab === 'tests') openTest(tr.dataset.row);
  });
  document.getElementById('pager').addEventListener('click', function (e) { const b = e.target.closest('[data-page]'); if (b && !b.disabled) { state.page = Number(b.dataset.page); load(); } });

  async function init() {
    const res = await C.get(api, 'options');
    if (res.success) o = res.data;
    switchTab(url.get('tab') || 'vendors');
    if (url.get('new')) vendorForm();
    if (url.get('vendor')) openVendor(url.get('vendor'));
    if (url.get('test')) openTest(url.get('test'));
  }
  init();
})();
