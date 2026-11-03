(function () {
  'use strict';

  const root = document.getElementById('prof');
  const body = document.getElementById('p-body');
  const esc = EW.esc;
  const V = EW.v;
  let profile = null;
  let availability = null;

  // The save endpoint replaces the whole profile, so every section save sends the full merged record.
  const PROFILE_KEYS = [
    'description', 'website', 'email', 'contact_number', 'alternate_contact_number', 'contact_person_name',
    'contact_person_designation', 'contact_person_phone', 'contact_person_email', 'address_line1', 'address_line2',
    'landmark', 'city', 'state', 'pincode', 'bank_account_name', 'bank_name', 'bank_account_number', 'bank_ifsc', 'upi_id',
  ];
  const FACILITY_SUGGESTIONS = ['Parking', 'Wheelchair access', 'AC waiting area', 'Home collection', 'Lift', 'Pharmacy', 'Online reports'];
  const SLOT_CHOICES = [10, 15, 20, 30, 45, 60, 90, 120];
  const BLOCK_REASONS = ['Public holiday', 'Maintenance', 'Staff leave', 'Training'];

  const PHONE = 'type="tel" inputmode="numeric" maxlength="10" pattern="[0-9]{10}" data-msg="Enter a 10 digit mobile number."';
  const EMAIL = 'type="email" autocomplete="off" data-msg="Enter a valid email address."';

  // ------------------------------------------------------------------ small helpers
  const filled = function (v) { return Array.isArray(v) ? v.length > 0 : String(v == null ? '' : v).trim() !== ''; };
  const isWebUrl = function (v) { return /^https?:\/\//i.test(String(v)); };
  const none = '<span class="vp-none">Not added</span>';

  function fmtTime(t) {
    if (!t) return '';
    const parts = String(t).split(':');
    const h = Number(parts[0]), m = parts[1] || '00';
    return ((h % 12) || 12) + ':' + m + ' ' + (h >= 12 ? 'PM' : 'AM');
  }

  function localToday() {
    const d = new Date();
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }

  const render = {
    text: function (v) { return esc(v); },
    prose: function (v) { return '<span class="vp-prose">' + esc(v) + '</span>'; },
    mono: function (v) { return '<span class="vp-mono">' + esc(v) + '</span>'; },
    phone: function (v) { return '<a href="tel:' + esc(String(v).replace(/\D/g, '')) + '">' + esc(v) + '</a>'; },
    mail: function (v) { return '<a href="mailto:' + esc(v) + '">' + esc(v) + '</a>'; },
    link: function (v) {
      return isWebUrl(v) ? '<a href="' + esc(v) + '" target="_blank" rel="noopener noreferrer">' + esc(String(v).replace(/^https?:\/\//i, '').replace(/\/$/, '')) + '</a>' : esc(v);
    },
    chips: function (v) { return '<span class="vp-chiplist">' + v.map(function (x) { return '<span class="vp-chip">' + esc(x) + '</span>'; }).join('') + '</span>'; },
    list: function (v) { return esc(v.join(', ')); },
  };

  // ------------------------------------------------------------------ section definitions
  // `required` decides when a section counts as complete. Everything else is optional and only shown.
  const SECTIONS = {
    about: {
      title: 'About your centre', icon: 'bi-info-circle', required: ['description', 'facilities'],
      empty: ['Tell customers about your centre', 'Add a short description and the facilities you offer so customers know what to expect.', 'Add details'],
      rows: [['description', 'Description', 'prose'], ['facilities', 'Facilities', 'chips'], ['website', 'Website', 'link'], ['email', 'Email', 'mail']],
    },
    contact: {
      title: 'Contact', icon: 'bi-telephone', required: ['contact_number', 'contact_person_name', 'contact_person_phone'],
      empty: ['Add your contact details', 'Tell us who to call about bookings and reports.', 'Add contact details'],
      rows: [['contact_number', 'Contact number', 'phone'], ['alternate_contact_number', 'Alternate number', 'phone'],
        ['contact_person_name', 'Contact person', 'text'], ['contact_person_designation', 'Designation', 'text'],
        ['contact_person_phone', 'Person mobile', 'phone'], ['contact_person_email', 'Person email', 'mail']],
    },
    address: {
      title: 'Address', icon: 'bi-geo-alt', required: ['address_line1', 'city', 'state', 'pincode'],
      empty: ['Add your address', 'Customers use this to find you.', 'Add address'],
      rows: [['address_line1', 'Address', 'text'], ['landmark', 'Landmark', 'text'], ['city', 'City', 'text'], ['state', 'State', 'text'], ['pincode', 'Pincode', 'mono']],
    },
    bank: {
      title: 'Bank and payout details', icon: 'bi-bank', required: ['bank_account_name', 'bank_name', 'bank_account_number', 'bank_ifsc'],
      empty: ['Add your bank details', 'We cannot send your payouts until these are added.', 'Add bank details'],
      rows: [['bank_account_name', 'Account holder', 'text'], ['bank_name', 'Bank', 'text'], ['bank_account_masked', 'Account number', 'mono'],
        ['bank_ifsc', 'IFSC', 'mono'], ['upi_id', 'UPI ID', 'text']],
    },
  };
  const LABELS = {
    description: 'Description', facilities: 'Facilities', contact_number: 'Contact number', contact_person_name: 'Contact person',
    contact_person_phone: 'Person mobile', address_line1: 'Address', city: 'City', state: 'State', pincode: 'Pincode',
    bank_account_name: 'Account holder', bank_name: 'Bank', bank_account_number: 'Account number', bank_ifsc: 'IFSC',
  };
  const TRACKED = [['about', 'About your centre'], ['contact', 'Contact'], ['address', 'Address'], ['bank', 'Bank details'], ['hours', 'Working hours']];

  function sectionState(key) {
    if (key === 'hours') return { status: availability.configured ? 'complete' : 'empty', missing: [] };
    const def = SECTIONS[key];
    const missing = def.required.filter(function (k) { return !filled(profile[k]); }).map(function (k) { return LABELS[k]; });
    const anyFilled = def.rows.some(function (r) { return filled(profile[r[0]]); });
    if (!anyFilled) return { status: 'empty', missing: missing };
    return { status: missing.length ? 'partial' : 'complete', missing: missing };
  }

  function statusChip(state) {
    if (state.status === 'complete') return '<span class="vp-status is-ok"><i class="bi bi-check-circle-fill" aria-hidden="true"></i>Complete</span>';
    const text = state.status === 'empty' ? 'Not added' : state.missing.length + ' to add';
    return '<span class="vp-status is-warn"><i class="bi bi-exclamation-circle-fill" aria-hidden="true"></i>' + text + '</span>';
  }

  function cardShell(key, icon, title, statusHtml, actionHtml, inner) {
    return '<section class="vp-card" data-section="' + key + '" aria-labelledby="vp-h-' + key + '">' +
      '<header class="vp-card__head"><span class="vp-card__icon" aria-hidden="true"><i class="bi ' + icon + '"></i></span>' +
      '<div class="vp-card__title"><h2 id="vp-h-' + key + '">' + esc(title) + '</h2>' + (statusHtml || '') + '</div>' + (actionHtml || '') + '</header>' +
      inner + '</section>';
  }

  function editButton(key) {
    return '<button type="button" class="vp-edit" data-edit="' + key + '"><i class="bi bi-pencil" aria-hidden="true"></i><span>Edit</span></button>';
  }

  function emptyBlock(key, icon, text, cta, tone) {
    return '<div class="vp-empty ' + (tone || '') + '"><span class="vp-empty__icon" aria-hidden="true"><i class="bi ' + icon + '"></i></span>' +
      '<div class="vp-empty__text"><strong>' + esc(text[0]) + '</strong><p>' + esc(text[1]) + '</p></div>' +
      '<button type="button" class="btn btn-ew" data-edit="' + key + '"><i class="bi bi-plus-lg me-1" aria-hidden="true"></i>' + esc(cta) + '</button></div>';
  }

  function rowsHtml(key) {
    const def = SECTIONS[key];
    return '<dl class="vp-rows">' + def.rows.map(function (r) {
      let value = profile[r[0]];
      if (key === 'address' && r[0] === 'address_line1') {
        value = [profile.address_line1, profile.address_line2].filter(Boolean).join('\n');
        return '<div class="vp-row"><dt>' + r[1] + '</dt><dd>' + (value ? '<span class="vp-prose">' + esc(value) + '</span>' : none) + '</dd></div>';
      }
      return '<div class="vp-row"><dt>' + r[1] + '</dt><dd>' + (filled(value) ? render[r[2]](value) : none) + '</dd></div>';
    }).join('') + '</dl>';
  }

  function profileCard(key) {
    const def = SECTIONS[key];
    const state = sectionState(key);
    if (state.status === 'empty') {
      return cardShell(key, def.icon, def.title, statusChip(state), '', emptyBlock(key, def.icon, def.empty, def.empty[2], 'is-warn'));
    }
    const note = state.missing.length
      ? '<p class="vp-note"><i class="bi bi-exclamation-circle" aria-hidden="true"></i><span>Still to add: ' + esc(state.missing.join(', ')) + '.</span></p>' : '';
    return cardShell(key, def.icon, def.title, statusChip(state), editButton(key), rowsHtml(key) + note);
  }

  // ------------------------------------------------------------------ working hours card
  function daySignature(d) {
    return d.enabled ? [d.start, d.end, d.break_start, d.break_end, d.slot_minutes, d.capacity].join('|') : 'off';
  }

  function hoursCard() {
    const state = sectionState('hours');
    if (state.status === 'empty') {
      return cardShell('hours', 'bi-clock', 'Working hours', statusChip(state), '',
        emptyBlock('hours', 'bi-clock', ['Set your working hours', 'Customers cannot book you until you add the days and times you are open.', 'Set working hours'], 'Set working hours', 'is-warn'));
    }
    const groups = [];
    availability.days.forEach(function (d, i) {
      const last = groups[groups.length - 1];
      if (last && last.sig === daySignature(d)) { last.to = i; } else { groups.push({ sig: daySignature(d), from: i, to: i, day: d }); }
    });
    const short = function (i) { return availability.days[i].label.slice(0, 3); };
    const list = groups.map(function (g) {
      const range = g.from === g.to ? short(g.from) : short(g.from) + ' \u2013 ' + short(g.to);
      if (!g.day.enabled) return '<div class="vp-hours__row is-closed"><span class="vp-hours__days">' + range + '</span><span class="vp-hours__time">Closed</span></div>';
      const bits = [];
      if (g.day.break_start) bits.push('Break ' + fmtTime(g.day.break_start) + ' \u2013 ' + fmtTime(g.day.break_end));
      bits.push(g.day.slot_minutes + ' min slots', g.day.capacity + (g.day.capacity === 1 ? ' booking' : ' bookings') + ' per slot');
      return '<div class="vp-hours__row"><span class="vp-hours__days">' + range + '</span><span class="vp-hours__time">' + fmtTime(g.day.start) + ' \u2013 ' + fmtTime(g.day.end) + '</span><small>' + esc(bits.join(' \u00b7 ')) + '</small></div>';
    }).join('');
    return cardShell('hours', 'bi-clock', 'Working hours', statusChip(state), editButton('hours'),
      '<div class="vp-hours">' + list + '</div><p class="vp-foot">Customers can only book inside these hours.</p>');
  }

  // ------------------------------------------------------------------ blocked time card
  function blocksCard() {
    const action = '<button type="button" class="btn btn-ew vp-cta" data-block-open><i class="bi bi-calendar-x" aria-hidden="true"></i><span>Block time</span></button>';
    let inner;
    if (!availability.blocks.length) {
      inner = '<div class="vp-empty is-calm"><span class="vp-empty__icon" aria-hidden="true"><i class="bi bi-calendar-check"></i></span>' +
        '<div class="vp-empty__text"><strong>No blocked dates</strong><p>Customers can book on all your working days. Use Block time for holidays, maintenance or staff leave.</p></div></div>';
    } else {
      inner = '<ul class="vp-blocks">' + availability.blocks.map(function (b) {
        const date = new Date(b.date + 'T00:00:00');
        const sub = [b.window, b.reason].filter(Boolean).join(' \u00b7 ');
        return '<li class="vp-block"><span class="vp-block__date"><b>' + date.getDate() + '</b><small>' + esc(date.toLocaleString('en-IN', { month: 'short' })) + '</small></span>' +
          '<div class="vp-block__body"><strong>' + esc(b.label) + '</strong><small>' + esc(sub) + '</small></div>' +
          '<button type="button" class="v-iconbtn is-danger" data-remove="' + b.id + '" data-label="' + esc(b.label) + '" aria-label="Remove block for ' + esc(b.label) + '"><i class="bi bi-trash" aria-hidden="true"></i></button></li>';
      }).join('') + '</ul>';
    }
    return cardShell('blocks', 'bi-calendar-x', 'Holidays and blocked time', '', action, inner);
  }

  function businessCard() {
    const r = function (l, v, kind) { return '<div class="vp-row"><dt>' + l + '</dt><dd>' + (filled(v) ? render[kind || 'text'](v) : none) + '</dd></div>'; };
    return cardShell('business', 'bi-shield-lock', 'Business details',
      '<span class="vp-status is-lock"><i class="bi bi-lock-fill" aria-hidden="true"></i>Managed by E-Wellness</span>', '',
      '<dl class="vp-rows">' + r('Partner code', profile.code, 'mono') + r('Type', profile.category) + r('Services', profile.service_categories, 'list') +
      r('GST number', profile.gst_number, 'mono') + r('PAN', profile.pan_number, 'mono') + r('Registration', profile.registration_number) +
      r('Accreditations', profile.accreditations) + r('Login mobile', profile.login_mobile, 'mono') + '</dl>' +
      '<p class="vp-foot">These cannot be edited here. Contact E-Wellness support to change them.</p>');
  }

  function summaryHtml() {
    const states = TRACKED.map(function (t) { return { key: t[0], label: t[1], state: sectionState(t[0]) }; });
    const todo = states.filter(function (s) { return s.state.status !== 'complete'; });
    const done = states.length - todo.length;
    const pct = Math.round((done / states.length) * 100);
    if (!todo.length) {
      return '<section class="vp-summary is-done" id="vp-summary"><i class="bi bi-patch-check-fill" aria-hidden="true"></i><div><h2>Your profile is complete</h2><p>Customers can find and book you, and payouts can reach you.</p></div></section>';
    }
    return '<section class="vp-summary" id="vp-summary" aria-labelledby="vp-summary-h"><div class="vp-summary__top"><div><h2 id="vp-summary-h">Finish setting up your profile</h2>' +
      '<p>' + done + ' of ' + states.length + ' sections done. Complete the rest so customers can book you and payouts reach you.</p></div><b class="vp-summary__pct">' + pct + '%</b></div>' +
      '<div class="vp-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + pct + '" aria-label="Profile completion"><span style="width:' + pct + '%"></span></div>' +
      '<div class="vp-todo">' + todo.map(function (s) {
        return '<button type="button" class="vp-todo__item" data-edit="' + s.key + '"><span>' + esc(s.label) + '</span><i class="bi bi-arrow-right" aria-hidden="true"></i></button>';
      }).join('') + '</div></section>';
  }

  const CARDS = { about: profileCard, contact: profileCard, address: profileCard, bank: profileCard, hours: hoursCard, blocks: blocksCard };
  const buildCard = function (key) { return CARDS[key](key); };

  function renderAll() {
    document.getElementById('p-title').textContent = profile.name;
    document.getElementById('p-sub').textContent = profile.category + ' \u00b7 ' + profile.code;
    document.getElementById('p-status').innerHTML = V.badge(profile.approval_label, profile.approval_status);
    body.innerHTML = summaryHtml() + '<div class="vp-grid"><div class="vp-col">' +
      ['about', 'contact', 'address', 'bank'].map(buildCard).join('') + '</div><div class="vp-col">' +
      hoursCard() + blocksCard() + businessCard() +
      '<form method="post" action="' + esc(root.dataset.logout) + '" class="vp-logout" data-logout-form><input type="hidden" name="csrfmiddlewaretoken" value="' + esc(root.querySelector('[name=csrfmiddlewaretoken]').value) + '">' +
      '<button type="submit" class="btn btn-ew-danger w-100"><i class="bi bi-box-arrow-right me-1" aria-hidden="true"></i>Log out</button></form></div></div>';
  }

  function refresh(key) {
    const old = body.querySelector('[data-section="' + key + '"]');
    if (old) old.outerHTML = buildCard(key);
    const summary = document.getElementById('vp-summary');
    if (summary) summary.outerHTML = summaryHtml();
  }

  function focusSection(key) {
    const target = body.querySelector('[data-section="' + key + '"] .vp-card__head button, [data-section="' + key + '"] .vp-empty .btn');
    if (target) target.focus();
  }

  // ------------------------------------------------------------------ form + modal toolkit
  function field(name, label, value, o) {
    const opts = o || {};
    const id = 'vp-f-' + name;
    const attrs = (opts.required ? ' required data-required="' + esc(opts.requiredMsg || 'This field is required.') + '"' : '') + ' ' + (opts.attrs || '');
    const control = opts.textarea
      ? '<textarea id="' + id + '" name="' + name + '" class="v-input" rows="' + (opts.rows || 4) + '"' + attrs + '>' + esc(value || '') + '</textarea>'
      : '<input id="' + id + '" name="' + name + '" class="v-input" value="' + esc(value || '') + '"' + attrs + '>';
    return '<div class="v-field"><label class="form-label" for="' + id + '">' + esc(label) +
      (opts.required ? '<span class="vp-req" aria-hidden="true"> *</span>' : '') + (opts.optional ? ' <span class="vp-opt">optional</span>' : '') + '</label>' +
      control + (opts.hint ? '<small class="vp-hint">' + esc(opts.hint) + '</small>' : '') + '<small class="vp-err" id="vp-e-' + name + '" hidden></small></div>';
  }

  function setFieldError(el, message) {
    const wrap = el.closest('.v-field');
    const err = wrap && wrap.querySelector('.vp-err');
    if (!err) return;
    err.textContent = message;
    err.hidden = false;
    el.setAttribute('aria-invalid', 'true');
    el.setAttribute('aria-describedby', err.id);
  }

  function clearFieldError(el) {
    const wrap = el.closest('.v-field');
    const err = wrap && wrap.querySelector('.vp-err');
    if (err) err.hidden = true;
    el.removeAttribute('aria-invalid');
    el.removeAttribute('aria-describedby');
  }

  function messageFor(el) {
    const v = el.validity;
    if (v.valueMissing) return el.dataset.required || 'This field is required.';
    if (v.typeMismatch) return el.dataset.msg || (el.type === 'url' ? 'Enter a web address starting with https://' : 'Enter a valid value.');
    if (v.patternMismatch) return el.dataset.msg || 'Check this value.';
    if (v.rangeUnderflow && el.type === 'date') return 'Choose today or a future date.';
    return el.validationMessage || 'Check this value.';
  }

  function validateFields(form) {
    let first = null;
    Array.prototype.forEach.call(form.querySelectorAll('input[name], textarea[name], select[name]'), function (el) {
      clearFieldError(el);
      if (el.disabled || el.type === 'hidden' || el.checkValidity()) return;
      setFieldError(el, messageFor(el));
      if (!first) first = el;
    });
    if (first) first.focus();
    return !first;
  }

  function showFormError(m, message, focusEl, fixSection) {
    const box = m.el.querySelector('.vp-formerr');
    const text = box.querySelector('span');
    text.textContent = message;
    if (fixSection) {
      text.insertAdjacentHTML('beforeend', ' <button type="button" class="vp-link vp-link--inline" data-fix="' + esc(fixSection) + '">Open ' + esc(SECTION_NAMES[fixSection]) + '</button>');
    }
    box.hidden = false;
    box.scrollIntoView({ block: 'nearest' });
    if (focusEl) focusEl.focus();
  }

  /** opts: {title, html, cta, dialogClass, focus, onOpen(form, m), check(form, m) -> true|{message, el}, save(form) -> promise, done(data), section} */
  function formModal(opts) {
    const m = V.modal(opts.title,
      '<form id="vp-form" novalidate><div class="vp-formerr" role="alert" hidden><i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i><span></span></div>' + opts.html + '</form>',
      '<button type="button" class="btn btn-ew-outline" data-bs-dismiss="modal">Cancel</button>' +
      '<button type="submit" form="vp-form" class="btn btn-ew" id="vp-submit">' + esc(opts.cta || 'Save changes') + '</button>',
      { dialogClass: opts.dialogClass || 'modal-lg modal-fullscreen-sm-down' });
    const form = m.el.querySelector('#vp-form');
    form.addEventListener('input', function (e) { clearFieldError(e.target); m.el.querySelector('.vp-formerr').hidden = true; });
    form.addEventListener('submit', async function (e) {
      e.preventDefault();
      m.el.querySelector('.vp-formerr').hidden = true;
      if (!validateFields(form)) return;
      const verdict = opts.check ? opts.check(form, m) : true;
      if (verdict !== true) { showFormError(m, verdict.message, verdict.el); return; }
      const button = m.el.querySelector('#vp-submit');
      EW.setBusy(button, true, 'Saving');
      const res = await opts.save(form, m);
      EW.setBusy(button, false);
      if (!res.success) { showFormError(m, res.error || 'Could not save. Please check the details and try again.', null, res.fixSection); return; }
      opts.done(res.data);
      m.close();
    });
    m.el.addEventListener('click', function (e) {
      const fix = e.target.closest('[data-fix]');
      if (!fix) return;
      m.el.addEventListener('hidden.bs.modal', function () { EDITORS[fix.dataset.fix](); }, { once: true });
      m.close();
    });
    m.el.addEventListener('shown.bs.modal', function () {
      const target = opts.focus ? m.el.querySelector(opts.focus) : form.querySelector('input:not([type=hidden]), textarea, select');
      if (target) target.focus();
    });
    m.el.addEventListener('hidden.bs.modal', function () { if (opts.section) focusSection(opts.section); });
    if (opts.onOpen) opts.onOpen(form, m);
    return m;
  }

  function mergedPayload(partial) {
    const payload = {};
    PROFILE_KEYS.forEach(function (k) { payload[k] = profile[k] == null ? '' : profile[k]; });
    payload.facilities = (profile.facilities || []).slice();
    return Object.assign(payload, partial);
  }

  // The server validates the whole profile on every save. These mirror its rules so a bad value in a different
  // section (for example an old landline saved as the alternate number) is explained instead of blocking silently.
  const RULES = [
    ['contact_number', 'contact', 'Contact number', /^[0-9]{10}$/, 'Enter a 10 digit mobile number.', true],
    ['alternate_contact_number', 'contact', 'Alternate number', /^[0-9]{10}$/, 'Enter a 10 digit mobile number.'],
    ['contact_person_phone', 'contact', 'Person mobile', /^[0-9]{10}$/, 'Enter a 10 digit mobile number.'],
    ['contact_person_email', 'contact', 'Person email', /^[^\s@]+@[^\s@]+\.[^\s@]+$/, 'Enter a valid email address.'],
    ['email', 'about', 'Email', /^[^\s@]+@[^\s@]+\.[^\s@]+$/, 'Enter a valid email address.'],
    ['website', 'about', 'Website', /^https?:\/\/\S+$/i, 'Enter a web address starting with https://'],
    ['address_line1', 'address', 'Address', /\S/, 'Enter your street address.', true],
    ['city', 'address', 'City', /\S/, 'Enter your city.', true],
    ['pincode', 'address', 'Pincode', /^[0-9]{6}$/, 'Enter a 6 digit pincode.', true],
    ['bank_account_number', 'bank', 'Account number', /^[0-9]{6,30}$/, 'Enter digits only, 6 to 30 numbers.'],
    ['bank_ifsc', 'bank', 'IFSC', /^[A-Za-z]{4}0[A-Za-z0-9]{6}$/, 'Enter a valid IFSC, for example HDFC0001234.'],
  ];
  const SECTION_NAMES = { about: 'About', contact: 'Contact', address: 'Address', bank: 'Bank details' };

  function problemOutside(section, payload) {
    for (let i = 0; i < RULES.length; i += 1) {
      const r = RULES[i], value = String(payload[r[0]] == null ? '' : payload[r[0]]).trim();
      if (r[1] === section || (!value && !r[5])) continue;
      if (!r[3].test(value)) return { section: r[1], label: r[2], message: r[4] };
    }
    return null;
  }

  function saveProfile(section, partial) {
    const payload = mergedPayload(partial);
    const issue = problemOutside(section, payload);
    if (issue) {
      return Promise.resolve({ success: false, fixSection: issue.section,
        error: 'Your ' + SECTION_NAMES[issue.section] + ' section needs a fix first. ' + issue.label + ': ' + issue.message });
    }
    return EW.api(root.dataset.save, { method: 'POST', data: payload });
  }

  function collect(form, names) {
    const out = {};
    names.forEach(function (n) { out[n] = form.elements[n].value.trim(); });
    return out;
  }

  function profileModal(key, title, toast, html, names, extras) {
    const x = extras || {};
    formModal({
      title: title, html: html, section: key, onOpen: x.onOpen, check: x.check,
      save: function (form) { return saveProfile(key, Object.assign(collect(form, names), x.collect ? x.collect(form) : {})); },
      done: function (data) { profile = data; refresh(key); EW.toast(toast); },
    });
  }

  document.addEventListener('input', function (e) {
    if (!e.target.matches || !e.target.matches('.v-modal input[inputmode="numeric"]:not([type=number])')) return;
    const digits = e.target.value.replace(/\D/g, '');
    if (digits !== e.target.value) e.target.value = digits;
  });

  // ------------------------------------------------------------------ edit modals
  function editAbout() {
    let facilities = (profile.facilities || []).slice();
    const html =
      field('description', 'Description', profile.description, { textarea: true, rows: 5, attrs: 'maxlength="3000"', hint: 'Shown to customers on your page.' }) +
      '<div class="vp-count"><span id="vp-desc-n">' + String(profile.description || '').length + '</span> / 3000</div>' +
      '<div class="v-grid-2">' + field('website', 'Website', profile.website, { optional: true, attrs: 'type="url" inputmode="url" placeholder="https://" data-msg="Enter a web address starting with https://"' }) +
      field('email', 'Email', profile.email, { optional: true, attrs: EMAIL }) + '</div>' +
      '<div class="v-field"><label class="form-label" for="vp-fac-input">Facilities</label><div class="vp-chiplist vp-chiplist--edit" id="vp-fac-chips" aria-live="polite"></div>' +
      '<div class="vp-add"><input id="vp-fac-input" class="v-input" maxlength="80" placeholder="Add a facility" autocomplete="off"><button type="button" class="btn btn-ew-outline" id="vp-fac-add">Add</button></div>' +
      '<small class="vp-hint">Tap a suggestion or type your own and press Add.</small><div class="vp-suggest" id="vp-fac-suggest"></div></div>';
    profileModal('about', 'Edit about your centre', 'About details saved.', html, ['description', 'website', 'email'], {
      collect: function () { return { facilities: facilities }; },
      onOpen: function (form, m) {
        const chips = m.el.querySelector('#vp-fac-chips'), suggest = m.el.querySelector('#vp-fac-suggest'), input = m.el.querySelector('#vp-fac-input');
        const draw = function () {
          chips.innerHTML = facilities.length ? facilities.map(function (f, i) {
            return '<span class="vp-chip">' + esc(f) + '<button type="button" data-fac-remove="' + i + '" aria-label="Remove ' + esc(f) + '"><i class="bi bi-x" aria-hidden="true"></i></button></span>';
          }).join('') : '<span class="vp-none">No facilities added yet</span>';
          suggest.innerHTML = FACILITY_SUGGESTIONS.filter(function (s) { return facilities.indexOf(s) < 0; }).map(function (s) {
            return '<button type="button" class="vp-suggest__item" data-fac-add="' + esc(s) + '"><i class="bi bi-plus" aria-hidden="true"></i>' + esc(s) + '</button>';
          }).join('');
        };
        const add = function (value) {
          const v = String(value).trim();
          if (!v) return;
          if (facilities.length >= 40) { showFormError(m, 'You can add up to 40 facilities.'); return; }
          if (!facilities.some(function (f) { return f.toLowerCase() === v.toLowerCase(); })) facilities.push(v);
          input.value = '';
          draw();
        };
        draw();
        m.el.querySelector('#vp-fac-add').addEventListener('click', function () { add(input.value); input.focus(); });
        input.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); add(input.value); } });
        m.el.addEventListener('click', function (e) {
          const rm = e.target.closest('[data-fac-remove]'), sg = e.target.closest('[data-fac-add]');
          if (rm) { facilities.splice(Number(rm.dataset.facRemove), 1); draw(); }
          if (sg) add(sg.dataset.facAdd);
        });
        form.elements.description.addEventListener('input', function () { m.el.querySelector('#vp-desc-n').textContent = form.elements.description.value.length; });
      },
    });
  }

  function editContact() {
    const html = '<div class="v-grid-2">' +
      field('contact_number', 'Contact number', profile.contact_number, { required: true, requiredMsg: 'Enter your contact number.', attrs: PHONE + ' autocomplete="tel-national"' }) +
      field('alternate_contact_number', 'Alternate number', profile.alternate_contact_number, { optional: true, attrs: PHONE }) +
      field('contact_person_name', 'Contact person', profile.contact_person_name, { attrs: 'maxlength="150" autocomplete="off"' }) +
      field('contact_person_designation', 'Designation', profile.contact_person_designation, { optional: true, attrs: 'maxlength="100" placeholder="e.g. Manager"' }) +
      field('contact_person_phone', 'Person mobile', profile.contact_person_phone, { attrs: PHONE }) +
      field('contact_person_email', 'Person email', profile.contact_person_email, { optional: true, attrs: EMAIL }) + '</div>';
    profileModal('contact', 'Edit contact details', 'Contact details saved.', html,
      ['contact_number', 'alternate_contact_number', 'contact_person_name', 'contact_person_designation', 'contact_person_phone', 'contact_person_email']);
  }

  function editAddress() {
    const html =
      field('address_line1', 'Address line 1', profile.address_line1, { required: true, requiredMsg: 'Enter your street address.', attrs: 'maxlength="255" autocomplete="off"' }) +
      field('address_line2', 'Address line 2', profile.address_line2, { optional: true, attrs: 'maxlength="255"' }) +
      '<div class="v-grid-2">' + field('landmark', 'Landmark', profile.landmark, { optional: true, attrs: 'maxlength="150"' }) +
      field('city', 'City', profile.city, { required: true, requiredMsg: 'Enter your city.', attrs: 'maxlength="100"' }) +
      field('state', 'State', profile.state, { attrs: 'maxlength="100"' }) +
      field('pincode', 'Pincode', profile.pincode, { required: true, requiredMsg: 'Enter your pincode.', attrs: 'inputmode="numeric" maxlength="6" pattern="[0-9]{6}" data-msg="Enter a 6 digit pincode."' }) + '</div>';
    profileModal('address', 'Edit address', 'Address saved.', html, ['address_line1', 'address_line2', 'landmark', 'city', 'state', 'pincode']);
  }

  function editBank() {
    const html = '<div class="vp-callout"><i class="bi bi-info-circle" aria-hidden="true"></i><span>Payouts are sent to this account. Check the account number and IFSC carefully.</span></div>' +
      '<div class="v-grid-2">' + field('bank_account_name', 'Account holder', profile.bank_account_name, { attrs: 'maxlength="150" autocomplete="off"' }) +
      field('bank_name', 'Bank name', profile.bank_name, { attrs: 'maxlength="150" autocomplete="off"' }) +
      field('bank_account_number', 'Account number', profile.bank_account_number, { attrs: 'inputmode="numeric" pattern="[0-9]{6,30}" maxlength="30" autocomplete="off" data-msg="Enter digits only, 6 to 30 numbers."' }) +
      field('bank_ifsc', 'IFSC', profile.bank_ifsc, { attrs: 'maxlength="11" autocapitalize="characters" autocomplete="off" style="text-transform:uppercase" pattern="[A-Za-z]{4}0[A-Za-z0-9]{6}" data-msg="Enter a valid IFSC, for example HDFC0001234."' }) +
      field('upi_id', 'UPI ID', profile.upi_id, { optional: true, attrs: 'maxlength="100" placeholder="name@bank" autocomplete="off"' }) + '</div>';
    profileModal('bank', 'Edit bank details', 'Bank details saved.', html,
      ['bank_account_name', 'bank_name', 'bank_account_number', 'bank_ifsc', 'upi_id'], {
        collect: function (form) { return { bank_ifsc: form.elements.bank_ifsc.value.trim().toUpperCase() }; },
        check: function (form) {
          const core = ['bank_account_name', 'bank_name', 'bank_account_number', 'bank_ifsc'].map(function (n) { return form.elements[n]; });
          const some = core.some(function (el) { return el.value.trim(); });
          const empty = core.filter(function (el) { return !el.value.trim(); });
          if (some && empty.length) {
            empty.forEach(function (el) { setFieldError(el, 'Fill all four bank details, or leave them all empty.'); });
            return { message: 'Add the account holder, bank, account number and IFSC together.', el: empty[0] };
          }
          return true;
        },
      });
  }

  // ------------------------------------------------------------------ working hours modal (accordion)
  function daySummary(d) {
    if (!d.enabled) return 'Closed';
    if (!d.start || !d.end) return 'Set opening and closing time';
    return fmtTime(d.start) + ' \u2013 ' + fmtTime(d.end) + (d.break_start && d.break_end ? ' \u00b7 Break ' + fmtTime(d.break_start) + ' \u2013 ' + fmtTime(d.break_end) : '');
  }

  function dayItem(d, i) {
    const choices = SLOT_CHOICES.indexOf(d.slot_minutes) < 0 ? SLOT_CHOICES.concat(d.slot_minutes).sort(function (a, b) { return a - b; }) : SLOT_CHOICES;
    const time = function (f, label, hint) {
      return '<label class="vp-time"><span>' + label + '</span><input type="time" data-f="' + f + '" value="' + esc(d[f] || '') + '"' + (hint ? ' aria-describedby="vp-day-hint-' + i + '"' : '') + '></label>';
    };
    return '<div class="vp-day' + (d.enabled ? '' : ' is-off') + '" data-day="' + i + '">' +
      '<div class="vp-day__bar"><button type="button" class="vp-day__toggle" id="vp-day-btn-' + i + '" aria-expanded="false" aria-controls="vp-day-panel-' + i + '">' +
      '<span class="vp-day__name">' + esc(d.label) + '</span><span class="vp-day__sum" data-sum>' + esc(daySummary(d)) + '</span><i class="bi bi-chevron-down vp-day__chev" aria-hidden="true"></i></button>' +
      '<label class="v-switch"><input type="checkbox" data-f="enabled"' + (d.enabled ? ' checked' : '') + ' aria-label="Open on ' + esc(d.label) + '"><span></span></label></div>' +
      '<div class="vp-day__panel" id="vp-day-panel-' + i + '" role="region" aria-labelledby="vp-day-btn-' + i + '" hidden>' +
      '<div class="vp-day__grid">' + time('start', 'Opens') + time('end', 'Closes') + time('break_start', 'Break starts', true) + time('break_end', 'Break ends') +
      '<label class="vp-time"><span>Slot length</span><select data-f="slot_minutes">' + choices.map(function (c) {
        return '<option value="' + c + '"' + (c === d.slot_minutes ? ' selected' : '') + '>' + c + ' minutes</option>';
      }).join('') + '</select></label>' +
      '<label class="vp-time"><span>Bookings per slot</span><input type="number" inputmode="numeric" min="1" max="50" data-f="capacity" value="' + d.capacity + '"></label></div>' +
      '<p class="vp-hint" id="vp-day-hint-' + i + '">Leave the break empty if you do not close for a break.</p>' +
      '<div class="vp-day__actions"><button type="button" class="vp-link" data-no-break><i class="bi bi-x-circle" aria-hidden="true"></i>No break</button>' +
      '<button type="button" class="vp-link" data-copy-day><i class="bi bi-copy" aria-hidden="true"></i>Copy to all open days</button></div></div></div>';
  }

  function editHours() {
    const draft = availability.days.map(function (d) { return Object.assign({}, d); });
    formModal({
      title: 'Working hours', cta: 'Save working hours', section: 'hours', focus: '.vp-day__toggle',
      html: '<p class="vp-hint mt-0">Switch a day on or off, and tap a day to change its hours. Customers can only book inside these hours.</p><div class="vp-acc" id="vp-acc">' + draft.map(dayItem).join('') + '</div>',
      onOpen: function (form, m) {
        const acc = m.el.querySelector('#vp-acc');
        const item = function (i) { return acc.querySelector('[data-day="' + i + '"]'); };
        const setOpen = function (i, open) {
          const el = item(i), btn = el.querySelector('.vp-day__toggle');
          el.classList.toggle('is-open', open);
          btn.setAttribute('aria-expanded', String(open));
          el.querySelector('.vp-day__panel').hidden = !open;
        };
        const closeOthers = function (keep) { draft.forEach(function (_, i) { if (i !== keep) setOpen(i, false); }); };
        const refreshSummary = function (i) { item(i).querySelector('[data-sum]').textContent = daySummary(draft[i]); };
        const FIELDS = ['start', 'end', 'break_start', 'break_end'];

        acc.addEventListener('click', function (e) {
          const toggle = e.target.closest('.vp-day__toggle');
          const copy = e.target.closest('[data-copy-day]');
          const noBreak = e.target.closest('[data-no-break]');
          if (toggle) {
            const i = Number(toggle.closest('.vp-day').dataset.day);
            const willOpen = toggle.getAttribute('aria-expanded') !== 'true';
            closeOthers(i);
            setOpen(i, willOpen);
            if (willOpen && !draft[i].enabled) { draft[i].enabled = true; item(i).classList.remove('is-off'); item(i).querySelector('[data-f=enabled]').checked = true; refreshSummary(i); }
          }
          if (noBreak) {
            const i = Number(noBreak.closest('.vp-day').dataset.day);
            draft[i].break_start = draft[i].break_end = '';
            item(i).querySelector('[data-f=break_start]').value = item(i).querySelector('[data-f=break_end]').value = '';
            refreshSummary(i);
          }
          if (copy) {
            const src = draft[Number(copy.closest('.vp-day').dataset.day)];
            let n = 0;
            draft.forEach(function (d, i) {
              if (!d.enabled || d === src) return;
              FIELDS.concat(['slot_minutes', 'capacity']).forEach(function (f) { d[f] = src[f]; item(i).querySelector('[data-f=' + f + ']').value = src[f]; });
              refreshSummary(i);
              n += 1;
            });
            EW.toast(n ? 'Copied to ' + n + ' other open ' + (n === 1 ? 'day.' : 'days.') : 'No other open days to copy to.');
          }
        });
        acc.addEventListener('change', function (e) {
          const f = e.target.dataset.f;
          if (!f) return;
          const i = Number(e.target.closest('.vp-day').dataset.day);
          if (f === 'enabled') {
            draft[i].enabled = e.target.checked;
            item(i).classList.toggle('is-off', !e.target.checked);
            closeOthers(i);
            setOpen(i, e.target.checked);
          } else if (f === 'slot_minutes' || f === 'capacity') {
            draft[i][f] = Number(e.target.value);
          } else {
            draft[i][f] = e.target.value;
          }
          refreshSummary(i);
        });
        acc.addEventListener('input', function (e) {
          const f = e.target.dataset.f;
          if (!f || f === 'enabled') return;
          const i = Number(e.target.closest('.vp-day').dataset.day);
          draft[i][f] = f === 'slot_minutes' || f === 'capacity' ? Number(e.target.value) : e.target.value;
          refreshSummary(i);
        });
        m.hoursCheck = function () {
          const open = draft.filter(function (d) { return d.enabled; });
          if (!open.length) return { message: 'Keep at least one working day switched on.' };
          for (let n = 0; n < open.length; n += 1) {
            const d = open[n], i = draft.indexOf(d), at = function (f) { return item(i).querySelector('[data-f=' + f + ']'); };
            const fail = function (message, f) { closeOthers(i); setOpen(i, true); return { message: d.label + ': ' + message, el: at(f) }; };
            if (!d.start || !d.end) return fail('set the opening and closing time.', d.start ? 'end' : 'start');
            if (d.end <= d.start) return fail('closing time must be after opening time.', 'end');
            if (Boolean(d.break_start) !== Boolean(d.break_end)) return fail('set both break times, or leave both empty.', d.break_start ? 'break_end' : 'break_start');
            if (d.break_start && (d.break_end <= d.break_start || d.break_start < d.start || d.break_end > d.end)) return fail('the break must sit inside working hours.', 'break_start');
            if (!(d.capacity >= 1 && d.capacity <= 50)) return fail('bookings per slot must be between 1 and 50.', 'capacity');
          }
          return true;
        };
        m.hoursPayload = function () {
          return draft.map(function (d) {
            return { weekday: d.weekday, enabled: d.enabled, start: d.start || null, end: d.end || null, break_start: d.break_start || null, break_end: d.break_end || null,
              slot_minutes: d.slot_minutes || 30, capacity: d.capacity || 1 };
          });
        };
      },
      check: function (form, m) { return m.hoursCheck(); },
      save: function (form, m) { return EW.api(root.dataset.saveAvail, { method: 'POST', data: { days: m.hoursPayload() } }); },
      done: function (data) { availability = data; refresh('hours'); EW.toast('Working hours saved.'); },
    });
  }

  // ------------------------------------------------------------------ block time modal
  function openBlock() {
    const html =
      '<p class="vp-hint mt-0">Customers will not be able to book the time you block.</p>' +
      field('date', 'Date', '', { required: true, requiredMsg: 'Choose the date to block.', attrs: 'type="date" min="' + localToday() + '"' }) +
      '<fieldset class="v-field vp-seg"><legend class="form-label">What to block</legend><div class="vp-seg__row">' +
      '<label class="vp-seg__opt"><input type="radio" name="scope" value="whole" checked><span><i class="bi bi-calendar-x" aria-hidden="true"></i>Whole day</span></label>' +
      '<label class="vp-seg__opt"><input type="radio" name="scope" value="hours"><span><i class="bi bi-clock" aria-hidden="true"></i>Specific hours</span></label></div></fieldset>' +
      '<div class="v-grid-2 vp-times" id="vp-times" hidden>' + field('start_time', 'From', '', { attrs: 'type="time"' }) + field('end_time', 'To', '', { attrs: 'type="time"' }) + '</div>' +
      field('reason', 'Reason', '', { optional: true, attrs: 'maxlength="200" placeholder="e.g. Maintenance" autocomplete="off"' }) +
      '<div class="vp-suggest">' + BLOCK_REASONS.map(function (r) { return '<button type="button" class="vp-suggest__item" data-reason="' + esc(r) + '">' + esc(r) + '</button>'; }).join('') + '</div>';
    formModal({
      title: 'Block time', cta: 'Block this time', html: html, section: 'blocks', dialogClass: 'modal-fullscreen-sm-down',
      onOpen: function (form, m) {
        const times = m.el.querySelector('#vp-times');
        form.addEventListener('change', function (e) {
          if (e.target.name === 'scope') times.hidden = e.target.value !== 'hours';
        });
        m.el.addEventListener('click', function (e) {
          const chip = e.target.closest('[data-reason]');
          if (chip) { form.elements.reason.value = chip.dataset.reason; form.elements.reason.focus(); }
        });
      },
      check: function (form) {
        if (form.elements.scope.value !== 'hours') return true;
        const from = form.elements.start_time, to = form.elements.end_time;
        if (!from.value || !to.value) { return { message: 'Give both a start and an end time, or choose Whole day.', el: from.value ? to : from }; }
        if (to.value <= from.value) return { message: 'The end time must be after the start time.', el: to };
        return true;
      },
      save: function (form) {
        const hours = form.elements.scope.value === 'hours';
        return EW.api(root.dataset.addBlock, { method: 'POST', data: {
          date: form.elements.date.value, reason: form.elements.reason.value.trim(),
          start_time: hours ? form.elements.start_time.value : null, end_time: hours ? form.elements.end_time.value : null } });
      },
      done: function (data) { availability = data; refresh('blocks'); EW.toast('Time blocked.'); },
    });
  }

  // ------------------------------------------------------------------ events
  const EDITORS = { about: editAbout, contact: editContact, address: editAddress, bank: editBank, hours: editHours };

  body.addEventListener('click', async function (e) {
    const edit = e.target.closest('[data-edit]');
    if (edit) { EDITORS[edit.dataset.edit](); return; }
    if (e.target.closest('[data-block-open]')) { openBlock(); return; }
    if (e.target.closest('[data-retry]')) { load(); return; }
    const rm = e.target.closest('[data-remove]');
    if (rm) {
      const ok = await V.confirm('Remove this block?', rm.dataset.label + ' will open for bookings again.', 'Remove block');
      if (!ok) return;
      rm.disabled = true;
      const res = await EW.api(root.dataset.removeBlock, { method: 'POST', data: { block_id: Number(rm.dataset.remove) } });
      if (!res.success) { rm.disabled = false; EW.toast(res.error || 'Could not remove the block.'); return; }
      availability = res.data;
      refresh('blocks');
      EW.toast('Block removed.');
      focusSection('blocks');
    }
  });

  function load() {
    body.innerHTML = '<div class="skeleton vp-skel"></div><div class="skeleton vp-skel"></div><div class="skeleton vp-skel"></div>';
    Promise.all([EW.api(root.dataset.me), EW.api(root.dataset.avail)]).then(function (r) {
      if (!r[0].success || !r[1].success) {
        body.innerHTML = V.error(r[0].error || r[1].error) + '<button type="button" class="btn btn-ew-outline w-100 mt-3" data-retry>Try again</button>';
        return;
      }
      profile = r[0].data;
      availability = r[1].data;
      renderAll();
    });
  }

  load();
})();
