(function () {
  'use strict';
  const root = document.getElementById('prof');
  const body = document.getElementById('p-body');
  const esc = EW.esc;
  const V = EW.v;
  let profile = null, availability = null;

  const input = function (name, label, value, attrs) {
    return V.field(label, '<input name="' + name + '" class="v-input" value="' + esc(value || '') + '" ' + (attrs || '') + '>');
  };
  const panel = function (title, inner, hint) {
    return '<section class="account-card mb-3"><h2 class="h6 fw-bold mb-1">' + title + '</h2>' +
      (hint ? '<p class="v-help mt-0 mb-3">' + esc(hint) + '</p>' : '<div class="mb-3"></div>') + inner + '</section>';
  };

  function infoPanel(p) {
    const r = function (l, v) { return '<div class="v-row"><span>' + l + '</span><b>' + esc(v || '-') + '</b></div>'; };
    return panel('Business details',
      '<div class="v-rows">' + r('Partner code', p.code) + r('Type', p.category) + r('Services', p.service_categories.join(', ')) +
      r('GST number', p.gst_number) + r('PAN', p.pan_number) + r('Registration', p.registration_number) +
      r('Accreditations', p.accreditations) + r('Login mobile', p.login_mobile) + '</div>',
      'These are managed by the E-Wellness team. Contact support to change them.');
  }

  function profileForm(p) {
    return '<form id="profile-form" novalidate>' +
      panel('About your centre',
        V.field('Description', '<textarea name="description" class="v-input" rows="3" maxlength="3000">' + esc(p.description) + '</textarea>') +
        '<div class="v-grid-2">' + input('website', 'Website', p.website, 'type="url" placeholder="https://"') + input('email', 'Email', p.email, 'type="email"') + '</div>' +
        V.field('Facilities (comma separated)', '<input name="facilities" class="v-input" value="' + esc(p.facilities.join(', ')) + '" placeholder="Parking, Wheelchair access, AC waiting area">')) +
      panel('Contact',
        '<div class="v-grid-2">' + input('contact_number', 'Contact number', p.contact_number, 'inputmode="numeric" maxlength="10"') +
        input('alternate_contact_number', 'Alternate number', p.alternate_contact_number, 'inputmode="numeric" maxlength="10"') +
        input('contact_person_name', 'Contact person', p.contact_person_name) + input('contact_person_designation', 'Designation', p.contact_person_designation) +
        input('contact_person_phone', 'Contact person mobile', p.contact_person_phone, 'inputmode="numeric" maxlength="10"') +
        input('contact_person_email', 'Contact person email', p.contact_person_email, 'type="email"') + '</div>') +
      panel('Address',
        input('address_line1', 'Address line 1', p.address_line1) + input('address_line2', 'Address line 2', p.address_line2) +
        '<div class="v-grid-2">' + input('landmark', 'Landmark', p.landmark) + input('city', 'City', p.city) +
        input('state', 'State', p.state) + input('pincode', 'Pincode', p.pincode, 'inputmode="numeric" maxlength="6"') + '</div>') +
      panel('Bank and payout details',
        '<div class="v-grid-2">' + input('bank_account_name', 'Account holder', p.bank_account_name) + input('bank_name', 'Bank name', p.bank_name) +
        input('bank_account_number', 'Account number', p.bank_account_number, 'inputmode="numeric" autocomplete="off"') + input('bank_ifsc', 'IFSC', p.bank_ifsc, 'maxlength="11" style="text-transform:uppercase"') +
        input('upi_id', 'UPI ID', p.upi_id) + '</div>', 'Payouts are sent to these details.') +
      '<button type="submit" class="btn btn-ew w-100 mb-4" id="profile-save">Save profile</button></form>';
  }

  function availabilityPanel(a) {
    const days = a.days.map(function (d) {
      return '<div class="v-day' + (d.enabled ? '' : ' is-off') + '" data-day="' + d.weekday + '">' +
        '<div class="v-day__head"><span>' + esc(d.label) + '</span><label class="v-switch"><input type="checkbox" data-f="enabled"' + (d.enabled ? ' checked' : '') +
        ' aria-label="Open on ' + esc(d.label) + '"><span></span></label></div>' +
        '<div class="v-day__fields">' +
        '<label>Opens<input type="time" data-f="start" value="' + d.start + '"></label><label>Closes<input type="time" data-f="end" value="' + d.end + '"></label>' +
        '<label>Break from<input type="time" data-f="break_start" value="' + d.break_start + '"></label><label>Break to<input type="time" data-f="break_end" value="' + d.break_end + '"></label>' +
        '<label>Slot (min)<input type="number" min="10" max="240" step="5" data-f="slot_minutes" value="' + d.slot_minutes + '"></label>' +
        '<label>Bookings per slot<input type="number" min="1" max="50" data-f="capacity" value="' + d.capacity + '"></label></div></div>';
    }).join('');
    return panel('Working hours', '<div class="v-week" id="week">' + days + '</div><button class="btn btn-ew w-100 mt-3" id="avail-save">Save working hours</button>',
      a.configured ? 'Customers can only book inside these hours.' : 'Set your hours so customers can book you.');
  }

  function blocksPanel(a) {
    const list = a.blocks.length ? a.blocks.map(function (b) {
      return '<div class="v-doc"><i class="bi bi-calendar-x"></i><div class="v-doc__body"><strong>' + esc(b.label) + '</strong><small>' + esc(b.window) + (b.reason ? ' &middot; ' + esc(b.reason) : '') + '</small></div>' +
        '<button class="v-iconbtn is-danger" data-remove="' + b.id + '" aria-label="Remove block"><i class="bi bi-trash"></i></button></div>';
    }).join('') : '<p class="v-help">No blocked dates.</p>';
    const today = new Date().toISOString().slice(0, 10);
    return panel('Holidays and blocked time',
      list + '<form id="block-form" class="mt-3"><div class="v-grid-2">' +
      V.field('Date', '<input type="date" name="date" class="v-input" min="' + today + '" required>') +
      V.field('Reason', '<input name="reason" class="v-input" maxlength="200" placeholder="e.g. Maintenance">') +
      V.field('From (optional)', '<input type="time" name="start_time" class="v-input">') +
      V.field('To (optional)', '<input type="time" name="end_time" class="v-input">') +
      '</div><button class="btn btn-ew-outline w-100" type="submit">Block this time</button></form>',
      'Leave the times empty to close for the whole day.');
  }

  function render() {
    document.getElementById('p-title').textContent = profile.name;
    document.getElementById('p-sub').textContent = profile.category + ' \u00b7 ' + profile.code;
    document.getElementById('p-status').innerHTML = V.badge(profile.approval_label, profile.approval_status);
    body.innerHTML = '<div class="v-cols v-cols--detail"><div>' + profileForm(profile) + '</div><div>' + infoPanel(profile) + availabilityPanel(availability) + blocksPanel(availability) +
      '<form method="post" action="' + root.dataset.logout + '" class="mb-4" data-logout-form><input type="hidden" name="csrfmiddlewaretoken" value="' + esc(root.querySelector('[name=csrfmiddlewaretoken]').value) + '">' +
      '<button type="submit" class="btn btn-ew-danger w-100"><i class="bi bi-box-arrow-right me-1"></i>Log out</button></form></div></div>';
  }

  function redrawAvailability() {
    const week = document.getElementById('week');
    const scroll = window.scrollY;
    const sections = body.querySelectorAll('section.account-card');
    sections.forEach(function (s) {
      const t = s.querySelector('h2').textContent;
      if (t === 'Working hours') s.outerHTML = availabilityPanel(availability);
      else if (t === 'Holidays and blocked time') s.outerHTML = blocksPanel(availability);
    });
    window.scrollTo(0, scroll);
    return week;
  }

  body.addEventListener('submit', async function (e) {
    if (e.target.hasAttribute('data-logout-form')) return;
    e.preventDefault();
    if (e.target.id === 'profile-form') {
      const f = e.target.elements, btn = document.getElementById('profile-save');
      const payload = {};
      Array.prototype.forEach.call(f, function (el) { if (el.name) payload[el.name] = el.value.trim(); });
      payload.facilities = payload.facilities.split(',').map(function (x) { return x.trim(); }).filter(Boolean);
      EW.setBusy(btn, true, 'Saving');
      const res = await EW.api(root.dataset.save, { method: 'POST', data: payload });
      EW.setBusy(btn, false);
      if (!res.success) { EW.toast(res.error || 'Please check the highlighted details.'); return; }
      profile = res.data;
      EW.toast('Profile saved.');
    } else if (e.target.id === 'block-form') {
      const f = e.target.elements;
      if (!f.date.value) { EW.toast('Choose a date to block.'); return; }
      const res = await EW.api(root.dataset.addBlock, { method: 'POST', data: {
        date: f.date.value, reason: f.reason.value.trim(), start_time: f.start_time.value || null, end_time: f.end_time.value || null } });
      if (!res.success) { EW.toast(res.error || 'Could not block that time.'); return; }
      availability = res.data;
      redrawAvailability();
      EW.toast('Time blocked.');
    }
  });

  body.addEventListener('change', function (e) {
    if (e.target.dataset.f === 'enabled') e.target.closest('.v-day').classList.toggle('is-off', !e.target.checked);
  });

  body.addEventListener('click', async function (e) {
    const rm = e.target.closest('[data-remove]');
    if (rm) {
      const res = await EW.api(root.dataset.removeBlock, { method: 'POST', data: { block_id: Number(rm.dataset.remove) } });
      if (!res.success) { EW.toast(res.error || 'Could not remove.'); return; }
      availability = res.data;
      redrawAvailability();
      return;
    }
    const save = e.target.closest('#avail-save');
    if (!save) return;
    const days = Array.prototype.map.call(document.querySelectorAll('#week .v-day'), function (el) {
      const get = function (k) { return el.querySelector('[data-f="' + k + '"]'); };
      return {
        weekday: Number(el.dataset.day), enabled: get('enabled').checked, start: get('start').value || null, end: get('end').value || null,
        break_start: get('break_start').value || null, break_end: get('break_end').value || null,
        slot_minutes: Number(get('slot_minutes').value) || 30, capacity: Number(get('capacity').value) || 1,
      };
    });
    EW.setBusy(save, true, 'Saving');
    const res = await EW.api(root.dataset.saveAvail, { method: 'POST', data: { days: days } });
    EW.setBusy(save, false);
    if (!res.success) { EW.toast(res.error || 'Could not save working hours.'); return; }
    availability = res.data;
    EW.toast('Working hours saved.');
  });

  Promise.all([EW.api(root.dataset.me), EW.api(root.dataset.avail)]).then(function (r) {
    if (!r[0].success || !r[1].success) { body.innerHTML = V.error((r[0].error || r[1].error)); return; }
    profile = r[0].data; availability = r[1].data;
    render();
  });
})();
