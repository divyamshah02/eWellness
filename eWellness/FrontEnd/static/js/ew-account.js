(function () {
  'use strict';

  const root = document.getElementById('account');
  if (!root) return;

  const esc = EW.esc;
  const body = document.getElementById('account-body');

  function supportLinks(s) {
    const links = [];
    if (s.phone) links.push('<a class="link-row" href="tel:' + esc(s.phone) + '"><i class="bi bi-headset"></i><span>Call support<small>' + esc(s.phone) + '</small></span><i class="bi bi-chevron-right"></i></a>');
    if (s.whatsapp) links.push('<a class="link-row" href="https://wa.me/' + esc(String(s.whatsapp).replace(/\D/g, '')) + '" target="_blank" rel="noopener"><i class="bi bi-whatsapp"></i><span>WhatsApp us<small>Quick replies, 7 days a week</small></span><i class="bi bi-chevron-right"></i></a>');
    if (s.email) links.push('<a class="link-row" href="mailto:' + esc(s.email) + '"><i class="bi bi-envelope"></i><span>Email us<small>' + esc(s.email) + '</small></span><i class="bi bi-chevron-right"></i></a>');
    return links.join('');
  }

  function render(p) {
    body.innerHTML =
      '<section class="profile-card">' +
      '<span class="app-avatar app-avatar--lg">' + esc(p.initial) + '</span>' +
      '<div><h2>' + esc(p.full_name || 'Your account') + '</h2>' +
      '<p>+91 ' + esc(p.mobile) + '</p><small>Customer ID ' + esc(p.customer_id) + ' &middot; Member since ' + esc(p.member_since) + '</small></div></section>' +
      '<div class="stat-row">' +
      '<a class="stat-tile" href="/customer/appointments/"><b>' + esc(p.upcoming_count) + '</b><span>Upcoming</span></a>' +
      '<a class="stat-tile" href="/customer/appointments/"><b>' + esc(p.total_count) + '</b><span>Total bookings</span></a></div>' +

      '<section class="panel mt-3"><h2>Shortcuts</h2><div class="link-list">' +
      '<a class="link-row" href="/customer/appointments/"><i class="bi bi-calendar2-check"></i><span>My appointments<small>Reschedule or view details</small></span><i class="bi bi-chevron-right"></i></a>' +
      '<a class="link-row" href="/customer/events/"><i class="bi bi-calendar-event"></i><span>Wellness events<small>Camps and webinars</small></span><i class="bi bi-chevron-right"></i></a>' +
      '<a class="link-row" href="/customer/nearby/"><i class="bi bi-geo-alt"></i><span>Nearby care centers<small>Labs, clinics and hospitals</small></span><i class="bi bi-chevron-right"></i></a>' +
      '</div></section>' +

      '<section class="panel"><h2>Edit profile</h2><form id="profile-form" class="form-grid" novalidate>' +
      '<div><label class="form-label" for="pf-first">First name</label><input class="form-control" id="pf-first" name="first_name" value="' + esc(p.first_name) + '" autocomplete="given-name" required></div>' +
      '<div><label class="form-label" for="pf-last">Last name</label><input class="form-control" id="pf-last" name="last_name" value="' + esc(p.last_name) + '" autocomplete="family-name"></div>' +
      '<div><label class="form-label" for="pf-email">Email</label><input class="form-control" id="pf-email" name="email" type="email" value="' + esc(p.email) + '" autocomplete="email"></div>' +
      '<div><label class="form-label" for="pf-mobile">Mobile number</label><input class="form-control" id="pf-mobile" value="' + esc(p.mobile) + '" disabled><small class="text-muted">Your mobile number is your login and cannot be changed here.</small></div>' +
      '<button class="btn btn-ew btn-ew-lg" type="submit" id="pf-save">Save changes</button></form></section>' +

      '<section class="panel"><h2>Help &amp; support</h2><div class="link-list">' + (supportLinks(p.support) || '<p class="text-muted mb-0">Support details are not available right now.</p>') + '</div></section>';

    document.getElementById('profile-form').addEventListener('submit', save);
  }

  async function save(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const btn = document.getElementById('pf-save');
    const first = form.first_name.value.trim();
    if (!first) { EW.toast('Please enter your first name.'); form.first_name.focus(); return; }
    EW.setBusy(btn, true, 'Saving');
    const res = await EW.api(root.dataset.url, {
      method: 'POST',
      data: { first_name: first, last_name: form.last_name.value.trim(), email: form.email.value.trim() },
    });
    EW.setBusy(btn, false);
    if (!res.success) { EW.toast(res.error || 'Could not save your profile.'); return; }
    EW.toast('Profile updated.');
    render(res.data);
  }

  async function load() {
    const res = await EW.api(root.dataset.url);
    if (!res.success) {
      body.innerHTML = '<div class="empty-state"><i class="bi bi-emoji-frown"></i>' + esc(res.error || 'Could not load your account.') + '</div>';
      return;
    }
    render(res.data);
  }

  load();
})();
