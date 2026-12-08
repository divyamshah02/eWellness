(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const fileEl = document.getElementById('file');
  const btnCheck = document.getElementById('btn-check');
  const btnImport = document.getElementById('btn-import');
  const summary = document.getElementById('summary');
  const results = document.getElementById('results');
  const guideBody = document.getElementById('guide-body');
  const esc = EW.esc;
  const HELP = {
    vendors: 'One row per vendor. Name, category and address are required. Add a login mobile to create the vendor login at the same time.',
    customers: 'One row per customer. First name and mobile are required. Mobile numbers must be unique.',
    tests: 'One row per test, package or check-up. Vendor code, test name, service category, MRP and vendor rate are required. The vendor must already offer the service category.',
  };
  const NOUN = { vendors: 'vendors', customers: 'customers', tests: 'tests' };
  let kind = 'vendors';
  let checked = false;
  const guides = {};

  function reset() {
    checked = false;
    summary.innerHTML = '';
    results.innerHTML = '';
    btnImport.disabled = true;
    btnCheck.disabled = !fileEl.files.length;
    document.getElementById('kind-help').textContent = HELP[kind];
    loadGuide();
  }

  // Errors stay on the page, next to the buttons, until the next action. A toast disappears too quickly to read.
  function showError(message) {
    summary.innerHTML = '<div class="c-note c-note--warn" role="alert"><b>' + esc(message) + '</b></div>';
    results.innerHTML = '';
    summary.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  async function loadGuide() {
    const wanted = kind;
    if (!guides[wanted]) {
      const res = await C.get(api, 'guide', { kind: wanted });
      if (!res.success) { guideBody.innerHTML = ''; return; }
      guides[wanted] = res.data;
    }
    if (wanted !== kind) return;
    const g = guides[wanted];
    guideBody.innerHTML =
      '<h3>Steps</h3><ol>' + g.steps.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ol>' +
      '<h3>Things to remember</h3><ul>' + g.tips.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ul>' +
      '<h3>Columns</h3>' +
      C.table([
        { label: 'Column', render: function (c) { return '<b>' + esc(c.header) + '</b>'; } },
        { label: 'Required', render: function (c) { return c.required ? '<span class="c-badge is-danger">Required</span>' : 'Optional'; } },
        { label: 'What to enter', render: function (c) { return esc(c.hint || '-'); } },
      ], g.columns, {});
  }

  function show(data) {
    const tone = data.failed ? 'c-note--warn' : '';
    summary.innerHTML = '<div class="c-note ' + tone + '">' +
      '<b>' + data.ok + ' of ' + data.total + ' rows ' + (data.dry_run ? 'are ready to import' : 'imported') + '.</b> ' +
      (data.failed ? data.failed + ' row' + (data.failed === 1 ? '' : 's') + ' ' + (data.dry_run ? 'need fixing and will be skipped.' : 'were skipped.') : 'No problems found.') +
      (data.failed ? ' Fix them in your file using the How to fix column, then upload it again.' : '') +
      '</div>';
    const rows = data.results.filter(function (r) { return !r.ok; }).concat(data.results.filter(function (r) { return r.ok; }));
    results.innerHTML = C.table([
      { label: 'Row', num: true, key: 'row' },
      { label: kind === 'tests' ? 'Test' : 'Name', render: function (r) { return esc(r.label || '-'); } },
      { label: 'Result', render: function (r) { return C.badge(r.ok ? 'approved' : 'rejected', r.ok ? (data.dry_run ? 'Ready' : 'Imported') : 'Skipped'); } },
      { label: 'Problem', render: function (r) { return r.ok ? '' : esc(r.message); } },
      { label: 'How to fix', render: function (r) { return r.ok || !r.fix ? '' : esc(r.fix); } },
    ], rows, {});
  }

  async function send(path, button, label) {
    const body = new FormData();
    body.append('kind', kind);
    body.append('file', fileEl.files[0]);
    EW.setBusy(button, true, label);
    const res = await EW.api('/' + api + '/' + path + '/', { method: 'POST', data: body });
    EW.setBusy(button, false);
    if (!res.success) { showError(res.error || 'Could not read this file.'); return null; }
    return res.data;
  }

  C.tabs(document.getElementById('kind-tabs'), function (value) { kind = value; fileEl.value = ''; reset(); });
  fileEl.addEventListener('change', reset);
  document.getElementById('dl-blank').addEventListener('click', function (e) {
    C.download('/' + api + '/template/' + C.qs({ kind: kind }), e.currentTarget);
  });
  document.getElementById('dl-sample').addEventListener('click', function (e) {
    C.download('/' + api + '/template/' + C.qs({ kind: kind, filled: 'true' }), e.currentTarget);
  });
  btnCheck.addEventListener('click', async function () {
    const data = await send('check', btnCheck, 'Checking');
    if (!data) return;
    show(data);
    checked = data.ok > 0;
    btnImport.disabled = !checked;
  });
  btnImport.addEventListener('click', async function () {
    if (!checked) return;
    const data = await send('run', btnImport, 'Importing');
    if (!data) return;
    show(data);
    checked = false;
    btnImport.disabled = true;
    EW.toast(data.ok + ' ' + NOUN[kind] + ' imported.');
  });

  reset();
})();
