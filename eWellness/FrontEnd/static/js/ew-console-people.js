(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const form = document.getElementById('filters');
  const esc = EW.esc;
  let page = 1;
  let opts = { roles: [], sources: [], staff_roles: [], permissions: [], role_defaults: {}, branches: [], can_create_staff: false };

  async function load() {
    document.getElementById('list').innerHTML = C.skeleton(240);
    const params = C.readFilters(form);
    params.page = page;
    const res = await C.get(api, 'list', params);
    if (!res.success) { document.getElementById('list').innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    const c = d.counts || {};
    document.getElementById('counts').innerHTML = C.kpis(opts.roles.map(function (r) { return { label: r.label + 's', value: c[r.value] || 0 }; }));
    document.getElementById('list-title').textContent = d.total + ' people';
    document.getElementById('list').innerHTML = C.table([
      { label: 'Name', render: function (r) { return '<b>' + esc(r.name) + '</b><span class="sub">' + esc(r.user_id) + '</span>'; } },
      { label: 'Role', render: function (r) { return esc(r.role_label) + (r.role === 'staff' || r.role === 'vendor' ? '<span class="sub">' + esc(r.extra) + '</span>' : ''); } },
      { label: 'Mobile', render: function (r) { return esc(r.mobile) + '<span class="sub">' + esc(r.email) + '</span>'; } },
      { label: 'City', key: 'city' },
      { label: 'Joined via', key: 'source' },
      { label: 'Bookings', render: function (r) { return r.role === 'customer' ? esc(r.extra) : '-'; } },
      { label: 'Joined', render: function (r) { return C.date(r.joined); } },
      { label: 'Last login', render: function (r) { return C.date(r.last_login); } },
      { label: 'Status', render: function (r) { return C.badge(r.active ? 'active' : 'inactive', r.active ? 'Active' : 'Inactive') + (r.role === 'customer' ? '<span class="sub">' + (r.verified_by_staff ? 'Verified' : 'Not verified') + '</span>' : ''); } },
    ], d.rows, { rowKey: 'id' });
    document.getElementById('pager').innerHTML = C.pager(d, 'people');
  }

  // ---------- forms
  function customerSpecs(p) {
    p = p || {};
    return [
      { name: 'first_name', label: 'First name', required: true, value: p.first_name },
      { name: 'last_name', label: 'Last name', value: p.last_name },
      { name: 'mobile', label: 'Mobile number', required: true, max: 10, value: p.mobile },
      { name: 'email', label: 'Email', type: 'email', value: p.email },
      { name: 'date_of_birth', label: 'Date of birth', type: 'date', value: p.date_of_birth },
      { name: 'gender', label: 'Gender', type: 'select', value: p.gender, options: [{ value: '', label: 'Not set' }, { value: 'male', label: 'Male' }, { value: 'female', label: 'Female' }, { value: 'other', label: 'Other' }] },
      { name: 'customer_id', label: 'Customer id', value: p.customer_id },
      { name: 'employee_id', label: 'Employee id', value: p.employee_id },
      { name: 'policy_number', label: 'Policy number', value: p.policy_number },
      { name: 'branch', label: 'Branch', type: 'select', value: p.branch || '', options: [{ value: '', label: 'None' }].concat(opts.branches.map(function (b) { return { value: b.id, label: b.name }; })) },
      { name: 'address_line', label: 'Address', full: true, value: p.address_line },
      { name: 'city', label: 'City', value: p.city }, { name: 'state', label: 'State', value: p.state }, { name: 'pincode', label: 'Pincode', value: p.pincode },
      { name: 'internal_notes', label: 'Internal notes', type: 'textarea', full: true, value: p.internal_notes },
    ];
  }

  function staffSpecs(p, u) {
    p = p || {}; u = u || {};
    return [
      { name: 'first_name', label: 'First name', required: true, value: u.first_name },
      { name: 'last_name', label: 'Last name', value: u.last_name },
      { name: 'mobile', label: 'Mobile number', required: true, max: 10, value: u.mobile },
      { name: 'email', label: 'Email', type: 'email', value: u.email },
      { name: 'staff_role', label: 'Role', type: 'select', value: p.staff_role, options: opts.staff_roles },
      { name: 'password', label: 'Admin login password', type: 'password', value: '',
        placeholder: p.has_password ? 'Leave empty to keep the current password' : 'Optional. Empty means OTP login only' },
      { name: 'employee_code', label: 'Employee code', value: p.employee_code },
      { name: 'designation', label: 'Designation', value: p.designation },
      { name: 'department', label: 'Department', value: p.department },
      { name: 'branch', label: 'Branch', type: 'select', value: p.branch || '', options: [{ value: '', label: 'None' }].concat(opts.branches.map(function (b) { return { value: b.id, label: b.name }; })) },
    ];
  }

  function permissionBlock(role, custom) {
    const base = opts.role_defaults[role] || [];
    return '<div class="c-full"><label>Extra access beyond the role default</label><div class="c-perms">' + opts.permissions.map(function (p) {
      const byRole = base.indexOf(p.value) >= 0;
      const on = custom && custom[p.value] !== undefined ? custom[p.value] : byRole;
      return '<label><input type="checkbox" class="form-check-input perm" value="' + p.value + '"' + (on ? ' checked' : '') + '> ' + esc(p.label) + (byRole ? ' <small class="text-muted">(role default)</small>' : '') + '</label>';
    }).join('') + '</div></div>';
  }

  function readPerms(formEl) {
    const out = {};
    C.$$('.perm', formEl).forEach(function (c) { out[c.value] = c.checked; });
    return out;
  }

  function addCustomer() {
    C.formModal('Add customer', customerSpecs(), function (v) { return C.post(api, 'create-customer', v); }, {
      cta: 'Create customer', onDone: function () { EW.toast('Customer created'); load(); },
    });
  }

  function addStaff() {
    const m = C.formModal('Add manager or executive', staffSpecs(), function (v) {
      v.custom_permissions = readPerms(m.el.querySelector('form'));
      return C.post(api, 'create-staff', v);
    }, { cta: 'Create staff member', onDone: function () { EW.toast('Staff member created'); load(); }, onOpen: function (f) {
      f.insertAdjacentHTML('beforeend', permissionBlock('manager'));
      f.querySelector('[name="staff_role"]').addEventListener('change', function (e) {
        f.querySelector('.c-perms').parentNode.outerHTML = permissionBlock(e.target.value);
      });
    } });
  }

  async function openUser(id) {
    const m = C.modal('Person', C.skeleton(220), { size: 'modal-lg' });
    const res = await C.get(api, 'detail', { user_id: id });
    if (!res.success) { m.setBody(C.empty(res.error)); return; }
    const u = res.data;
    const p = u.profile || {};
    let h = C.dl([
      ['Name', u.name], ['User id', u.user_id], ['Role', u.role_label], ['Mobile', u.mobile], ['Email', u.email],
      ['Status', C.badge(u.active ? 'active' : 'inactive', u.active ? 'Active' : 'Inactive'), true], ['Joined', C.dateTime(u.joined)], ['Last login', C.dateTime(u.last_login)],
      u.role === 'customer' ? ['Verified by staff', p.is_verified ? 'Yes' : 'No'] : null,
      u.role === 'customer' ? ['Customer id', p.customer_id] : null, u.role === 'customer' ? ['Employee id', p.employee_id] : null,
      u.role === 'customer' ? ['Policy number', p.policy_number] : null, u.role === 'customer' ? ['Date of birth', p.date_of_birth ? C.date(p.date_of_birth) : '-'] : null,
      u.role === 'customer' ? ['Address', [p.address_line, p.city, p.state, p.pincode].filter(Boolean).join(', ')] : null,
      u.role === 'vendor' ? ['Vendor', u.extra] : null,
      u.role === 'staff' ? ['Staff role', u.extra] : null, u.role === 'staff' ? ['Designation', p.designation] : null, u.role === 'staff' ? ['Department', p.department] : null,
      u.role === 'staff' ? ['Admin password login', p.has_password ? 'Password set' : 'Not set (OTP login only)'] : null,
    ]);
    if (p.internal_notes) h += '<div class="c-note"><b>Internal notes:</b> ' + esc(p.internal_notes) + '</div>';
    if (u.recent && u.recent.length) {
      h += '<h3 class="c-section">Recent bookings</h3>' + C.table([
        { label: 'Reference', key: 'reference' }, { label: 'Vendor', key: 'vendor' }, { label: 'Visit', render: function (r) { return C.date(r.date); } },
        { label: 'Status', render: function (r) { return C.badge(r.status_label); } }, { label: 'Total', num: true, render: function (r) { return C.money(r.total); } },
      ], u.recent);
    }
    h += '<div class="d-flex gap-2 flex-wrap mt-3">';
    if (u.role === 'customer' || u.role === 'staff') h += '<button type="button" class="c-btn" id="u-edit"><i class="bi bi-pencil"></i> Edit details</button>';
    if (u.role === 'customer' && !p.is_verified) h += '<button type="button" class="c-btn c-btn--green" id="u-verify"><i class="bi bi-patch-check"></i> Mark verified</button>';
    if (u.role === 'vendor') h += '<a class="c-btn" href="' + root.dataset.vendorsUrl + '?vendor=' + (u.vendor_id || '') + '">Open vendor</a>';
    h += '<button type="button" class="c-btn ' + (u.active ? 'c-btn--red' : 'c-btn--green') + '" id="u-active">' + (u.active ? 'Deactivate login' : 'Activate login') + '</button></div>';
    m.setBody(h);

    const on = function (id2, fn) { const el = document.getElementById(id2); if (el) el.addEventListener('click', fn); };
    on('u-verify', async function () { const r = await C.post(api, 'verify', {}, { user_id: id }); EW.toast(r.success ? 'Marked verified' : r.error); if (r.success) { m.hide(); load(); } });
    on('u-active', async function () { const r = await C.post(api, 'set-active', { active: !u.active }, { user_id: id }); EW.toast(r.success ? 'Updated' : r.error); if (r.success) { m.hide(); load(); } });
    on('u-edit', function () {
      m.hide();
      if (u.role === 'customer') {
        C.formModal('Edit customer', customerSpecs(Object.assign({ first_name: u.first_name, last_name: u.last_name, mobile: u.mobile, email: u.email }, p)), function (v) { return C.post(api, 'update', v, { user_id: id }); },
          { onDone: function () { EW.toast('Saved'); load(); } });
      } else {
        const mm = C.formModal('Edit staff member', staffSpecs(p, u), function (v) {
          v.custom_permissions = readPerms(mm.el.querySelector('form'));
          return C.post(api, 'update', v, { user_id: id });
        }, { onDone: function () { EW.toast('Saved'); load(); }, onOpen: function (f) { f.insertAdjacentHTML('beforeend', permissionBlock(p.staff_role, p.custom_permissions)); } });
      }
    });
  }

  document.getElementById('list').addEventListener('click', function (e) { const tr = e.target.closest('tr[data-row]'); if (tr) openUser(tr.dataset.row); });
  document.getElementById('pager').addEventListener('click', function (e) { const b = e.target.closest('[data-page]'); if (b && !b.disabled) { page = Number(b.dataset.page); load(); } });

  async function init() {
    const o = await C.get(api, 'options');
    if (o.success) opts = o.data;
    const acts = document.getElementById('actions');
    acts.innerHTML = '<button type="button" class="c-btn" id="add-customer"><i class="bi bi-person-plus"></i> Add customer</button>' +
      '<a class="c-btn c-btn--ghost" href="' + root.dataset.vendorsUrl + '?new=1"><i class="bi bi-shop"></i> Add vendor</a>' +
      (opts.can_create_staff ? '<button type="button" class="c-btn c-btn--ghost" id="add-staff"><i class="bi bi-person-badge"></i> Add manager / executive</button>' : '');
    document.getElementById('add-customer').addEventListener('click', addCustomer);
    const as = document.getElementById('add-staff');
    if (as) as.addEventListener('click', addStaff);

    form.innerHTML = C.search('Name, mobile, email, id, policy number') +
      C.sel('role', 'Role', C.options(opts.roles)) +
      C.sel('staff_role', 'Staff role', C.options([{ value: 'manager', label: 'Manager' }, { value: 'executive', label: 'Executive' }, { value: 'hod', label: 'Admin' }])) +
      C.sel('active', 'Login', '<option value="">All</option><option value="1">Active</option><option value="0">Inactive</option>') +
      C.sel('verified', 'Mobile verified', '<option value="">All</option><option value="1">Verified</option><option value="0">Not verified</option>') +
      C.sel('source', 'Registered via', C.options(opts.sources)) +
      C.sel('branch', 'Branch', C.options(opts.branches, 'id', 'name')) +
      C.filterField('City', '<input class="form-control" data-f="city" placeholder="City">') +
      C.dateF('date_from', 'Joined from') + C.dateF('date_to', 'Joined to') +
      C.sel('sort', 'Sort by', '<option value="">Newest</option><option value="oldest">Oldest</option><option value="name">Name</option><option value="bookings">Most bookings</option>') + C.resetBtn();
    C.bindFilters(form, function () { page = 1; load(); });
    load();
  }
  init();
})();
