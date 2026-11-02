/* Shared helpers for every staff console page. */
(function () {
  const C = (window.C = window.C || {});
  const esc = EW.esc;

  // ---------- api
  C.qs = function (obj) {
    const p = new URLSearchParams();
    Object.keys(obj || {}).forEach(function (k) {
      const v = obj[k];
      if (v !== undefined && v !== null && v !== '') p.set(k, v);
    });
    const s = p.toString();
    return s ? '?' + s : '';
  };
  C.get = function (api, path, params) { return EW.api('/' + api + '/' + path + '/' + C.qs(params)); };
  C.post = function (api, path, data, params) { return EW.api('/' + api + '/' + path + '/' + C.qs(params), { method: 'POST', data: data || {} }); };

  // ---------- formatting
  C.money = function (v) { return EW.rupee(v); };
  C.money2 = function (v) { return '\u20B9' + Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
  C.date = function (v) {
    if (!v) return '-';
    const d = new Date(String(v).length === 10 ? v + 'T00:00:00' : v);
    return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
  };
  C.dateTime = function (v) {
    if (!v) return '-';
    return new Date(v).toLocaleString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  };
  C.iso = function (d) { const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000); return z.toISOString().slice(0, 10); };
  C.today = function () { return C.iso(new Date()); };
  C.daysAgo = function (n) { const d = new Date(); d.setDate(d.getDate() - n); return C.iso(d); };
  C.monthStart = function (offset) { const d = new Date(); return C.iso(new Date(d.getFullYear(), d.getMonth() + (offset || 0), 1)); };
  C.monthEnd = function (offset) { const d = new Date(); return C.iso(new Date(d.getFullYear(), d.getMonth() + (offset || 0) + 1, 0)); };
  C.yn = function (v) { return v ? 'Yes' : 'No'; };

  const TONES = {
    success: ['completed', 'approved', 'paid', 'active', 'live', 'refunded', 'valid', 'yes'],
    warning: ['pending', 'awaiting_vendor', 'draft', 'on_hold', 'unsettled', 'partial', 'unpaid', 'reschedule_pending', 'pending_payment', 'pending_review', 'partially_approved'],
    danger: ['cancelled', 'rejected', 'no_show', 'failed', 'refund_pending', 'revoked', 'expired', 'inactive'],
    info: ['confirmed', 'submitted', 'partially_paid'],
  };
  C.tone = function (status) {
    const s = String(status || '').toLowerCase();
    return Object.keys(TONES).find(function (t) { return TONES[t].indexOf(s) >= 0; }) || '';
  };
  C.badge = function (status, label) {
    const t = C.tone(status);
    return '<span class="c-badge' + (t ? ' is-' + t : '') + '">' + esc(label || status || '-') + '</span>';
  };

  // ---------- dom
  C.$ = function (sel, root) { return (root || document).querySelector(sel); };
  C.$$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };
  C.skeleton = function (h) { return '<div class="skeleton" style="height:' + (h || 120) + 'px;border-radius:14px"></div>'; };
  C.empty = function (msg, icon) { return '<div class="c-empty"><i class="bi ' + (icon || 'bi-inbox') + '"></i>' + esc(msg || 'Nothing to show.') + '</div>'; };
  C.debounce = function (fn, ms) { let t; return function () { const a = arguments; clearTimeout(t); t = setTimeout(function () { fn.apply(null, a); }, ms || 350); }; };
  C.toast = function (msg, ok) { EW.toast(msg); };

  C.options = function (list, valueKey, labelKey, placeholder) {
    return (placeholder === false ? '' : '<option value="">' + esc(placeholder || 'All') + '</option>') +
      (list || []).map(function (o) { return '<option value="' + esc(o[valueKey || 'value']) + '">' + esc(o[labelKey || 'label']) + '</option>'; }).join('');
  };

  // ---------- table
  // cols: [{label, key | render(row), num, cls}]
  C.table = function (cols, rows, opts) {
    opts = opts || {};
    if (!rows || !rows.length) return C.empty(opts.empty || 'No records match these filters.');
    const head = cols.map(function (c) { return '<th' + (c.num ? ' class="num"' : '') + '>' + (c.headHtml || esc(c.label)) + '</th>'; }).join('');
    const body = rows.map(function (r, i) {
      const cells = cols.map(function (c) {
        const v = c.render ? c.render(r, i) : esc(r[c.key] == null || r[c.key] === '' ? '-' : r[c.key]);
        return '<td' + (c.num ? ' class="num"' : '') + '>' + v + '</td>';
      }).join('');
      return '<tr' + (opts.rowKey ? ' class="is-click" data-row="' + esc(r[opts.rowKey]) + '"' : '') + '>' + cells + '</tr>';
    }).join('');
    const foot = opts.foot ? '<tfoot><tr>' + opts.foot + '</tr></tfoot>' : '';
    return '<div class="c-tablewrap"><table class="c-table"><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody>' + foot + '</table></div>';
  };

  C.pager = function (data, label) {
    if (!data || !data.total) return '';
    const from = (data.page - 1) * data.page_size + 1;
    const to = Math.min(data.page * data.page_size, data.total);
    return '<div class="c-pager"><span>Showing ' + from + '-' + to + ' of ' + data.total + ' ' + esc(label || 'records') + '</span><span>' +
      '<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-page="' + (data.page - 1) + '"' + (data.page <= 1 ? ' disabled' : '') + '><i class="bi bi-chevron-left"></i> Prev</button> ' +
      '<b class="mx-2">' + data.page + ' / ' + data.pages + '</b> ' +
      '<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-page="' + (data.page + 1) + '"' + (data.page >= data.pages ? ' disabled' : '') + '>Next <i class="bi bi-chevron-right"></i></button></span></div>';
  };

  // ---------- filters: any element with [data-f] inside the form is a filter
  C.readFilters = function (form) {
    const out = {};
    C.$$('[data-f]', form).forEach(function (el) {
      const v = el.type === 'checkbox' ? (el.checked ? '1' : '') : el.value;
      if (v !== '') out[el.dataset.f] = v;
    });
    return out;
  };
  C.bindFilters = function (form, onChange) {
    const fire = C.debounce(onChange, 300);
    form.addEventListener('input', function (e) { if (e.target.matches('[data-f]')) fire(); });
    form.addEventListener('change', function (e) { if (e.target.matches('select[data-f],input[type=date][data-f],input[type=checkbox][data-f]')) onChange(); });
    form.addEventListener('submit', function (e) { e.preventDefault(); onChange(); });
    const reset = C.$('[data-reset]', form);
    if (reset) reset.addEventListener('click', function () {
      C.$$('[data-f]', form).forEach(function (el) { if (el.type === 'checkbox') el.checked = false; else el.value = el.dataset.default || ''; });
      onChange();
    });
  };
  C.filterField = function (label, inner, cls) { return '<div class="c-f ' + (cls || '') + '"><label>' + esc(label) + '</label>' + inner + '</div>'; };
  C.sel = function (key, label, optionsHtml, def) { return C.filterField(label, '<select class="form-select" data-f="' + key + '"' + (def ? ' data-default="' + def + '"' : '') + '>' + optionsHtml + '</select>'); };
  C.dateF = function (key, label, value) { return C.filterField(label, '<input type="date" class="form-control" data-f="' + key + '"' + (value ? ' value="' + value + '" data-default="' + value + '"' : '') + '>'); };
  C.search = function (placeholder) { return C.filterField('Search', '<input type="search" class="form-control" data-f="q" placeholder="' + esc(placeholder || 'Search') + '">', 'c-f--wide'); };
  C.resetBtn = function () { return '<div class="c-f c-f--btn"><button type="button" class="c-btn c-btn--ghost" data-reset><i class="bi bi-arrow-counterclockwise"></i> Reset</button></div>'; };

  // ---------- modal
  C.modal = function (title, html, opts) {
    opts = opts || {};
    const wrap = document.createElement('div');
    wrap.className = 'modal fade';
    wrap.tabIndex = -1;
    wrap.innerHTML = '<div class="modal-dialog modal-dialog-scrollable modal-dialog-centered ' + (opts.size || 'modal-lg') + '"><div class="modal-content">' +
      '<div class="modal-header"><h2 class="modal-title">' + esc(title) + '</h2><button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button></div>' +
      '<div class="modal-body">' + html + '</div>' + (opts.footer ? '<div class="modal-footer">' + opts.footer + '</div>' : '') + '</div></div>';
    document.body.appendChild(wrap);
    const m = new bootstrap.Modal(wrap);
    wrap.addEventListener('hidden.bs.modal', function () { m.dispose(); wrap.remove(); if (opts.onClose) opts.onClose(); });
    m.show();
    return { el: wrap, hide: function () { m.hide(); }, body: C.$('.modal-body', wrap), setBody: function (h) { C.$('.modal-body', wrap).innerHTML = h; } };
  };

  // ---------- form building. spec: {name,label,type,options,value,full,required,help,step,rows}
  C.fieldHtml = function (f) {
    const id = 'f-' + f.name;
    let input;
    const val = f.value == null ? '' : f.value;
    const req = f.required ? ' required' : '';
    if (f.type === 'select') {
      input = '<select class="form-select" id="' + id + '" name="' + f.name + '"' + req + '>' + (f.options || []).map(function (o) {
        const v = typeof o === 'object' ? o.value : o, l = typeof o === 'object' ? o.label : o;
        return '<option value="' + esc(v) + '"' + (String(v) === String(val) ? ' selected' : '') + '>' + esc(l) + '</option>';
      }).join('') + '</select>';
    } else if (f.type === 'textarea') {
      input = '<textarea class="form-control" id="' + id + '" name="' + f.name + '" rows="' + (f.rows || 3) + '"' + req + '>' + esc(val) + '</textarea>';
    } else if (f.type === 'checkbox') {
      return '<div class="' + (f.full ? 'c-full ' : '') + 'form-check form-switch"><input class="form-check-input" type="checkbox" role="switch" id="' + id + '" name="' + f.name + '"' + (val ? ' checked' : '') + '><label class="form-check-label" for="' + id + '">' + esc(f.label) + '</label></div>';
    } else {
      input = '<input class="form-control" id="' + id + '" name="' + f.name + '" type="' + (f.type || 'text') + '" value="' + esc(val) + '"' + (f.step ? ' step="' + f.step + '"' : '') + (f.max ? ' maxlength="' + f.max + '"' : '') + (f.placeholder ? ' placeholder="' + esc(f.placeholder) + '"' : '') + req + '>';
    }
    return '<div class="' + (f.full ? 'c-full' : '') + '"><label for="' + id + '">' + esc(f.label) + (f.required ? ' *' : '') + '</label>' + input + (f.help ? '<small class="text-muted">' + esc(f.help) + '</small>' : '') + '</div>';
  };
  C.formHtml = function (specs, id) {
    return '<form class="c-form" id="' + (id || 'c-form') + '" novalidate>' + specs.map(function (s) { return s.heading ? '<h3>' + esc(s.heading) + '</h3>' : C.fieldHtml(s); }).join('') + '</form>';
  };
  C.readForm = function (form) {
    const out = {};
    C.$$('[name]', form).forEach(function (el) {
      if (el.type === 'checkbox') out[el.name] = el.checked;
      else out[el.name] = el.value;
    });
    return out;
  };

  /** Opens a form in a modal and posts it. onDone receives the response data. */
  C.formModal = function (title, specs, submit, opts) {
    opts = opts || {};
    const id = 'c-form-' + Date.now();
    const m = C.modal(title, '<div id="' + id + '-err" class="c-note c-note--warn d-none"></div>' + C.formHtml(specs, id), {
      size: opts.size || 'modal-lg',
      footer: '<button type="button" class="c-btn c-btn--ghost" data-bs-dismiss="modal">Cancel</button><button type="button" class="c-btn" id="' + id + '-go">' + esc(opts.cta || 'Save') + '</button>',
    });
    const go = C.$('#' + id + '-go', m.el), err = C.$('#' + id + '-err', m.el), form = C.$('#' + id, m.el);
    if (opts.onOpen) opts.onOpen(form, m);
    go.addEventListener('click', async function () {
      err.classList.add('d-none');
      EW.setBusy(go, true, 'Saving');
      const res = await submit(C.readForm(form));
      EW.setBusy(go, false);
      if (!res.success) { err.textContent = res.error || 'Could not save.'; err.classList.remove('d-none'); return; }
      m.hide();
      if (opts.onDone) opts.onDone(res.data);
    });
    return m;
  };

  /** Ask a short question (reason, UTR ...) then post. */
  C.prompt = function (title, specs, cta, submit, onDone, tone) {
    return C.formModal(title, specs, submit, { size: 'modal-md', cta: cta, onDone: onDone });
  };

  C.dl = function (pairs) {
    return '<dl class="c-dl">' + pairs.filter(function (p) { return p; }).map(function (p) {
      return '<div><dt>' + esc(p[0]) + '</dt><dd>' + (p[2] ? p[1] : esc(p[1] == null || p[1] === '' ? '-' : p[1])) + '</dd></div>';
    }).join('') + '</dl>';
  };

  C.kpis = function (items) {
    return '<div class="c-kpis">' + items.map(function (k) {
      const tag = k.href ? 'a href="' + k.href + '"' : 'div';
      const icon = k.icon ? '<span class="c-kpi__icon" aria-hidden="true"><i class="bi ' + k.icon + '"></i></span>' : '';
      return '<' + tag + ' class="c-kpi' + (k.alert ? ' is-alert' : '') + '"><small>' + esc(k.label) + '</small><b>' + esc(k.value) + '</b>' + icon + (k.note ? '<em>' + esc(k.note) + '</em>' : '') + '</' + (k.href ? 'a' : 'div') + '>';
    }).join('') + '</div>';
  };

  // ---------- file download (Excel)
  C.download = async function (url, button) {
    if (button) EW.setBusy(button, true, 'Preparing');
    try {
      const res = await fetch(url, { credentials: 'same-origin', headers: { 'X-CSRFToken': EW.getCookie('csrftoken') } });
      const type = res.headers.get('Content-Type') || '';
      if (!res.ok || type.indexOf('json') >= 0) {
        let msg = 'Could not create the file.';
        try { msg = (await res.json()).error || msg; } catch (e) { /* ignore */ }
        EW.toast(msg);
        return false;
      }
      const blob = await res.blob();
      const name = res.headers.get('X-Filename') || 'export.xlsx';
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = name;
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      EW.toast('Downloaded ' + name);
      return true;
    } finally {
      if (button) EW.setBusy(button, false);
    }
  };

  C.tabs = function (el, onSelect) {
    el.addEventListener('click', function (e) {
      const b = e.target.closest('[data-tab]');
      if (!b) return;
      C.$$('[data-tab]', el).forEach(function (t) { t.classList.toggle('is-active', t === b); });
      onSelect(b.dataset.tab);
    });
  };
})();
