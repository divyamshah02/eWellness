(function () {
  'use strict';

  const root = document.getElementById('events');
  if (!root) return;

  const esc = EW.esc;
  const list = document.getElementById('events-list');
  const sheetEl = document.getElementById('event-sheet');
  const detailEl = document.getElementById('event-detail');
  let events = [];
  let support = {};

  function card(e) {
    return '<button type="button" class="event-card event-card--wide" data-event="' + e.id + '">' +
      '<div class="event-card__banner"><img src="' + esc(e.banner) + '" alt="" loading="lazy">' +
      '<div class="event-card__date"><b>' + esc(e.day) + '</b><small>' + esc(e.month) + '</small></div></div>' +
      '<div class="event-card__body"><span class="badge-soft">' + esc(e.event_type_label) + '</span>' +
      '<h3>' + esc(e.title) + '</h3>' +
      '<div class="event-card__meta"><span><i class="bi bi-geo-alt-fill"></i> ' + esc(e.venue) + '</span>' +
      (e.is_paid ? '<strong>' + EW.rupee(e.price) + '</strong>' : '<span class="free-tag">Free</span>') + '</div></div></button>';
  }

  function detail(e) {
    const actions = [];
    if (support.whatsapp) {
      const text = encodeURIComponent('Hi, I would like to register for "' + e.title + '" on ' + e.day + ' ' + e.month + '.');
      actions.push('<a class="btn btn-ew btn-ew-lg" href="https://wa.me/' + esc(String(support.whatsapp).replace(/\D/g, '')) + '?text=' + text + '" target="_blank" rel="noopener"><i class="bi bi-whatsapp me-2"></i>Register on WhatsApp</a>');
    }
    if (support.phone) actions.push('<a class="btn btn-ew-outline btn-ew-lg" href="tel:' + esc(support.phone) + '"><i class="bi bi-telephone-fill me-2"></i>Call to register</a>');

    detailEl.innerHTML =
      '<h2 id="event-title" class="location-sheet__title">' + esc(e.title) + '</h2>' +
      '<img class="event-sheet__banner" src="' + esc(e.banner) + '" alt="">' +
      '<div class="detail-list mt-3">' +
      '<div class="detail-row"><i class="bi bi-calendar-event"></i><div><small>When</small><strong>' + esc(e.weekday) + ', ' + esc(e.day) + ' ' + esc(e.month) + ' &middot; ' + esc(e.time) + '</strong></div></div>' +
      '<div class="detail-row"><i class="bi bi-geo-alt"></i><div><small>Where</small><strong>' + esc(e.venue) + (e.mode === 'online' ? '' : (e.city && e.venue !== e.city ? ', ' + esc(e.city) : '')) + '</strong></div></div>' +
      '<div class="detail-row"><i class="bi bi-tag"></i><div><small>Type &amp; mode</small><strong>' + esc(e.event_type_label) + ' &middot; ' + esc(e.mode_label) + '</strong></div></div>' +
      '<div class="detail-row"><i class="bi bi-ticket-perforated"></i><div><small>Entry</small><strong>' + (e.is_paid ? EW.rupee(e.price) + ' per person' : 'Free') + '</strong></div></div>' +
      (e.capacity ? '<div class="detail-row"><i class="bi bi-people"></i><div><small>Seats</small><strong>' + esc(e.capacity) + '</strong></div></div>' : '') +
      '</div><div class="action-row">' + actions.join('') + '</div>';
  }

  function open(id) {
    const e = events.find(function (x) { return String(x.id) === String(id); });
    if (!e) return;
    detail(e);
    bootstrap.Offcanvas.getOrCreateInstance(sheetEl).show();
  }

  list.addEventListener('click', function (event) {
    const btn = event.target.closest('[data-event]');
    if (btn) open(btn.dataset.event);
  });

  async function load() {
    list.innerHTML = '<div class="skeleton" style="height:220px"></div><div class="skeleton" style="height:220px"></div>';
    const res = await EW.api(root.dataset.url);
    if (!res.success) {
      list.innerHTML = '<div class="empty-state"><i class="bi bi-emoji-frown"></i>' + esc(res.error || 'Could not load events.') + '</div>';
      return;
    }
    events = res.data.events;
    support = res.data.support || {};
    if (!events.length) {
      list.innerHTML = '<div class="empty-state"><i class="bi bi-calendar-event"></i>No upcoming events right now. Please check back soon.</div>';
      return;
    }
    list.innerHTML = events.map(card).join('');
    const wanted = EW.param('event');
    if (wanted) open(wanted);
  }

  load();
})();
