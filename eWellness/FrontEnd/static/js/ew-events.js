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
  let openId = null;

  // The Webinars and Wellness Program tiles on the home page open this page with ?group=
  const GROUPS = {
    webinar: { title: 'Webinars', sub: 'Live health talks with doctors and experts', noun: 'webinars', test: function (e) { return e.event_type === 'webinar'; } },
    wellness: { title: 'Wellness Program', sub: 'Yoga, health camps and wellness workshops', noun: 'wellness programs', test: function (e) { return e.event_type !== 'webinar'; } },
  };
  const group = EW.param('group');

  function filtered() {
    return GROUPS[group] ? events.filter(GROUPS[group].test) : events;
  }

  function badge(e) {
    const r = e.registration;
    if (!r) return '';
    const tone = r.status === 'registered' ? 'free-tag' : 'badge-soft';
    return '<span class="' + tone + '">' + esc(r.status_label) + '</span>';
  }

  function card(e) {
    return '<button type="button" class="event-card event-card--wide" data-event="' + e.id + '">' +
      '<div class="event-card__banner"><img src="' + esc(e.banner) + '" alt="" loading="lazy">' +
      '<div class="event-card__date"><b>' + esc(e.day) + '</b><small>' + esc(e.month) + '</small></div></div>' +
      '<div class="event-card__body"><span class="badge-soft">' + esc(e.event_type_label) + '</span> ' + badge(e) +
      '<h3>' + esc(e.title) + '</h3>' +
      '<div class="event-card__meta"><span><i class="bi bi-geo-alt-fill"></i> ' + esc(e.venue) + '</span>' +
      (e.is_paid ? '<strong>' + EW.rupee(e.price) + '</strong>' : '<span class="free-tag">Free</span>') + '</div></div></button>';
  }

  function maxPeople(e) {
    const cap = e.seats_left == null ? 10 : Math.max(e.seats_left, 1);
    return Math.min(10, e.seats_left === 0 ? 10 : cap);
  }

  function priceNote(e) {
    if (!e.is_paid) return '';
    const gst = Number(e.gst_percent) ? (e.price_includes_gst ? ' (incl. ' + e.gst_percent + '% GST)' : ' + ' + e.gst_percent + '% GST') : '';
    return '<small class="text-muted d-block">' + EW.rupee(e.price) + gst + ' per person</small>';
  }

  function actions(e) {
    const r = e.registration;
    const out = [];
    if (r) {
      out.push('<div class="detail-row"><i class="bi bi-patch-check"></i><div><small>Your registration &middot; ' + esc(r.ref) + '</small><strong>' +
        esc(r.status_label) + ' &middot; ' + esc(r.participants) + ' ' + (r.participants > 1 ? 'people' : 'person') +
        (r.payment_status === 'paid' ? ' &middot; Paid ' + EW.rupee(r.amount) : '') + '</strong></div></div>');
      if (r.pay_url) out.push('<a class="btn btn-ew btn-ew-lg" data-pay-link href="' + esc(r.pay_url) + '"' + (EW.OPEN_NEW_TAB ? ' target="_blank" rel="noopener"' : '') + '>Pay ' + EW.rupee(r.amount) + ' to confirm</a>');
      if (r.can_cancel) out.push('<button type="button" class="btn btn-ew-outline btn-ew-lg" data-cancel="' + r.id + '">Cancel registration</button>');
      return out.join('');
    }
    if (!e.open) {
      out.push('<div class="empty-state mb-0"><i class="bi bi-lock"></i>Registration is closed for this event.</div>');
    } else {
      const max = maxPeople(e);
      let options = '';
      for (let i = 1; i <= max; i += 1) options += '<option value="' + i + '">' + i + '</option>';
      out.push('<div class="mb-2"><label class="form-label" for="event-people">Number of people</label>' +
        '<select id="event-people" class="form-select">' + options + '</select>' +
        (e.seats_left === 0 ? '<small class="text-muted">This event is full. You will be added to the waitlist.</small>' : '') + '</div>');
      out.push('<button type="button" class="btn btn-ew btn-ew-lg" id="event-register" data-event="' + e.id + '">' +
        (e.is_paid ? 'Register &amp; pay <span id="event-total">' + EW.rupee(e.payable_amount) + '</span>' : 'Register for free') + '</button>');
    }
    return out.join('');
  }

  function support_actions(e) {
    const out = [];
    if (support.whatsapp) {
      const text = encodeURIComponent('Hi, I have a question about "' + e.title + '" on ' + e.day + ' ' + e.month + '.');
      out.push('<a class="btn btn-ew-outline btn-ew-lg" href="https://wa.me/' + esc(String(support.whatsapp).replace(/\D/g, '')) + '?text=' + text + '" target="_blank" rel="noopener"><i class="bi bi-whatsapp me-2"></i>Ask on WhatsApp</a>');
    }
    return out.join('');
  }

  function detail(e) {
    detailEl.innerHTML =
      '<h2 id="event-title" class="location-sheet__title">' + esc(e.title) + '</h2>' +
      '<img class="event-sheet__banner" src="' + esc(e.banner) + '" alt="">' +
      (e.short_description ? '<p class="mt-3 mb-0">' + esc(e.short_description) + '</p>' : '') +
      '<div class="detail-list mt-3">' +
      '<div class="detail-row"><i class="bi bi-calendar-event"></i><div><small>When</small><strong>' + esc(e.weekday) + ', ' + esc(e.day) + ' ' + esc(e.month) + ' &middot; ' + esc(e.time) + '</strong></div></div>' +
      '<div class="detail-row"><i class="bi bi-geo-alt"></i><div><small>Where</small><strong>' + esc(e.venue) + (e.mode === 'online' ? '' : (e.city && e.venue !== e.city ? ', ' + esc(e.city) : '')) + '</strong></div></div>' +
      '<div class="detail-row"><i class="bi bi-tag"></i><div><small>Type &amp; mode</small><strong>' + esc(e.event_type_label) + ' &middot; ' + esc(e.mode_label) + '</strong></div></div>' +
      (e.speaker_name ? '<div class="detail-row"><i class="bi bi-mic"></i><div><small>Hosted by</small><strong>' + esc(e.speaker_name) + '</strong></div></div>' : '') +
      '<div class="detail-row"><i class="bi bi-ticket-perforated"></i><div><small>Entry</small><strong>' + (e.is_paid ? EW.rupee(e.payable_amount) + ' per person' : 'Free') + '</strong>' + priceNote(e) + '</div></div>' +
      (e.seats_left != null ? '<div class="detail-row"><i class="bi bi-people"></i><div><small>Seats left</small><strong>' + esc(e.seats_left) + ' of ' + esc(e.capacity) + '</strong></div></div>' : '') +
      '</div><div class="action-row">' + actions(e) + support_actions(e) + '</div>';
  }

  function find(id) {
    return events.find(function (x) { return String(x.id) === String(id); });
  }

  function open(id) {
    const e = find(id);
    if (!e) return;
    openId = e.id;
    detail(e);
    bootstrap.Offcanvas.getOrCreateInstance(sheetEl).show();
  }

  async function register(btn) {
    const e = find(btn.dataset.event);
    const people = document.getElementById('event-people');
    const tab = EW.reserveTab();
    EW.setBusy(btn, true, 'Registering');
    const res = await EW.api(root.dataset.register, { method: 'POST', data: { event_id: e.id, participants: people ? people.value : 1 } });
    if (!res.success) {
      if (tab) tab.close();
      EW.setBusy(btn, false);
      EW.toast(res.error || 'Could not register. Please try again.');
      return;
    }
    if (res.data.pay_url) {
      EW.setBusy(btn, false);
      if (EW.goToPayment(res.data.pay_url, tab)) EW.toast('Payment opened in a new tab. Finish it there and this page will update.');
      return;
    }
    if (tab) tab.close();
    EW.toast('You are registered. A confirmation email is on its way.');
    await load(true);
    detail(find(e.id));
  }

  async function cancel(btn) {
    if (!window.confirm('Cancel this registration?')) return;
    EW.setBusy(btn, true, 'Cancelling');
    const res = await EW.api(root.dataset.cancel, { method: 'POST', data: { registration_id: btn.dataset.cancel } });
    if (!res.success) {
      EW.setBusy(btn, false);
      EW.toast(res.error || 'Could not cancel. Please try again.');
      return;
    }
    EW.toast('Registration cancelled.');
    await load(true);
    if (openId && find(openId)) detail(find(openId));
  }

  list.addEventListener('click', function (event) {
    const btn = event.target.closest('[data-event]');
    if (btn) open(btn.dataset.event);
  });

  detailEl.addEventListener('click', function (event) {
    const reg = event.target.closest('#event-register');
    if (reg) { register(reg); return; }
    const can = event.target.closest('[data-cancel]');
    if (can) cancel(can);
  });

  detailEl.addEventListener('change', function (event) {
    if (event.target.id !== 'event-people') return;
    const e = find(openId);
    const total = document.getElementById('event-total');
    if (e && total) total.textContent = EW.rupee(Number(e.payable_amount) * Number(event.target.value));
  });

  async function load(silent) {
    if (!silent) list.innerHTML = '<div class="skeleton" style="height:220px"></div><div class="skeleton" style="height:220px"></div>';
    const res = await EW.api(root.dataset.url);
    if (!res.success) {
      list.innerHTML = '<div class="empty-state"><i class="bi bi-emoji-frown"></i>' + esc(res.error || 'Could not load events.') + '</div>';
      return;
    }
    events = res.data.events;
    support = res.data.support || {};
    const shown = filtered();
    if (GROUPS[group]) {
      document.getElementById('events-title').textContent = GROUPS[group].title;
      document.getElementById('events-sub').textContent = GROUPS[group].sub;
    }
    if (!shown.length) {
      list.innerHTML = '<div class="empty-state"><i class="bi bi-calendar-event"></i>' +
        (GROUPS[group] ? 'No upcoming ' + GROUPS[group].noun + ' right now. Please check back soon.' : 'No upcoming events right now. Please check back soon.') +
        (GROUPS[group] && events.length ? '<div><a class="btn btn-ew-outline" href="' + esc(root.dataset.all) + '">See all events</a></div>' : '') + '</div>';
      return;
    }
    list.innerHTML = shown.map(card).join('');
    if (silent) return;
    const paid = EW.param('paid');
    if (paid) EW.toast('Payment received. Your seat is confirmed (' + paid + ').');
    const wanted = EW.param('event');
    if (wanted) open(wanted);
  }

  load();
})();
