(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const fileEl = document.getElementById('file');
  const btnCheck = document.getElementById('btn-check');
  const btnImport = document.getElementById('btn-import');
  const summary = document.getElementById('summary');
  const results = document.getElementById('results');
  const esc = EW.esc;
  const HELP = {
    vendors: 'One row per vendor. Name, category and address are required. Add a login mobile to create the vendor login at the same time.',
    customers: 'One row per customer. First name and mobile are required. Mobile numbers must be unique.',
  };
  let kind = 'vendors';
  let checked = false;

  function reset() {
    checked = false;
    summary.innerHTML = '';
    results.innerHTML = '';
    btnImport.disabled = true;
    btnCheck.disabled = !fileEl.files.length;
    document.getElementById('kind-help').textContent = HELP[kind];
  }

  function show(data) {
    const tone = data.failed ? 'c-note--warn' : '';
    summary.innerHTML = '<div class="c-note ' + tone + '">' +
      '<b>' + data.ok + ' of ' + data.total + ' rows ' + (data.dry_run ? 'are ready to import' : 'imported') + '.</b> ' +
      (data.failed ? data.failed + ' row' + (data.failed === 1 ? '' : 's') + ' ' + (data.dry_run ? 'need fixing and will be skipped.' : 'were skipped.') : 'No problems found.') +
      '</div>';
    const rows = data.results.filter(function (r) { return !r.ok; }).concat(data.results.filter(function (r) { return r.ok; }));
    results.innerHTML = C.table([
      { label: 'Row', num: true, key: 'row' },
      { label: 'Name', render: function (r) { return esc(r.label || '-'); } },
      { label: 'Result', render: function (r) { return C.badge(r.ok ? 'approved' : 'rejected', r.ok ? (data.dry_run ? 'Ready' : 'Imported') : 'Skipped'); } },
      { label: 'Details', render: function (r) { return r.ok ? '' : esc(r.message); } },
    ], rows, { rowKey: 'row' });
  }

  async function send(path, button, label) {
    const body = new FormData();
    body.append('kind', kind);
    body.append('file', fileEl.files[0]);
    EW.setBusy(button, true, label);
    const res = await EW.api('/' + api + '/' + path + '/', { method: 'POST', data: body });
    EW.setBusy(button, false);
    if (!res.success) { EW.toast(res.error || 'Could not read this file.'); return null; }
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
    EW.toast(data.ok + ' ' + kind + ' imported.');
  });

  reset();
})();
