(function () {
  'use strict';

  const root = document.getElementById('appts');
  if (!root) return;

  const esc = EW.esc;
  const list = document.getElementById('appts-list');
  const tabs = root.querySelectorAll('[data-bucket]');
  const cache = {};
  let bucket = 'upcoming';

  const TONES = {
    pending_payment: 'is-warn', awaiting_vendor: 'is-info', confirmed: 'is-good', completed: 'is-good',
    cancelled: 'is-bad', expired: 'is-bad', no_show: 'is-bad',
  };

  function card(a) {
    return '<a class="appt-card" href="/customer/appointment/' + a.id + '/">' +
      '<div class="appt-card__date"><b>' + esc(a.day) + '</b><small>' + esc(a.month) + '</small></div>' +
      '<div class="appt-card__body">' +
      '<span class="appt-status ' + (TONES[a.status] || '') + '">' + esc(a.status_label) + '</span>' +
      '<strong>' + esc(a.vendor_name) + '</strong>' +
      '<span class="meta">' + esc(a.weekday) + ', ' + esc(a.time) + ' &middot; ' + esc(a.service_category) + '</span>' +
      '<span class="meta">Ref ' + esc(a.reference) + ' &middot; ' + EW.rupee(a.total) + '</span>' +
      (a.needs_payment ? '<span class="appt-card__cta">Complete payment</span>' : '') +
      '</div><i class="bi bi-chevron-right" aria-hidden="true"></i></a>';
  }

  function render(items) {
    if (!items.length) {
      list.innerHTML = '<div class="empty-state"><i class="bi bi-calendar2-x"></i>' +
        (bucket === 'upcoming' ? 'No upcoming appointments yet.' : 'No past appointments yet.') +
        '<br><a class="btn btn-ew mt-3" href="' + root.dataset.nearbyUrl + '">Find a care center</a></div>';
      return;
    }
    list.innerHTML = items.map(card).join('');
  }

  async function load() {
    if (cache[bucket]) { render(cache[bucket]); return; }
    list.innerHTML = '<div class="skeleton" style="height:110px"></div><div class="skeleton mt-3" style="height:110px"></div>';
    const res = await EW.api(root.dataset.url + '?bucket=' + bucket);
    if (!res.success) {
      list.innerHTML = '<div class="empty-state"><i class="bi bi-emoji-frown"></i>' + esc(res.error || 'Could not load appointments.') + '</div>';
      return;
    }
    cache[bucket] = res.data.appointments;
    render(cache[bucket]);
  }

  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      bucket = tab.dataset.bucket;
      tabs.forEach(function (t) {
        const on = t === tab;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-selected', on ? 'true' : 'false');
      });
      load();
    });
  });

  load();
})();
