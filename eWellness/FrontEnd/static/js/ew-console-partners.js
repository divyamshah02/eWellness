(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const vapi = root.dataset.vendorApi;
  const form = document.getElementById('filters');
  const listEl = document.getElementById('list');
  const esc = EW.esc;
  let vo = { categories: [], service_categories: [], scopes: [] };

  async function load() {
    listEl.innerHTML = C.skeleton(200);
    const res = await C.get(api, 'list', C.readFilters(form));
    if (!res.success) { listEl.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const rows = res.data.rows;
    const sum = function (k) { return rows.reduce(function (s, r) { return s + r[k]; }, 0); };
    document.getElementById('counts').innerHTML = C.kpis([
      { label: 'Third parties', value: rows.length }, { label: 'Active API keys', value: sum('active_keys') },
      { label: 'Vendors brought', value: sum('vendors') }, { label: 'Vendors waiting', value: sum('vendors_pending'), alert: sum('vendors_pending') > 0 },
      { label: 'Upload batches waiting', value: sum('pending_batches'), alert: sum('pending_batches') > 0 },
    ]);
    document.getElementById('list-title').textContent = rows.length + ' third parties';
    listEl.innerHTML = C.table([
      { label: 'Third party', render: function (r) { return '<b>' + esc(r.name) + '</b>'; } },
      { label: 'API keys', render: function (r) { return r.active_keys + ' active<span class="sub">' + r.keys + ' issued</span>'; } },
      { label: 'Vendors', render: function (r) { return r.vendors + '<span class="sub">' + r.vendors_approved + ' approved</span>'; } },
      { label: 'Waiting', render: function (r) { return (r.vendors_pending || r.pending_batches) ? '<b class="text-warning">' + r.vendors_pending + ' vendors, ' + r.pending_batches + ' batches</b>' : 'Nothing'; } },
      { label: 'API calls', num: true, key: 'requests' },
      { label: 'Last used', render: function (r) { return r.last_used_at ? C.dateTime(r.last_used_at) : 'Never'; } },
    ], rows, { rowKey: 'name', empty: 'No third parties yet. Add one to issue its first API key.' });
  }

  function vendorSpecs() {
    return [
      { name: 'name', label: 'Vendor name', required: true }, { name: 'category', label: 'Type', type: 'select', options: vo.categories },
      { name: 'login_mobile', label: 'Login mobile number', max: 10, help: 'Optional. Creates the vendor login.' },
      { name: 'external_id', label: 'Third party reference id' },
      { name: 'contact_number', label: 'Phone' }, { name: 'email', label: 'Email', type: 'email' },
      { name: 'address_line1', label: 'Address', full: true },
      { name: 'city', label: 'City' }, { name: 'state', label: 'State' }, { name: 'pincode', label: 'Pincode' },
      { name: 'gst_registered', label: 'GST registered', type: 'checkbox' }, { name: 'gst_number', label: 'GST number' }, { name: 'pan_number', label: 'PAN' },
      { name: 'tds_percent', label: 'TDS %', type: 'number', step: '0.01', value: 0 },
      { name: 'bank_account_name', label: 'Account holder' }, { name: 'bank_name', label: 'Bank' },
      { name: 'bank_account_number', label: 'Account number' }, { name: 'bank_ifsc', label: 'IFSC' }, { name: 'upi_id', label: 'UPI id' },
    ];
  }

  function addVendor(name) {
    const m = C.formModal('Add vendor under ' + name, vendorSpecs(), function (v) {
      v.partner_name = name;
      v.service_category_ids = C.$$('.svc-cat:checked', m.el).map(function (c) { return Number(c.value); });
      return C.post(api, 'add-vendor', v);
    }, {
      size: 'modal-xl', cta: 'Add vendor',
      onOpen: function (f) {
        f.insertAdjacentHTML('beforeend', '<div class="c-full"><label>Services this vendor offers</label><div class="c-perms">' + vo.service_categories.map(function (c) {
          return '<label><input type="checkbox" class="form-check-input svc-cat" value="' + c.id + '"> ' + esc(c.name) + '</label>';
        }).join('') + '</div></div>');
      },
      onDone: function () { EW.toast('Vendor added'); openPartner(name); load(); },
    });
  }

  async function openPartner(name) {
    const m = C.modal(name, C.skeleton(260), { size: 'modal-xl' });
    const res = await C.get(api, 'detail', { name: name });
    if (!res.success) { m.setBody(C.empty(res.error)); return; }
    const p = res.data;
    let h = C.kpis([
      { label: 'Active keys', value: p.active_keys }, { label: 'Vendors', value: p.vendors }, { label: 'Approved', value: p.vendors_approved },
      { label: 'Waiting', value: p.vendors_pending, alert: p.vendors_pending > 0 }, { label: 'API calls', value: p.requests },
    ]);
    h += '<div class="d-flex gap-2 flex-wrap my-3"><button type="button" class="c-btn" id="p-vendor"><i class="bi bi-plus-lg"></i> Add vendor</button>' +
      '<button type="button" class="c-btn c-btn--ghost" id="p-key"><i class="bi bi-key"></i> Issue another API key</button>' +
      '<a class="c-btn c-btn--ghost" href="' + root.dataset.approvalsUrl + '">Approval queue</a></div>';
    h += '<h3 class="c-section">API keys</h3>' + C.tokenTable(p.tokens);
    h += '<h3 class="c-section">Vendors brought by ' + esc(name) + '</h3>' + C.table([
      { label: 'Vendor', render: function (r) { return '<b>' + esc(r.name) + '</b><span class="sub">' + esc(r.code) + '</span>'; } },
      { label: 'Type', key: 'category_label' }, { label: 'City', key: 'city' },
      { label: 'Approval', render: function (r) { return C.badge(r.approval, r.approval_label); } },
      { label: 'Live tests', num: true, key: 'tests_live' }, { label: 'Tests waiting', num: true, key: 'tests_pending' }, { label: 'Bookings', num: true, key: 'bookings' },
      { label: '', render: function (r) { return '<a class="c-btn c-btn--ghost c-btn--sm" href="' + root.dataset.vendorsUrl + '?vendor=' + r.id + '">Open</a>'; } },
    ], p.vendor_rows, { empty: 'No vendors yet.' });
    m.setBody(h);
    C.bindRevoke(m.body, function () { m.hide(); load(); });
    m.el.querySelector('#p-vendor').addEventListener('click', function () { m.hide(); addVendor(name); });
    m.el.querySelector('#p-key').addEventListener('click', function () {
      m.hide(); C.issueKey({ kind: 'partner', partner_name: name, scopes: vo.scopes, name: name + ' key', onDone: function () { load(); } });
    });
  }

  function addPartner() {
    const m = C.formModal('Add third party', [
      { name: 'name', label: 'Company name', required: true, full: true },
      { name: 'key_name', label: 'First API key name', placeholder: 'Production' },
      { name: 'rate_limit', label: 'Requests per minute', type: 'number', value: 60 },
      { name: 'auto_approve_override', label: 'Auto approval', type: 'select', options: [{ value: 'default', label: 'Follow platform setting' }, { value: '1', label: 'Go live without approval' }, { value: '0', label: 'Always wait for approval' }] },
      { name: 'expires_on', label: 'Key expires on (optional)', type: 'date' },
      { name: 'allowed_ips', label: 'Allowed IP addresses (comma separated)', full: true },
    ], function (v) {
      v.scopes = C.$$('.scope:checked', m.el).map(function (c) { return c.value; });
      if (v.auto_approve_override !== 'default') v.auto_approve_override = v.auto_approve_override === '1';
      return C.post(api, 'create', v);
    }, {
      cta: 'Create and issue key',
      onOpen: function (f) {
        f.insertAdjacentHTML('beforeend', '<div class="c-full"><label>What the key may do</label><div class="c-perms">' + vo.scopes.map(function (s) {
          return '<label><input type="checkbox" class="form-check-input scope" value="' + s.value + '"' + (s.value === 'read_appointments' ? '' : ' checked') + '> ' + esc(s.label) + '</label>';
        }).join('') + '</div></div>');
      },
      onDone: function (d) { C.showToken(d.key); load(); },
    });
  }

  listEl.addEventListener('click', function (e) { const tr = e.target.closest('tr[data-row]'); if (tr) openPartner(tr.dataset.row); });

  async function init() {
    const r = await C.get(vapi, 'options');
    if (r.success) vo = r.data;
    document.getElementById('actions').innerHTML = '<button type="button" class="c-btn" id="add-partner"><i class="bi bi-plus-lg"></i> Add third party</button>';
    document.getElementById('add-partner').addEventListener('click', addPartner);
    form.innerHTML = C.search('Third party name') + C.sel('has_pending', 'Waiting for approval', '<option value="">All</option><option value="1">Has items waiting</option>') + C.resetBtn();
    C.bindFilters(form, load);
    load();
  }
  init();
})();
