/* API key helpers shared by the vendors and third party pages. */
(function () {
  const esc = EW.esc;

  C.showToken = function (key) {
    const m = C.modal('Copy this API key now', '<div class="c-note c-note--warn">This key is shown <b>only once</b>. Store it somewhere safe and share it only with the vendor or third party. If it is lost, revoke it and issue a new one.</div>' +
      C.dl([['Name', key.name], ['Kind', key.kind === 'partner' ? 'Third party: ' + key.partner_name : 'Vendor: ' + key.vendor], ['Scopes', (key.scopes || []).join(', ')]]) +
      '<label class="mt-3">API key</label><div class="input-group"><input class="form-control font-monospace" id="raw-key" readonly value="' + esc(key.raw_token) + '">' +
      '<button type="button" class="c-btn" id="copy-key"><i class="bi bi-clipboard"></i> Copy</button></div>' +
      '<p class="small text-muted mt-3 mb-2">Send it in the <code>Authorization: Bearer &lt;key&gt;</code> header. Everything uploaded with it waits in <b>Approvals</b> before going live, unless auto approval is switched on.</p>' +
      '<p class="small mb-0"><a href="/developers/api/" target="_blank" rel="noopener"><i class="bi bi-book"></i> Share the API documentation</a> and sample script with whoever will use this key.</p>', { size: 'modal-md' });
    m.el.querySelector('#copy-key').addEventListener('click', function () {
      const input = m.el.querySelector('#raw-key');
      input.select();
      (navigator.clipboard ? navigator.clipboard.writeText(input.value) : Promise.resolve(document.execCommand('copy'))).then(function () { EW.toast('Key copied'); });
    });
  };

  /** cfg: {kind, vendors, scopes, vendor_id, partner_name, lockTarget, onDone} */
  C.issueKey = function (cfg) {
    const specs = [];
    if (cfg.kind === 'vendor') {
      specs.push({ name: 'vendor_id', label: 'Vendor', type: 'select', required: true, value: cfg.vendor_id || '', options: [{ value: '', label: 'Choose vendor' }].concat((cfg.vendors || []).map(function (v) { return { value: v.id, label: v.name }; })) });
    } else {
      specs.push({ name: 'partner_name', label: 'Third party name', required: true, value: cfg.partner_name || '' });
    }
    specs.push(
      { name: 'name', label: 'Key name', required: true, value: cfg.name || '', placeholder: 'e.g. Production sync' },
      { name: 'rate_limit', label: 'Requests per minute', type: 'number', value: 60 },
      { name: 'expires_on', label: 'Expires on (optional)', type: 'date' },
      { name: 'auto_approve_override', label: 'Auto approval for this key', type: 'select', options: [{ value: 'default', label: 'Follow platform setting' }, { value: '1', label: 'Go live without approval' }, { value: '0', label: 'Always wait for approval' }] },
      { name: 'allowed_ips', label: 'Allowed IP addresses (comma separated, blank for any)', full: true },
      { name: 'notes', label: 'Notes', type: 'textarea', full: true }
    );
    const m = C.formModal('Issue API key', specs, function (v) {
      v.kind = cfg.kind;
      v.scopes = C.$$('.scope:checked', m.el).map(function (c) { return c.value; });
      if (v.auto_approve_override !== 'default') v.auto_approve_override = v.auto_approve_override === '1';
      return C.post('console-vendor-api', 'token-issue', v);
    }, {
      cta: 'Issue key', size: 'modal-lg',
      onOpen: function (f) {
        f.insertAdjacentHTML('beforeend', '<div class="c-full"><label>What this key may do</label><div class="c-perms">' + (cfg.scopes || []).map(function (s, i) {
          return '<label><input type="checkbox" class="form-check-input scope" value="' + s.value + '"' + (i === 0 || cfg.kind === 'partner' && s.value !== 'read_appointments' ? ' checked' : '') + '> ' + esc(s.label) + '</label>';
        }).join('') + '</div></div>');
      },
      onDone: function (key) { C.showToken(key); if (cfg.onDone) cfg.onDone(key); },
    });
  };

  C.tokenTable = function (rows) {
    return C.table([
      { label: 'Key', render: function (t) { return '<b>' + esc(t.name) + '</b><span class="sub font-monospace">' + esc(t.prefix) + '...</span>'; } },
      { label: 'Belongs to', render: function (t) { return t.kind === 'partner' ? esc(t.partner_name) + '<span class="sub">Third party</span>' : esc(t.vendor) + '<span class="sub">Vendor</span>'; } },
      { label: 'Access', render: function (t) { return esc((t.scopes || []).join(', ')); } },
      { label: 'Approval', render: function (t) { return t.auto_approve_override === null ? 'Platform setting' : (t.auto_approve_override ? 'Goes live' : 'Needs approval'); } },
      { label: 'Used', render: function (t) { return t.total_requests + ' calls<span class="sub">' + (t.last_used_at ? 'Last ' + C.dateTime(t.last_used_at) : 'Never used') + '</span>'; } },
      { label: 'Expires', render: function (t) { return t.expires_at ? C.date(t.expires_at) : 'Never'; } },
      { label: 'Status', render: function (t) { return t.revoked ? C.badge('revoked', 'Revoked') : (t.valid ? C.badge('active', 'Active') : C.badge('expired', 'Expired')); } },
      { label: '', render: function (t) { return t.revoked ? '' : '<button type="button" class="c-btn c-btn--red c-btn--sm" data-revoke="' + t.id + '">Revoke</button>'; } },
    ], rows, { empty: 'No API keys yet.' });
  };

  C.bindRevoke = function (container, onDone) {
    container.addEventListener('click', function (e) {
      const b = e.target.closest('[data-revoke]');
      if (!b) return;
      C.prompt('Revoke this key?', [{ name: 'confirm', label: 'The key stops working immediately. Type REVOKE to confirm.', required: true, full: true }], 'Revoke key', function (v) {
        if (String(v.confirm).trim().toUpperCase() !== 'REVOKE') return Promise.resolve({ success: false, error: 'Type REVOKE to confirm.' });
        return C.post('console-vendor-api', 'token-revoke', {}, { token_id: b.dataset.revoke });
      }, function () { EW.toast('Key revoked'); onDone(); });
    });
  };
})();
