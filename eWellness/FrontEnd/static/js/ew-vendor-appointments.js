(function () {
  'use strict';
  const root = document.getElementById('appts');
  const esc = EW.esc;
  const V = EW.v;
  const TABS = [
    ['new', 'New'], ['today', 'Today'], ['upcoming', 'Upcoming'], ['to_mark', 'Mark visit'],
    ['reports', 'Reports'], ['completed', 'Completed'], ['cancelled', 'Cancelled'], ['all', 'All'],
  ];
  const state = { tab: EW.param('tab') || 'upcoming', page: 1 };
  const els = {
    tabs: document.getElementById('a-tabs'), list: document.getElementById('a-list'), pager: document.getElementById('a-pager'),
    q: document.getElementById('f-q'), category: document.getElementById('f-category'),
    from: document.getElementById('f-from'), to: document.getElementById('f-to'),
  };
  let seq = 0, categoriesLoaded = false;
  const detail = function (id) { return root.dataset.detailUrl.replace(/0\/?$/, id + '/'); };

  function drawTabs(counts) {
    els.tabs.innerHTML = TABS.map(function (t) {
      const active = state.tab === t[0];
      return '<button type="button" class="filter-chip' + (active ? ' is-active' : '') + '" data-tab="' + t[0] + '" role="tab" aria-selected="' + active + '">' +
        t[1] + (counts ? '<span class="v-count">' + (counts[t[0]] || 0) + '</span>' : '') + '</button>';
    }).join('');
  }

  function row(a) {
    const hint = a.status === 'awaiting_vendor' ? 'Accept this booking'
      : (a.status === 'confirmed' && a.visit_status === 'pending' && a.date <= new Date().toISOString().slice(0, 10)) ? 'Mark visit'
      : (a.visit_status === 'visited' && a.report_status === 'pending') ? 'Submit report' : '';
    return '<a class="v-card" href="' + detail(a.id) + '">' +
      '<div class="v-card__date"><b>' + esc(a.day) + '</b><small>' + esc(a.month) + '</small></div>' +
      '<div class="v-card__body"><strong>' + esc(a.services.slice(0, 2).join(', ') + (a.services.length > 2 ? ' +' + (a.services.length - 2) : '') || a.category) + '</strong>' +
      '<span class="meta">' + esc(a.weekday) + ', ' + esc(a.time) + ' &middot; ' + esc(a.patient_name) + '</span>' +
      '<span class="meta">' + esc(a.reference) + ' &middot; ' + esc(a.category) + '</span>' +
      (hint ? '<span class="v-card__cta">' + hint + '</span>' : '') + '</div>' +
      '<div class="v-card__side">' + V.badge(a.status_label, a.status) + '<span>' + EW.rupee(a.payable) + '</span></div></a>';
  }

  async function load() {
    const mine = ++seq;
    els.list.innerHTML = V.skeleton(4);
    const query = V.qs({
      tab: state.tab, page: state.page, q: els.q.value.trim(), category: els.category.value,
      date_from: els.from.value, date_to: els.to.value,
    });
    const res = await EW.api(root.dataset.api + '?' + query);
    if (mine !== seq) return;
    if (!res.success) { els.list.innerHTML = V.error(res.error); els.pager.innerHTML = ''; return; }
    const d = res.data;
    drawTabs(d.counts);
    if (!categoriesLoaded) {
      categoriesLoaded = true;
      els.category.insertAdjacentHTML('beforeend', d.categories.map(function (c) {
        return '<option value="' + esc(c.code) + '">' + esc(c.name) + '</option>';
      }).join(''));
    }
    els.list.innerHTML = d.appointments.length ? d.appointments.map(row).join('') : V.empty('bi-calendar-x', 'No appointments match these filters.');
    V.pager(els.pager, d, function (p) { state.page = p; load(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  }

  els.tabs.addEventListener('click', function (e) {
    const b = e.target.closest('[data-tab]');
    if (!b) return;
    state.tab = b.dataset.tab; state.page = 1;
    history.replaceState(null, '', '?tab=' + state.tab);
    drawTabs(); load();
  });
  const reset = function () { state.page = 1; load(); };
  els.q.addEventListener('input', V.debounce(reset, 350));
  [els.category, els.from, els.to].forEach(function (el) { el.addEventListener('change', reset); });

  drawTabs();
  load();
})();
