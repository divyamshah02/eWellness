/* Helpers shared by every partner (vendor) page. */
(function () {
  'use strict';

  const EW = (window.EW = window.EW || {});
  const esc = EW.esc;
  const V = (EW.v = {});

  const TONES = {
    awaiting_vendor: 'is-warn', confirmed: 'is-info', completed: 'is-good', cancelled: 'is-bad', no_show: 'is-bad',
    approved: 'is-good', pending: 'is-warn', rejected: 'is-bad', paid: 'is-good', on_hold: 'is-warn', draft: 'is-info',
    visited: 'is-good', not_visited: 'is-bad', uploaded: 'is-good', released: 'is-good',
  };

  TONES.reschedule_pending = 'is-warn';

  V.tone = function (key) { return TONES[key] || ''; };
  V.badge = function (label, key) { return '<span class="appt-status ' + V.tone(key) + '">' + esc(label) + '</span>'; };

  // One appointment card for every partner page: title, time, patient, reference, then status and amount on a footer row.
  V.card = function (a, href, cta) {
    const extra = a.services.length > 2 ? ' +' + (a.services.length - 2) : '';
    const title = a.services.slice(0, 2).join(', ') + extra || a.category;
    const heading = !a.change ? '' : a.change.by === 'customer'
      ? (a.change.is_counter ? 'Customer suggested another time' : 'Customer wants to move this')
      : 'Waiting for the customer to answer';
    const change = a.change
      ? '<div class="v-appt__change"><span>' + esc(heading) + '</span>' +
        '<span>Current: <s>' + esc(a.change.old_date + ', ' + a.change.old_time) + '</s></span>' +
        '<span>Proposed: <b>' + esc(a.change.new_date + ', ' + a.change.new_time) + '</b></span></div>'
      : '';
    return '<a class="v-appt' + (a.change && a.change.by === 'customer' ? ' is-urgent' : '') + '" href="' + href + '">' +
      '<div class="v-appt__main"><div class="v-appt__date"><b>' + esc(a.day) + '</b><small>' + esc(a.month) + '</small></div>' +
      '<div class="v-appt__body"><span class="v-appt__title">' + esc(title) + '</span>' +
      '<span class="v-appt__when">' + esc(a.weekday) + ', ' + esc(a.time) + '</span>' +
      '<span class="v-appt__who">' + esc(a.patient_name) + '</span>' +
      '<span class="v-appt__ref">' + esc(a.reference) + ' &middot; ' + esc(a.category) + '</span>' + change + '</div></div>' +
      '<div class="v-appt__foot"><div class="v-appt__foot-left">' + V.badge(a.status_label, a.status) + '</div>' +
      '<span class="v-appt__amount">' + EW.rupee(a.payable) + '</span></div>' +
      (cta ? '<span class="v-appt__cta"><span>' + esc(cta) + '</span><i class="bi bi-arrow-right" aria-hidden="true"></i></span>' : '') + '</a>';
  };

  V.qs = function (obj) {
    const p = new URLSearchParams();
    Object.keys(obj).forEach(function (k) {
      if (obj[k] !== '' && obj[k] != null && obj[k] !== 'all') p.set(k, obj[k]);
    });
    return p.toString();
  };

  V.debounce = function (fn, wait) {
    let t;
    return function () {
      const args = arguments;
      clearTimeout(t);
      t = setTimeout(function () { fn.apply(null, args); }, wait || 300);
    };
  };

  V.skeleton = function (rows) {
    return new Array(rows || 3).fill('<div class="skeleton" style="height:84px;margin-bottom:.7rem"></div>').join('');
  };

  V.empty = function (icon, text) {
    return '<div class="empty-state"><i class="bi ' + icon + '"></i>' + esc(text) + '</div>';
  };

  V.error = function (message) {
    return '<div class="empty-state"><i class="bi bi-exclamation-triangle"></i>' + esc(message || 'Something went wrong.') + '</div>';
  };

  V.pager = function (el, meta, go) {
    if (!meta || meta.pages <= 1) { el.innerHTML = ''; return; }
    el.innerHTML = '<button type="button" class="btn btn-ew-outline" data-p="' + (meta.page - 1) + '"' + (meta.page <= 1 ? ' disabled' : '') + '><i class="bi bi-chevron-left"></i> Prev</button>' +
      '<span>Page ' + meta.page + ' of ' + meta.pages + '</span>' +
      '<button type="button" class="btn btn-ew-outline" data-p="' + (meta.page + 1) + '"' + (meta.page >= meta.pages ? ' disabled' : '') + '>Next <i class="bi bi-chevron-right"></i></button>';
    el.onclick = function (e) {
      const b = e.target.closest('[data-p]');
      if (b && !b.disabled) go(Number(b.dataset.p));
    };
  };

  // options.dialogClass adds Bootstrap sizing classes, e.g. 'modal-lg modal-fullscreen-sm-down'.
  V.modal = function (title, bodyHtml, footerHtml, options) {
    const el = document.createElement('div');
    el.className = 'modal fade v-modal';
    el.tabIndex = -1;
    el.setAttribute('aria-labelledby', 'v-modal-title');
    el.innerHTML = '<div class="modal-dialog modal-dialog-centered modal-dialog-scrollable ' + esc((options && options.dialogClass) || '') + '"><div class="modal-content">' +
      '<div class="modal-header"><h2 class="modal-title" id="v-modal-title">' + esc(title) + '</h2>' +
      '<button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button></div>' +
      '<div class="modal-body">' + bodyHtml + '</div>' +
      (footerHtml ? '<div class="modal-footer">' + footerHtml + '</div>' : '') + '</div></div>';
    document.body.appendChild(el);
    const instance = new bootstrap.Modal(el);
    el.addEventListener('hidden.bs.modal', function () { instance.dispose(); el.remove(); });
    instance.show();
    return { el: el, close: function () { instance.hide(); } };
  };

  V.confirm = function (title, message, confirmLabel) {
    return new Promise(function (resolve) {
      let answered = false;
      const m = V.modal(title, '<p class="mb-0">' + esc(message) + '</p>',
        '<button type="button" class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button>' +
        '<button type="button" class="btn btn-ew" data-confirm>' + esc(confirmLabel || 'Confirm') + '</button>');
      m.el.querySelector('[data-confirm]').addEventListener('click', function () { answered = true; resolve(true); m.close(); });
      m.el.addEventListener('hidden.bs.modal', function () { if (!answered) resolve(false); });
    });
  };

  V.field = function (label, control, hint) {
    return '<div class="v-field"><label class="form-label">' + esc(label) + '</label>' + control +
      (hint ? '<small class="text-muted">' + esc(hint) + '</small>' : '') + '</div>';
  };

  V.options = function (items, value, valueKey, labelKey) {
    return items.map(function (o) {
      const v = o[valueKey || 'value'];
      return '<option value="' + esc(v) + '"' + (String(v) === String(value) ? ' selected' : '') + '>' + esc(o[labelKey || 'label']) + '</option>';
    }).join('');
  };
})();
