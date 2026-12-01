(function () {
  'use strict';

  const root = document.getElementById('nearby');
  if (!root) return;

  const grid = document.getElementById('nearby-grid');
  const chips = document.getElementById('nearby-chips');
  const input = document.getElementById('nearby-q');
  const sub = document.getElementById('nearby-sub');
  const esc = EW.esc;

  const state = { q: '', category: EW.param('category') || '', categories: [], timer: null, seq: 0 };

  function emptyState(icon, text, actionHref, actionLabel) {
    return '<div class="empty-state" style="grid-column:1/-1"><i class="bi ' + icon + '"></i>' + esc(text) +
      (actionHref ? '<br><a class="btn btn-ew" href="' + actionHref + '">' + esc(actionLabel) + '</a>' : '') + '</div>';
  }

  function renderChips() {
    const all = [{ code: '', name: 'All' }].concat(state.categories);
    chips.innerHTML = all.map(function (c) {
      return '<button type="button" class="filter-chip' + (c.code === state.category ? ' is-active' : '') +
        '" data-code="' + esc(c.code) + '" aria-pressed="' + (c.code === state.category) + '">' + esc(c.name) + '</button>';
    }).join('');
  }

  function card(v) {
    const badge = v.accreditations ? '<span class="badge-soft">' + esc(String(v.accreditations).split(',')[0].trim()) + '</span>' : '';
    return '<a class="vendor-card" href="/customer/partner/' + v.id + '/">' +
      '<div class="vendor-card__cover"><img src="' + esc(v.cover) + '" alt="" loading="lazy">' +
      (v.distance_km != null ? '<span class="distance-chip"><i class="bi bi-geo-alt-fill"></i> ' + EW.km(v.distance_km) + '</span>' : '') + '</div>' +
      '<div class="vendor-card__body">' +
      '<span class="vendor-card__type">' + esc(v.category_label) + '</span>' +
      '<h3>' + esc(v.name) + '</h3>' +
      '<p class="vendor-card__area">' + esc(v.area) + '</p>' +
      '<div class="vendor-card__foot">' +
      (v.min_price != null ? '<span>From <b>' + EW.rupee(v.min_price) + '</b></span>' : '<span>' + (v.is_ipd_hospital ? 'Hospitalization' : '') + '</span>') + badge +
      '</div></div></a>';
  }

  function render(data) {
    state.categories = data.categories || [];
    renderChips();
    if (data.needs_location) {
      sub.textContent = 'Choose a location to see care centers';
      grid.innerHTML = emptyState('bi-geo-alt', 'Tell us where you are to see care centers near you.', root.dataset.homeUrl, 'Choose location');
      return;
    }
    const loc = data.location && data.location.label ? data.location.label : 'your area';
    sub.textContent = data.vendors.length + (data.vendors.length === 1 ? ' care center' : ' care centers') + ' near ' + loc;
    if (!data.vendors.length) {
      grid.innerHTML = emptyState('bi-search', state.q ? 'No care centers match your search.' : 'No care centers found nearby for this service yet.');
      return;
    }
    grid.innerHTML = data.vendors.map(card).join('');
  }

  async function load() {
    const seq = ++state.seq;
    const params = new URLSearchParams();
    if (state.q) params.set('q', state.q);
    if (state.category) params.set('category', state.category);
    try {
      const res = await fetch(root.dataset.url + '?' + params.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const json = await res.json();
      if (seq !== state.seq) return;
      if (!res.ok || json.success === false) throw new Error(json.error || 'Could not load care centers.');
      render(json.data);
    } catch (err) {
      if (seq !== state.seq) return;
      grid.innerHTML = emptyState('bi-wifi-off', err.message || 'Could not load care centers. Please try again.');
    }
  }

  chips.addEventListener('click', function (e) {
    const btn = e.target.closest('.filter-chip');
    if (!btn) return;
    state.category = btn.dataset.code;
    renderChips();
    load();
  });

  input.addEventListener('input', function () {
    clearTimeout(state.timer);
    state.timer = setTimeout(function () { state.q = input.value.trim(); load(); }, 250);
  });

  load();
})();
