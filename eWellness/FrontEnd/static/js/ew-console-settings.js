(function () {
  const api = document.getElementById('page').dataset.api;
  const view = document.getElementById('view');
  const form = document.getElementById('filters');
  const esc = EW.esc;
  let tab = 'platform', page = 1;

  // ---------- platform rules
  function field(it) {
    const id = 's-' + it.name;
    const help = it.help ? '<div class="form-text">' + esc(it.help) + '</div>' : '';
    if (it.kind === 'bool') {
      return '<div class="c-setting"><div class="form-check form-switch"><input class="form-check-input" type="checkbox" role="switch" id="' + id + '" data-s="' + it.name + '" data-kind="bool"' + (it.value ? ' checked' : '') + '><label class="form-check-label" for="' + id + '">' + esc(it.label) + '</label></div>' + help + '</div>';
    }
    const type = it.kind === 'text' ? 'text' : 'number';
    return '<div class="c-setting"><label for="' + id + '">' + esc(it.label) + '</label><input class="form-control" id="' + id + '" type="' + type + '"' + (it.kind === 'decimal' ? ' step="0.01"' : '') + ' data-s="' + it.name + '" data-kind="' + it.kind + '" value="' + esc(it.value == null ? '' : it.value) + '">' + help + '</div>';
  }

  async function renderPlatform() {
    const res = await C.get(api, 'get');
    if (!res.success) { view.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    view.innerHTML = '<form id="settings-form">' + d.groups.map(function (g) {
      return '<section class="c-card"><div class="c-card__head"><h2>' + esc(g.title) + '</h2></div><div class="c-settings">' + g.items.map(field).join('') + '</div></section>';
    }).join('') + '<div class="c-savebar"><span class="text-muted small">Last saved ' + (d.updated_at ? C.dateTime(d.updated_at) + ' by ' + esc(d.updated_by) : 'never') +
      '</span><button type="submit" class="c-btn">Save settings</button></div></form>';
    document.getElementById('settings-form').addEventListener('submit', async function (e) {
      e.preventDefault();
      const body = {};
      C.$$('[data-s]', e.target).forEach(function (i) { body[i.dataset.s] = i.dataset.kind === 'bool' ? i.checked : i.value; });
      const r = await C.post(api, 'update', body);
      EW.toast(r.success ? 'Settings saved' : r.error);
      if (r.success) renderPlatform();
    });
  }

  // ---------- branches
  function branchSpecs(b) {
    b = b || {};
    return [
      { name: 'name', label: 'Branch name', required: true, value: b.name }, { name: 'code', label: 'Code', value: b.code },
      { name: 'region', label: 'Region', value: b.region }, { name: 'contact_number', label: 'Phone', value: b.contact_number },
      { name: 'email', label: 'Email', type: 'email', value: b.email }, { name: 'address', label: 'Address', full: true, value: b.address },
      { name: 'city', label: 'City', value: b.city }, { name: 'state', label: 'State', value: b.state }, { name: 'pincode', label: 'Pincode', value: b.pincode },
      { name: 'is_head_office', label: 'Head office', type: 'checkbox', value: b.is_head_office },
      { name: 'active', label: 'Active', type: 'checkbox', value: b.id ? b.active : true },
    ];
  }
  async function renderBranches() {
    const res = await C.get(api, 'branches');
    if (!res.success) { view.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const rows = res.data.rows;
    view.innerHTML = '<section class="c-card"><div class="c-card__head"><h2>' + rows.length + ' branches</h2><button type="button" class="c-btn" id="add-branch"><i class="bi bi-plus-lg"></i> Add branch</button></div>' + C.table([
      { label: 'Branch', render: function (b) { return '<b>' + esc(b.name) + '</b><span class="sub">' + esc(b.code) + (b.is_head_office ? ' &middot; Head office' : '') + '</span>'; } },
      { label: 'Region', key: 'region' }, { label: 'City', render: function (b) { return esc(b.city) + (b.state ? ', ' + esc(b.state) : ''); } },
      { label: 'Contact', render: function (b) { return esc(b.contact_number) + '<span class="sub">' + esc(b.email) + '</span>'; } },
      { label: 'Status', render: function (b) { return C.badge(b.active ? 'active' : 'inactive', b.active ? 'Active' : 'Inactive'); } },
    ], rows, { rowKey: 'id', empty: 'No branches yet.' }) + '</section>';
    const open = function (b) {
      C.formModal(b ? 'Edit branch' : 'Add branch', branchSpecs(b), function (v) { if (b) v.id = b.id; return C.post(api, 'save-branch', v); },
        { onDone: function () { EW.toast('Saved'); renderBranches(); } });
    };
    document.getElementById('add-branch').addEventListener('click', function () { open(); });
    view.querySelector('tbody').addEventListener('click', function (e) {
      const tr = e.target.closest('tr[data-row]');
      if (tr) open(rows.filter(function (b) { return String(b.id) === tr.dataset.row; })[0]);
    });
  }

  // ---------- categories
  async function renderCategories() {
    const res = await C.get(api, 'categories');
    if (!res.success) { view.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const rows = res.data.rows;
    view.innerHTML = '<section class="c-card"><div class="c-card__head"><h2>Service categories</h2><span class="text-muted small">Switch off a category to hide it from customers. Names and order can be edited.</span></div>' + C.table([
      { label: 'Category', render: function (c) { return '<b>' + esc(c.name) + '</b><span class="sub">' + esc(c.code) + '</span>'; } },
      { label: 'Description', key: 'short_description' }, { label: 'Order', num: true, key: 'display_order' },
      { label: 'Bookable', render: function (c) { return C.yn(c.is_bookable); } },
      { label: 'Status', render: function (c) { return C.badge(c.active ? 'active' : 'inactive', c.active ? 'Active' : 'Hidden'); } },
    ], rows, { rowKey: 'id' }) + '</section>';
    view.querySelector('tbody').addEventListener('click', function (e) {
      const tr = e.target.closest('tr[data-row]');
      if (!tr) return;
      const c = rows.filter(function (x) { return String(x.id) === tr.dataset.row; })[0];
      C.formModal('Edit ' + c.name, [
        { name: 'name', label: 'Name', required: true, value: c.name }, { name: 'display_order', label: 'Display order', type: 'number', value: c.display_order },
        { name: 'short_description', label: 'Short description', type: 'textarea', full: true, value: c.short_description },
        { name: 'is_bookable', label: 'Customers can book this', type: 'checkbox', value: c.is_bookable }, { name: 'active', label: 'Active', type: 'checkbox', value: c.active },
      ], function (v) { v.id = c.id; return C.post(api, 'save-category', v); }, { onDone: function () { EW.toast('Saved'); renderCategories(); } });
    });
  }

  // ---------- activity
  async function renderActivity() {
    const params = C.readFilters(form); params.page = page;
    view.innerHTML = C.skeleton(260);
    const res = await C.get(api, 'activity', params);
    if (!res.success) { view.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    view.innerHTML = '<section class="c-card"><div class="c-card__head"><h2>' + d.total + ' recorded actions</h2></div>' + C.table([
      { label: 'When', render: function (r) { return C.dateTime(r.at); } },
      { label: 'Who', render: function (r) { return esc(r.who) + '<span class="sub">' + esc(r.role) + '</span>'; } },
      { label: 'Action', key: 'action' }, { label: 'Record', key: 'entity' }, { label: 'Details', key: 'description' }, { label: 'IP', key: 'ip' },
    ], d.rows, { empty: 'Nothing recorded for these filters.' }) + C.pager(d, 'actions') + '</section>';
  }

  const RENDER = { platform: renderPlatform, branches: renderBranches, categories: renderCategories, activity: renderActivity };

  document.getElementById('tabs').addEventListener('click', function (e) {
    const b = e.target.closest('[data-tab]');
    if (!b) return;
    tab = b.dataset.tab; page = 1;
    C.$$('[data-tab]', e.currentTarget).forEach(function (t) { t.classList.toggle('is-active', t === b); });
    form.hidden = tab !== 'activity';
    view.innerHTML = C.skeleton(260);
    RENDER[tab]();
  });
  view.addEventListener('click', function (e) { const b = e.target.closest('[data-page]'); if (b && !b.disabled) { page = Number(b.dataset.page); renderActivity(); } });

  form.innerHTML = C.search('Description or record id') + C.filterField('Action contains', '<input class="form-control" data-f="action" placeholder="e.g. payout">') +
    C.sel('role', 'Role', '<option value="">All</option><option value="staff">Staff</option><option value="vendor">Vendor</option><option value="customer">Customer</option>') +
    C.dateF('date_from', 'From') + C.dateF('date_to', 'To') + C.resetBtn();
  C.bindFilters(form, function () { page = 1; renderActivity(); });
  renderPlatform();
})();
