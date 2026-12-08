(function () {
  'use strict';

  const root = document.getElementById('partner');
  if (!root) return;

  const body = document.getElementById('partner-body');
  const title = document.getElementById('partner-title');
  const bar = document.getElementById('cart-bar');
  const esc = EW.esc;

  const state = {
    vendor: null, services: [], types: {}, allowMultiple: true,
    type: '', q: '', selected: new Map(), timer: null, seq: 0, shell: false, groupOpen: {},
  };

  const initial = (EW.param('s') || '').split(',').filter(Boolean).map(Number);

  function hero(v) {
    const meta = [];
    if (v.distance_km != null) meta.push('<span><i class="bi bi-geo-alt-fill"></i> ' + EW.km(v.distance_km) + ' away</span>');
    String(v.accreditations || '').split(',').map(function (a) { return a.trim(); }).filter(Boolean).slice(0, 3)
      .forEach(function (a) { meta.push('<span>' + esc(a) + '</span>'); });
    if (v.cashless_available) meta.push('<span>Cashless</span>');
    if (v.emergency_available) meta.push('<span>24x7 emergency</span>');
    return '<section class="partner-hero"><img src="' + esc(v.cover) + '" alt="">' +
      '<div class="partner-hero__body"><span class="partner-hero__type">' + esc(v.category_label) + '</span>' +
      '<h2>' + esc(v.name) + '</h2><div class="partner-hero__meta">' + meta.join('') + '</div></div></section>';
  }

  function info(v) {
    const rows = [];
    if (v.address) rows.push('<div class="partner-info__row"><i class="bi bi-geo-alt"></i><span>' + esc(v.address) + '</span></div>');
    if (v.description) rows.push('<div class="partner-info__row"><i class="bi bi-info-circle"></i><span>' + esc(v.description) + '</span></div>');
    const actions = [];
    if (v.contact_number) actions.push('<a class="btn btn-ew-outline btn" href="tel:' + esc(v.contact_number) + '"><i class="bi bi-telephone-fill me-1"></i>Call</a>');
    actions.push('<a class="btn btn-ew-outline btn" href="' + esc(EW.directionsUrl(v)) + '" target="_blank" rel="noopener"><i class="bi bi-sign-turn-right-fill me-1"></i>Directions</a>');
    return '<aside class="partner-info">' + rows.join('') + '<div class="partner-info__actions">' + actions.join('') + '</div></aside>';
  }

  function shell() {
    const v = state.vendor;
    title.textContent = v.name;
    document.title = v.name + ' | E-Wellness';
    body.innerHTML = hero(v) +
      '<div class="partner-layout mt-3">' + info(v) +
      '<section aria-label="Services">' +
      '<label class="ew-field" for="svc-q"><i class="bi bi-search"></i><input id="svc-q" type="search" autocomplete="off" placeholder="Search tests, packages and doctors"></label>' +
      '<div class="chip-row" id="svc-types" role="group" aria-label="Filter by type"></div>' +
      '<div class="svc-list" id="svc-list" aria-live="polite"></div></section></div>';
    state.shell = true;

    document.getElementById('svc-q').addEventListener('input', function (e) {
      clearTimeout(state.timer);
      const value = e.target.value.trim();
      state.timer = setTimeout(function () { state.q = value; load(); }, 250);
    });
    document.getElementById('svc-types').addEventListener('click', function (e) {
      const btn = e.target.closest('.filter-chip');
      if (!btn) return;
      state.type = btn.dataset.type;
      renderTypes();
      load();
    });
    document.getElementById('svc-list').addEventListener('click', onListClick);
    document.getElementById('svc-list').addEventListener('keydown', function (e) {
      if (e.target.matches('.svc-item') && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); toggle(Number(e.target.dataset.id)); }
    });
  }

  function renderTypes() {
    const holder = document.getElementById('svc-types');
    const entries = Object.keys(state.types);
    if (entries.length < 2) { holder.hidden = true; return; }
    holder.hidden = false;
    const all = [{ key: '', label: 'All' }].concat(entries.map(function (k) { return { key: k, label: state.types[k].label + ' (' + state.types[k].count + ')' }; }));
    holder.innerHTML = all.map(function (t) {
      return '<button type="button" class="filter-chip' + (t.key === state.type ? ' is-active' : '') + '" data-type="' + esc(t.key) + '">' + esc(t.label) + '</button>';
    }).join('');
  }

  function doctorLine(d) {
    const parts = [];
    if (d.qualification) parts.push(esc(d.qualification));
    if (d.experience_years) parts.push(d.experience_years + (d.experience_years === 1 ? ' year' : ' years') + ' experience');
    if (d.languages) parts.push(esc(d.languages));
    return parts.length ? '<p class="svc-item__sub">' + parts.join(' <span aria-hidden="true">&middot;</span> ') + '</p>' : '';
  }

  function serviceCard(s) {
    const d = s.doctor;
    const tags = [];
    if (s.home_collection) tags.push('<span>Home collection</span>');
    if (s.fasting_required) tags.push('<span>Fasting required</span>');
    if (s.report_tat_hours) tags.push('<span>Report in ' + (s.report_tat_hours >= 24 ? Math.round(s.report_tat_hours / 24) + ' day' + (s.report_tat_hours >= 48 ? 's' : '') : s.report_tat_hours + ' hrs') + '</span>');
    tags.push('<span>' + esc(d ? 'Doctor consultation' : s.service_type_label) + '</span>');

    const hasDiscount = s.mrp && Number(s.mrp) > Number(s.price);
    const hasMore = s.description || s.preparation || (s.includes && s.includes.length) || (d && d.registration_no);
    let more = '';
    if (hasMore) {
      more = '<div class="svc-item__more" hidden>' + (s.description ? '<div>' + esc(s.description) + '</div>' : '') +
        (s.includes && s.includes.length ? '<ul>' + s.includes.slice(0, 12).map(function (i) { return '<li>' + esc(i) + '</li>'; }).join('') + '</ul>' : '') +
        (d && d.registration_no ? '<div class="mt-2"><b>Registration no:</b> ' + esc(d.registration_no) + '</div>' : '') +
        (s.preparation ? '<div class="mt-2"><b>Preparation:</b> ' + esc(s.preparation) + '</div>' : '') + '</div>';
    }
    const selected = state.selected.has(s.id);
    return '<article class="svc-item' + (selected ? ' is-selected' : '') + (d ? ' svc-item--doctor' : '') + '" data-id="' + s.id + '" role="checkbox" aria-checked="' + selected + '" tabindex="0">' +
      '<span class="svc-item__check" aria-hidden="true"><i class="bi bi-check-lg"></i></span>' +
      '<div class="svc-item__body"><strong class="svc-item__name">' + esc(d ? d.name : s.name) + '</strong>' + (d ? doctorLine(d) : '') + '<div class="svc-item__tags">' + tags.join('') + '</div>' +
      '<div class="svc-item__foot"><div class="svc-item__price">' +
      '<span class="svc-item__amount">' + EW.rupee(s.price) + '</span>' +
      (Number(s.gst_percent) > 0 ? '<span class="price-gst">+ ' + Number(s.gst_percent) + '% GST</span>' : '') +
      (hasDiscount ? '<span class="svc-item__mrp">' + EW.rupee(s.mrp) + '</span>' : '') +
      (s.discount_percent ? '<span class="svc-item__off">' + s.discount_percent + '% off</span>' : '') + '</div>' +
      (hasMore ? '<button type="button" class="svc-item__toggle" data-more aria-expanded="false"><span>View details</span><i class="bi bi-chevron-down" aria-hidden="true"></i></button>' : '') +
      '</div>' + more + '</div></article>';
  }

  function renderList() {
    const list = document.getElementById('svc-list');
    if (!state.services.length) {
      const v = state.vendor;
      const message = v.is_ipd_hospital
        ? 'This hospital is listed for hospitalization enquiries. Call the hospital for admission and treatment details.'
        : (state.q || state.type ? 'Nothing matches your filter.' : 'No services are available for booking right now.');
      list.innerHTML = '<div class="empty-state"><i class="bi bi-clipboard2-pulse"></i>' + esc(message) +
        (v.is_ipd_hospital && v.contact_number ? '<br><a class="btn btn-ew" href="tel:' + esc(v.contact_number) + '"><i class="bi bi-telephone-fill me-1"></i>Call hospital</a>' : '') + '</div>';
      return;
    }
    // A consultation shows once, with its starting price. Its doctors stay hidden until "Show doctors" is pressed.
    const blocks = [];
    const groups = {};
    state.services.forEach(function (s) {
      if (!s.doctor) { blocks.push({ cards: [s] }); return; }
      const key = s.doctor.group_id;
      if (!groups[key]) {
        groups[key] = { id: key, name: s.doctor.group_name, about: s.doctor.group_description, cards: [] };
        blocks.push(groups[key]);
      }
      groups[key].cards.push(s);
    });
    list.innerHTML = blocks.map(function (b) {
      if (!b.name) return serviceCard(b.cards[0]);
      const cheapest = b.cards.reduce(function (low, c) { return Number(c.price) < Number(low.price) ? c : low; }, b.cards[0]);
      const count = b.cards.length;
      const hasSelected = b.cards.some(function (c) { return state.selected.has(c.id); });
      // Open by default while searching or when a doctor is already chosen. An explicit choice by the customer wins.
      const open = b.id in state.groupOpen ? state.groupOpen[b.id] : (!!state.q || hasSelected);
      const gst = Number(cheapest.gst_percent) > 0 ? '<span class="price-gst">+ ' + Number(cheapest.gst_percent) + '% GST</span>' : '';
      return '<section class="svc-group' + (open ? ' is-open' : '') + '" data-group="' + b.id + '" aria-label="' + esc(b.name) + '">' +
        '<header class="svc-group__head"><div class="svc-group__title"><h3>' + esc(b.name) + '</h3>' +
        (b.about ? '<p>' + esc(b.about) + '</p>' : '') + '</div>' +
        '<div class="svc-group__price"><small>' + (count > 1 ? 'Starting from' : 'Fee') + '</small>' +
        '<span class="svc-item__amount">' + EW.rupee(cheapest.price) + '</span>' + gst + '</div></header>' +
        '<button type="button" class="svc-group__toggle" data-group-toggle="' + b.id + '" aria-expanded="' + open + '" aria-controls="grp-' + b.id + '">' +
        '<span><i class="bi bi-person-badge" aria-hidden="true"></i> ' + (open ? 'Hide doctors' : 'Show doctors') + ' (' + count + ')</span>' +
        '<i class="bi bi-chevron-down" aria-hidden="true"></i></button>' +
        '<div class="svc-group__doctors" id="grp-' + b.id + '"' + (open ? '' : ' hidden') + '>' + b.cards.map(serviceCard).join('') + '</div></section>';
    }).join('');
  }

  function toggle(id) {
    const s = state.services.find(function (x) { return x.id === id; }) || state.selected.get(id);
    if (!s) return;
    if (state.selected.has(id)) {
      state.selected.delete(id);
    } else {
      if (!state.allowMultiple) state.selected.clear();
      state.selected.set(id, s);
    }
    renderList();
    renderCart();
  }

  function onListClick(e) {
    const groupBtn = e.target.closest('[data-group-toggle]');
    if (groupBtn) {
      const id = groupBtn.dataset.groupToggle;
      const panel = document.getElementById('grp-' + id);
      const open = panel.hidden;
      panel.hidden = !open;
      state.groupOpen[id] = open;
      groupBtn.setAttribute('aria-expanded', String(open));
      groupBtn.closest('.svc-group').classList.toggle('is-open', open);
      const count = panel.querySelectorAll('.svc-item').length;
      groupBtn.querySelector('span').innerHTML = '<i class="bi bi-person-badge" aria-hidden="true"></i> ' + (open ? 'Hide doctors' : 'Show doctors') + ' (' + count + ')';
      return;
    }
    const more = e.target.closest('[data-more]');
    if (more) {
      const panel = more.closest('.svc-item__body').querySelector('.svc-item__more');
      panel.hidden = !panel.hidden;
      more.setAttribute('aria-expanded', String(!panel.hidden));
      more.querySelector('span').textContent = panel.hidden ? 'View details' : 'Hide details';
      return;
    }
    const item = e.target.closest('.svc-item');
    if (item) toggle(Number(item.dataset.id));
  }

  function renderCart() {
    const items = Array.from(state.selected.values());
    const total = items.reduce(function (sum, s) { return sum + Number(s.price || 0); }, 0);
    document.getElementById('cart-count').textContent = items.length + (items.length === 1 ? ' service selected' : ' services selected');
    document.getElementById('cart-total').textContent = EW.rupee(total);
    bar.classList.toggle('is-visible', items.length > 0);
  }

  document.getElementById('cart-continue').addEventListener('click', function () {
    const ids = Array.from(state.selected.keys());
    if (!ids.length) return;
    window.location.href = root.dataset.bookUrl + '?s=' + ids.join(',');
  });

  async function load() {
    const seq = ++state.seq;
    const params = new URLSearchParams({ vendor_id: root.dataset.vendorId });
    if (state.q) params.set('q', state.q);
    if (state.type) params.set('type', state.type);
    try {
      const res = await fetch(root.dataset.url + '?' + params.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const json = await res.json();
      if (seq !== state.seq) return;
      if (!res.ok || json.success === false) throw new Error(json.error || 'Could not load this care center.');
      const data = json.data;
      state.vendor = data.vendor;
      state.services = data.services;
      state.allowMultiple = data.allow_multiple;
      if (!state.shell) {
        state.types = data.types;
        initial.forEach(function (id) {
          const s = data.services.find(function (x) { return x.id === id; });
          if (s && (state.allowMultiple || !state.selected.size)) state.selected.set(id, s);
        });
        shell();
        renderTypes();
      }
      renderList();
      renderCart();
    } catch (err) {
      if (seq !== state.seq) return;
      const message = esc(err.message || 'Could not load this care center.');
      if (!state.shell) {
        title.textContent = 'Care center not found';
        body.innerHTML = '<div class="empty-state"><i class="bi bi-emoji-frown"></i>' + message +
          '<br><a class="btn btn-ew" href="' + root.dataset.nearbyUrl + '">Browse care centers</a></div>';
      } else {
        EW.toast(err.message || 'Could not load services.');
      }
    }
  }

  load();
})();
