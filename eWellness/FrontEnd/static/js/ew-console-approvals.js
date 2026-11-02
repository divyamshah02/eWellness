(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const vapi = root.dataset.vendorApi;
  const form = document.getElementById('filters');
  const listEl = document.getElementById('list');
  const esc = EW.esc;
  const state = { tab: 'batches', page: 1 };

  const CHANNELS = [{ value: 'vendor_api', label: 'Vendor API' }, { value: 'partner_api', label: 'Third party API' }, { value: 'vendor_portal', label: 'Vendor portal' }, { value: 'staff_upload', label: 'Staff bulk upload' }];
  const BATCH_STATUS = [{ value: 'pending_review', label: 'Waiting' }, { value: 'approved', label: 'Approved' }, { value: 'auto_approved', label: 'Auto approved' }, { value: 'rejected', label: 'Rejected' }, { value: 'partially_approved', label: 'Partly reviewed' }, { value: 'failed', label: 'Failed' }];

  async function counts() {
    const r = await C.get(api, 'summary');
    if (!r.success) return;
    document.getElementById('counts').innerHTML = C.kpis([
      { label: 'Upload batches waiting', value: r.data.batches, alert: r.data.batches > 0 },
      { label: 'Tests waiting', value: r.data.tests, alert: r.data.tests > 0 },
      { label: 'Vendors waiting', value: r.data.vendors, alert: r.data.vendors > 0 },
    ]);
  }

  function filtersFor(tab) {
    if (tab === 'batches') {
      return C.search('Batch, vendor, third party') + C.sel('status', 'Status', C.options(BATCH_STATUS)) + C.sel('channel', 'Channel', C.options(CHANNELS)) +
        C.sel('data_type', 'Contains', '<option value="">All</option><option value="services">Tests and prices</option><option value="vendors">Vendors</option>') +
        C.dateF('date_from', 'From') + C.dateF('date_to', 'To') + C.resetBtn();
    }
    return C.search(tab === 'tests' ? 'Test, code, vendor' : 'Name, code, city') + C.resetBtn();
  }

  async function load() {
    listEl.innerHTML = C.skeleton(240);
    const params = C.readFilters(form);
    params.page = state.page;
    let res;
    if (state.tab === 'batches') res = await C.get(api, 'batches', params);
    else if (state.tab === 'tests') { params.needs_review = 1; res = await C.get(vapi, 'services', params); }
    else { params.approval = 'pending'; res = await C.get(vapi, 'list', params); }
    if (!res.success) { listEl.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    document.getElementById('list-title').textContent = d.total + ' in this queue';
    const bulk = state.tab !== 'batches' && d.rows.length;
    document.getElementById('actions').innerHTML = bulk ?
      '<button type="button" class="c-btn c-btn--green" data-bulk="1">Approve selected</button><button type="button" class="c-btn c-btn--red" data-bulk="0">Reject selected</button>' : '';
    const pick = { label: 'Select', headHtml: '<input type="checkbox" class="form-check-input" id="sel-all" aria-label="Select all">', render: function (r) { return '<input type="checkbox" class="form-check-input pick" value="' + r.id + '" aria-label="Select">'; } };
    let cols;
    if (state.tab === 'batches') {
      cols = [
        { label: 'Batch', render: function (r) { return '<b>' + esc(r.ref) + '</b><span class="sub">' + C.dateTime(r.at) + '</span>'; } },
        { label: 'From', render: function (r) { return esc(r.source) + '<span class="sub">' + esc(r.channel_label) + '</span>'; } },
        { label: 'Vendor', key: 'vendor' }, { label: 'Contains', key: 'type_label' },
        { label: 'Records', render: function (r) { return r.total + '<span class="sub">' + r.created + ' new, ' + r.updated + ' edits' + (r.failed ? ', <b class="text-danger">' + r.failed + ' failed</b>' : '') + '</span>'; } },
        { label: 'Waiting', num: true, key: 'pending' },
        { label: 'Status', render: function (r) { return C.badge(r.status, r.status_label) + (r.auto_approved ? '<span class="sub">Auto approved</span>' : ''); } },
        { label: 'Reviewed by', render: function (r) { return esc(r.reviewed_by || '-') + (r.reviewed_at ? '<span class="sub">' + C.date(r.reviewed_at) + '</span>' : ''); } },
      ];
    } else if (state.tab === 'tests') {
      cols = [pick,
        { label: 'Test', render: function (r) { return '<b>' + esc(r.name) + '</b><span class="sub">' + esc(r.code) + '</span>'; } },
        { label: 'Vendor', key: 'vendor' }, { label: 'What changed', render: function (r) { return r.has_pending ? C.badge('pending', 'Edit to a live test') : C.badge('pending', 'New test'); } },
        { label: 'Vendor price', num: true, render: function (r) { return C.money(r.vendor_price); } },
        { label: 'Customer price', num: true, render: function (r) { return C.money(r.customer_price); } },
        { label: 'Sent via', key: 'source_label' }, { label: 'Updated', render: function (r) { return C.dateTime(r.updated_at); } },
      ];
    } else {
      cols = [pick,
        { label: 'Vendor', render: function (r) { return '<b>' + esc(r.name) + '</b><span class="sub">' + esc(r.code) + '</span>'; } },
        { label: 'Type', key: 'category_label' }, { label: 'City', key: 'city' }, { label: 'Contact', key: 'contact' },
        { label: 'Sent via', render: function (r) { return esc(r.source_label) + (r.partner_name ? '<span class="sub">' + esc(r.partner_name) + '</span>' : ''); } },
        { label: 'Added', render: function (r) { return C.date(r.created_at); } },
      ];
    }
    listEl.innerHTML = C.table(cols, d.rows, { rowKey: 'id', empty: 'Nothing is waiting for approval.' });
    document.getElementById('pager').innerHTML = C.pager(d, 'items');
  }

  function reviewPrompt(title, approve, run) {
    if (approve) { run('').then(done); return; }
    C.prompt(title, [{ name: 'reason', label: 'Reason (shown to the vendor)', type: 'textarea', required: true, full: true }], 'Reject',
      function (v) { return run(v.reason); }, done);
  }
  function done() { EW.toast('Done'); counts(); load(); }

  async function openBatch(id) {
    const m = C.modal('Upload batch', C.skeleton(260), { size: 'modal-xl' });
    const res = await C.get(api, 'batch-detail', { batch_id: id });
    if (!res.success) { m.setBody(C.empty(res.error)); return; }
    const b = res.data;
    let h = C.dl([
      ['Batch', b.ref], ['Status', C.badge(b.status, b.status_label), true], ['From', b.source + ' (' + b.channel_label + ')'], ['Vendor', b.vendor || '-'],
      ['Received', C.dateTime(b.at)], ['Contains', b.type_label], ['Records', b.total + ' (' + b.created + ' new, ' + b.updated + ' edits, ' + b.failed + ' failed)'],
      b.reviewed_by ? ['Reviewed by', b.reviewed_by + ' on ' + C.date(b.reviewed_at)] : null, b.review_notes ? ['Review note', b.review_notes] : null,
    ]);
    if (b.errors && b.errors.length) h += '<div class="c-note c-note--warn"><b>Rows that failed to load:</b><ul class="mb-0">' + b.errors.map(function (e) { return '<li>' + esc(typeof e === 'string' ? e : JSON.stringify(e)) + '</li>'; }).join('') + '</ul></div>';
    h += '<h3 class="c-section">Records in this batch</h3>' + C.table([
      { label: 'Record', render: function (r) { return '<b>' + esc(r.name) + '</b><span class="sub">' + (r.kind === 'test' ? 'Test' : 'Vendor') + ' &middot; ' + esc(r.action) + '</span>'; } },
      { label: 'Vendor', key: 'vendor' },
      { label: 'Price', render: function (r) { return r.kind === 'test' ? C.money2(r.vendor_price) + ' to vendor<span class="sub">' + C.money2(r.customer_price) + ' to customer</span>' : '-'; } },
      { label: 'Requested edit', render: function (r) { const pc = r.pending_changes || {}; const k = Object.keys(pc); return k.length ? k.map(function (x) { return esc(x.replace(/_/g, ' ')) + ': <b>' + esc(pc[x]) + '</b>'; }).join('<br>') : '-'; } },
      { label: 'State', render: function (r) { return C.badge(r.status) + (r.has_pending ? '<span class="sub">Edit waiting</span>' : ''); } },
    ], b.items, { empty: 'No records.' });
    if (b.status === 'pending_review' || b.status === 'partially_approved') {
      h += '<div class="d-flex gap-2 mt-3"><button type="button" class="c-btn c-btn--green" id="b-ok">Approve everything in this batch</button><button type="button" class="c-btn c-btn--red" id="b-no">Reject</button></div>';
    }
    m.setBody(h);
    const ok = m.el.querySelector('#b-ok'), no = m.el.querySelector('#b-no');
    if (ok) ok.addEventListener('click', async function () { const r = await C.post(api, 'review-batch', { approve: true }, { batch_id: id }); if (r.success) { m.hide(); done(); } else EW.toast(r.error); });
    if (no) no.addEventListener('click', function () {
      C.prompt('Reject ' + b.ref, [{ name: 'reason', label: 'Reason', type: 'textarea', required: true, full: true }], 'Reject batch',
        function (v) { return C.post(api, 'review-batch', { approve: false, reason: v.reason }, { batch_id: id }); }, function () { m.hide(); done(); });
    });
  }

  document.getElementById('tabs').addEventListener('click', function (e) {
    const b = e.target.closest('[data-tab]');
    if (!b) return;
    state.tab = b.dataset.tab; state.page = 1;
    C.$$('[data-tab]', e.currentTarget).forEach(function (t) { t.classList.toggle('is-active', t === b); });
    form.innerHTML = filtersFor(state.tab);
    C.bindFilters(form, function () { state.page = 1; load(); });
    load();
  });
  document.getElementById('pager').addEventListener('click', function (e) { const b = e.target.closest('[data-page]'); if (b && !b.disabled) { state.page = Number(b.dataset.page); load(); } });
  listEl.addEventListener('change', function (e) { if (e.target.id === 'sel-all') C.$$('.pick', listEl).forEach(function (c) { c.checked = e.target.checked; }); });
  listEl.addEventListener('click', function (e) {
    const tr = e.target.closest('tr[data-row]');
    if (!tr || e.target.closest('input')) return;
    if (state.tab === 'batches') openBatch(tr.dataset.row);
    else if (state.tab === 'tests') window.location = root.dataset.vendorsUrl + '?tab=tests&test=' + tr.dataset.row;
    else window.location = root.dataset.vendorsUrl + '?vendor=' + tr.dataset.row;
  });
  document.getElementById('actions').addEventListener('click', function (e) {
    const b = e.target.closest('[data-bulk]');
    if (!b) return;
    const ids = C.$$('.pick:checked', listEl).map(function (c) { return Number(c.value); });
    if (!ids.length) { EW.toast('Tick at least one row first.'); return; }
    const approve = b.dataset.bulk === '1';
    reviewPrompt('Reject ' + ids.length + ' selected', approve, function (reason) {
      return C.post(api, 'bulk-review', { kind: state.tab, ids: ids, approve: approve, reason: reason });
    });
  });

  form.innerHTML = filtersFor('batches');
  C.bindFilters(form, function () { state.page = 1; load(); });
  counts();
  load();
  const batchParam = new URLSearchParams(location.search).get('batch');
  if (batchParam) openBatch(batchParam);
})();
