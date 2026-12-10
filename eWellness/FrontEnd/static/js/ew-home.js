(function () {
  var root = document.getElementById('home');
  if (!root) return;

  var urls = {
    overview: root.dataset.overviewUrl,
    location: root.dataset.locationUrl,
    areas: root.dataset.areasUrl,
    places: root.dataset.placesUrl,
    search: root.dataset.searchUrl,
    respond: root.dataset.respondUrl
  };
  var el = {
    label: document.getElementById('location-label'),
    approvals: document.getElementById('approvals'),
    upcoming: document.getElementById('upcoming'),
    categories: document.getElementById('categories'),
    vendors: document.getElementById('vendors'),
    nearbyMeta: document.getElementById('nearby-meta'),
    services: document.getElementById('services'),
    events: document.getElementById('event-list'),
    support: document.getElementById('support'),
    supportActions: document.getElementById('support-actions'),
    searchInput: document.getElementById('home-search-input'),
    searchResults: document.getElementById('search-results'),
    sheet: document.getElementById('location-sheet'),
    gps: document.getElementById('use-gps'),
    alert: document.getElementById('location-alert'),
    areaFilter: document.getElementById('area-filter'),
    areaList: document.getElementById('area-list'),
    areaPopular: document.getElementById('area-popular'),
    placeResults: document.getElementById('place-results'),
    toast: document.getElementById('ew-toast')
  };
  var state = { data: null, areas: [], areasLoaded: false };

  var SERVICE_ICONS = { test: 'bi-clipboard2-pulse', package: 'bi-box2-heart', consultation: 'bi-heart-pulse', checkup: 'bi-clipboard2-check' };

  function esc(value) {
    if (value == "Awaiting care center acceptance") {value = "Awaiting"};
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function rupee(n) { return '\u20B9' + Number(n).toLocaleString('en-IN'); }
  function km(n) { return n == null ? '' : (n < 1 ? '<1 km' : n + ' km'); }

  var toastTimer;
  function toast(message) {
    el.toast.textContent = message;
    el.toast.classList.add('is-visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.toast.classList.remove('is-visible'); }, 2600);
  }

  /* ---------------------------------------------------------------- render */

  function renderLocation(data) {
    el.label.textContent = data.location ? data.location.label : 'Set your location';
  }

  function renderApprovals(list) {
    if (!list || !list.length) { el.approvals.innerHTML = ''; return; }
    el.approvals.innerHTML =
      '<div class="home-section__head"><h2>Needs your approval</h2><span class="approval-count">' + list.length + '</span></div>' +
      list.map(function (a) {
        return '<article class="approval-card">' +
          '<a class="approval-card__head" href="/customer/appointment/' + a.id + '/">' +
            '<strong>' + esc(a.service_category) + ' at ' + esc(a.vendor_name) + '</strong>' +
            '<span class="meta">' + esc(a.patient_name) + ' &middot; ' + esc(a.reference) + '</span>' +
          '</a>' +
          '<p class="approval-card__note">The care center is not available at your original time and proposed a new one.</p>' +
          '<dl class="approval-card__times">' +
            '<div><dt>Current</dt><dd class="is-old">' + esc(a.old_label) + '</dd></div>' +
            '<div><dt>Proposed</dt><dd class="is-new">' + esc(a.new_label) + '</dd></div>' +
          '</dl>' +
          (a.reason ? '<p class="approval-card__reason">&ldquo;' + esc(a.reason) + '&rdquo;</p>' : '') +
          '<div class="approval-card__actions">' +
            '<button type="button" class="btn btn-ew" data-respond="1" data-id="' + a.id + '">Accept new time</button>' +
            '<a class="btn btn-ew-outline" href="/customer/appointment/' + a.id + '/?suggest=1">Suggest another time</a>' +
          '</div>' +
        '</article>';
      }).join('');
  }

  el.approvals.addEventListener('click', async function (event) {
    var btn = event.target.closest('button[data-respond]');
    if (!btn) return;
    var buttons = el.approvals.querySelectorAll('button[data-respond]');
    buttons.forEach(function (b) { b.disabled = true; });
    var result = await EW.api(urls.respond, { method: 'POST', data: { appointment_id: Number(btn.dataset.id), accept: btn.dataset.respond === '1' } });
    if (!result.success) {
      buttons.forEach(function (b) { b.disabled = false; });
      toast(result.error || 'Could not save your answer. Please try again.');
      return;
    }
    toast('New time accepted. Your appointment is confirmed.');
    var fresh = await EW.api(urls.overview);
    if (fresh.success) { state.data = fresh.data; renderApprovals(fresh.data.needs_approval); renderUpcoming(fresh.data.upcoming_appointment); }
  });

  function renderUpcoming(appt) {
    if (!appt) { el.upcoming.innerHTML = ''; return; }
    el.upcoming.innerHTML =
      '<a class="upcoming-card" href="/customer/appointment/' + appt.id + '/">' +
        '<div class="date-block"><b>' + esc(appt.day) + '</b><small>' + esc(appt.month) + '</small></div>' +
        '<div class="upcoming-card__body">' +
          '<span class="upcoming-card__label">Upcoming</span>' +
          '<strong>' + esc(appt.service_category) + ' at ' + esc(appt.vendor_name) + '</strong>' +
          '<span class="meta">' + esc(appt.weekday) + ', ' + esc(appt.time) + ' &middot; ' + esc(appt.patient_name) + '</span>' +
        '</div>' +
        '<span class="status-chip ' + (appt.needs_payment ? 'is-warn' : '') + '">' + esc(appt.status_label) + '</span>' +
      '</a>';
  }

  function renderCategories(list) {
    if (!list.length) { el.categories.innerHTML = ''; return; }
    el.categories.innerHTML = list.map(function (c) {
      return '<a class="category-tile" href="' + esc(c.href) + '">' +
        (c.kind === 'catalog' && !c.is_bookable ? '<span class="category-tile__tag">Enquiry</span>' : '') +
        '<span class="category-tile__icon"><i class="bi ' + esc(c.icon || 'bi-heart-pulse') + '"></i></span>' +
        '<span>' + esc(c.name) + '</span></a>';
    }).join('');
  }

  function emptyState(icon, text, withButton) {
    return '<div class="empty-state"><i class="bi ' + icon + '"></i>' + esc(text) +
      (withButton ? '<div><button class="btn btn-ew" type="button" data-bs-toggle="offcanvas" data-bs-target="#location-sheet">Change location</button></div>' : '') + '</div>';
  }

  function renderVendors(data) {
    if (data.needs_location) {
      el.nearbyMeta.textContent = '';
      el.vendors.className = '';
      el.vendors.innerHTML = emptyState('bi-geo-alt', 'Set your location to see clinics, labs and hospitals around you.', true);
      return;
    }
    if (!data.vendors.length) {
      el.nearbyMeta.textContent = '';
      el.vendors.className = '';
      el.vendors.innerHTML = emptyState('bi-search', 'No care centers within ' + data.radius_km + ' km of this location yet.', true);
      return;
    }
    el.nearbyMeta.textContent = 'Within ' + data.radius_km + ' km';
    el.vendors.className = 'h-scroll';
    el.vendors.innerHTML = data.vendors.map(function (v) {
      var badge = v.accreditations ? '<span class="badge-soft">' + esc(String(v.accreditations).split(',')[0].trim()) + '</span>' : '';
      return '<a class="vendor-card" href="/customer/partner/' + v.id + '/">' +
        '<div class="vendor-card__cover"><img src="' + esc(v.cover) + '" alt="" loading="lazy">' +
          (v.distance_km != null ? '<span class="distance-chip"><i class="bi bi-geo-alt-fill"></i> ' + km(v.distance_km) + '</span>' : '') + '</div>' +
        '<div class="vendor-card__body">' +
          '<span class="vendor-card__type">' + esc(v.category_label) + '</span>' +
          '<h3>' + esc(v.name) + '</h3>' +
          '<p class="vendor-card__area">' + esc(v.area) + '</p>' +
          '<div class="vendor-card__foot">' +
            (v.min_price != null ? '<span>From <b>' + rupee(v.min_price) + '</b></span>' : '<span>' + (v.is_ipd_hospital ? 'Hospitalization' : '') + '</span>') + badge +
          '</div>' +
        '</div></a>';
    }).join('');
  }

  function renderServices(data) {
    if (data.needs_location) { el.services.innerHTML = emptyState('bi-clipboard2-pulse', 'Prices appear once you choose a location.', false); return; }
    if (!data.services.length) { el.services.innerHTML = emptyState('bi-clipboard2-pulse', 'No tests or services available nearby yet.', false); return; }
    el.services.innerHTML = data.services.map(function (s) {
      var tags = [];
      if (s.home_collection) tags.push('<span class="badge-soft">Home collection</span>');
      if (s.fasting_required) tags.push('<span class="badge-soft">Fasting</span>');
      if (s.report_tat_hours) tags.push('<span class="badge-soft">Report in ' + (s.report_tat_hours >= 24 ? Math.round(s.report_tat_hours / 24) + 'd' : s.report_tat_hours + 'h') + '</span>');
      var where = [s.area, s.distance_km != null ? km(s.distance_km) : ''].filter(Boolean).map(esc).join(' &middot; ');
      var hasDiscount = s.mrp && Number(s.mrp) > Number(s.price);
      return '<article class="service-card">' +
        '<div class="service-card__top">' +
          '<span class="service-card__icon"><i class="bi ' + (SERVICE_ICONS[s.service_type] || 'bi-clipboard2-pulse') + '"></i></span>' +
          '<div class="service-card__title">' +
            '<h3>' + esc(s.name) + '</h3>' +
            '<p class="service-card__vendor">' + esc(s.vendor_name) + '</p>' +
            (where ? '<p class="service-card__where"><i class="bi bi-geo-alt-fill"></i>' + where + '</p>' : '') +
          '</div>' +
        '</div>' +
        (tags.length ? '<div class="service-card__tags">' + tags.join('') + '</div>' : '') +
        '<div class="service-card__foot">' +
          '<div class="service-card__price">' +
            '<span class="service-card__amount">' + rupee(s.price) + '</span>' +
            (Number(s.gst_percent) > 0 ? '<span class="price-gst">+ ' + Number(s.gst_percent) + '% GST</span>' : '') +
            (hasDiscount ? '<span class="service-card__mrp">' + rupee(s.mrp) + '</span>' : '') +
            (s.discount_percent ? '<span class="service-card__off">' + s.discount_percent + '% off</span>' : '') +
          '</div>' +
          '<a class="btn btn-ew service-card__book" href="/customer/partner/' + s.vendor_id + '/?s=' + s.id + '" aria-label="Book ' + esc(s.name) + '">Book</a>' +
        '</div></article>';
    }).join('');
  }

  function renderEvents(list) {
    if (!list.length) { el.events.className = ''; el.events.innerHTML = emptyState('bi-calendar-event', 'No upcoming events right now. Check back soon.', false); return; }
    el.events.className = 'h-scroll';
    el.events.innerHTML = list.map(function (e) {
      return '<a class="event-card" href="/customer/events/?event=' + e.id + '">' +
        '<div class="event-card__banner"><img src="' + esc(e.banner) + '" alt="" loading="lazy">' +
          '<span class="event-card__date"><b>' + esc(e.day) + '</b><small>' + esc(e.month) + '</small></span></div>' +
        '<div class="event-card__body">' +
          '<span class="vendor-card__type">' + esc(e.event_type_label) + ' &middot; ' + esc(e.mode_label) + '</span>' +
          '<h3>' + esc(e.title) + '</h3>' +
          '<div class="event-card__meta"><span>' + esc(e.weekday) + ', ' + esc(e.time) + ' &middot; ' + esc(e.venue) + '</span>' +
            (e.is_paid ? '<b>' + rupee(e.price) + '</b>' : '<span class="free-tag">Free</span>') + '</div>' +
        '</div></a>';
    }).join('');
  }

  function renderSupport(support) {
    var actions = [];
    if (support && support.phone) actions.push('<a class="btn btn-ew" href="tel:' + esc(support.phone) + '"><i class="bi bi-telephone-fill"></i>Call us</a>');
    if (support && support.whatsapp) actions.push('<a class="btn btn-ew-outline btn" href="https://wa.me/' + esc(String(support.whatsapp).replace(/\D/g, '')) + '" target="_blank" rel="noopener"><i class="bi bi-whatsapp"></i>WhatsApp</a>');
    if (!actions.length) return;
    el.supportActions.innerHTML = actions.join('');
    el.support.hidden = false;
  }

  function render(data) {
    state.data = data;
    renderLocation(data);
    renderApprovals(data.needs_approval);
    renderUpcoming(data.upcoming_appointment);
    renderCategories(data.categories);
    renderVendors(data);
    renderServices(data);
    renderEvents(data.events);
    renderSupport(data.support);
  }

  async function load() {
    var result = await EW.api(urls.overview);
    if (!result.success) { toast(result.error || 'Could not load your home screen.'); return; }
    render(result.data);
    if (result.data.needs_location) bootstrap.Offcanvas.getOrCreateInstance(el.sheet).show();
  }

  /* ---------------------------------------------------------------- location sheet */

  function showSheetError(message) {
    el.alert.querySelector('span').textContent = message;
    el.alert.classList.add('is-visible');
  }

  async function saveLocation(lat, lng, label, source) {
    el.alert.classList.remove('is-visible');
    var result = await EW.api(urls.location, { method: 'POST', data: { lat: lat, lng: lng, label: label || '', source: source } });
    if (!result.success) { showSheetError(result.error || 'Could not save your location.'); return false; }
    bootstrap.Offcanvas.getOrCreateInstance(el.sheet).hide();
    el.vendors.className = 'h-scroll';
    el.vendors.innerHTML = '<div class="skeleton skeleton--card"></div><div class="skeleton skeleton--card"></div>';
    await load();
    return true;
  }

  // Quick picks: areas that have care centers, read from the care centers themselves.
  function renderAreas() {
    var current = state.data && state.data.location ? state.data.location.label : '';
    el.areaPopular.hidden = !state.areas.length;
    el.areaList.innerHTML = state.areas.map(function (a, i) {
      return '<button type="button" class="area-chip ' + (current === a.label ? 'is-selected' : '') + '" data-area="' + i + '">' + esc(a.label) + '</button>';
    }).join('');
  }

  async function loadAreas() {
    if (state.areasLoaded) { renderAreas(); return; }
    var result = await EW.api(urls.areas);
    if (result.success) { state.areas = result.data.areas; state.areasLoaded = true; renderAreas(); }
  }

  el.areaList.addEventListener('click', function (event) {
    var chip = event.target.closest('[data-area]');
    if (!chip) return;
    var area = state.areas[Number(chip.dataset.area)];
    saveLocation(area.lat, area.lng, area.label, 'area');
  });
  el.sheet.addEventListener('show.bs.offcanvas', loadAreas);

  // Search box: our own areas and pincodes first, then real places when Google is set up on the server.
  var placeTimer, placeSeq = 0, places = [];

  function showPlaces(html) {
    el.placeResults.innerHTML = html;
    el.placeResults.hidden = false;
    el.areaFilter.setAttribute('aria-expanded', 'true');
    el.areaPopular.hidden = true;
  }

  function resetPlaces() {
    places = [];
    el.placeResults.hidden = true;
    el.placeResults.innerHTML = '';
    el.areaFilter.setAttribute('aria-expanded', 'false');
    el.areaPopular.hidden = !state.areas.length;
  }

  function renderPlaces(payload, query) {
    places = payload.results;
    if (!places.length) {
      var digits = query.replace(/\s+/g, '');
      var message;
      if (/^\d+$/.test(digits) && digits.length < 6) {
        message = 'Keep typing: a pincode has 6 digits.';
      } else if (/^\d+$/.test(digits)) {
        message = 'No place found for pincode ' + esc(digits) + '. Check the pincode, or search by area name' +
          (payload.google_enabled ? '.' : ' or use your current location.');
      } else {
        message = 'No place found for &ldquo;' + esc(query) + '&rdquo;. Try the area name, a nearby landmark or a pincode' +
          (payload.google_enabled ? '.' : ', or use your current location.');
      }
      showPlaces('<div class="place-empty">' + message + '</div>');
      return;
    }
    showPlaces(places.map(function (p, i) {
      return '<button type="button" class="place-item" role="option" data-place="' + i + '">' +
        '<span class="place-item__icon"><i class="bi ' + (p.source === 'area' ? 'bi-hospital' : 'bi-geo-alt') + '"></i></span>' +
        '<span class="place-item__body"><strong>' + esc(p.label) + '</strong><small>' + esc(p.address) + '</small></span></button>';
    }).join(''));
  }

  el.areaFilter.addEventListener('input', function () {
    clearTimeout(placeTimer);
    var q = el.areaFilter.value.trim();
    if (q.length < 2) { placeSeq++; resetPlaces(); return; }
    placeTimer = setTimeout(async function () {
      var seq = ++placeSeq;
      var result = await EW.api(urls.places + '?q=' + encodeURIComponent(q));
      if (seq !== placeSeq) return;
      if (result.success) renderPlaces(result.data, q);
      else showSheetError(result.error || 'Could not search places. Please try again.');
    }, 350);
  });
  el.areaFilter.addEventListener('keydown', function (event) {
    if (event.key === 'Enter' && places.length) { event.preventDefault(); chooseNext(0); }
    if (event.key === 'Escape' && el.areaFilter.value) { el.areaFilter.value = ''; resetPlaces(); }
  });
  el.placeResults.addEventListener('click', function (event) {
    var item = event.target.closest('[data-place]');
    if (item) chooseNext(Number(item.dataset.place));
  });
  function chooseNext(index) {
    var p = places[index];
    if (p) saveLocation(p.lat, p.lng, p.label, p.source);
  }
  el.sheet.addEventListener('hidden.bs.offcanvas', function () { el.areaFilter.value = ''; placeSeq++; resetPlaces(); });

  el.gps.addEventListener('click', function () {
    if (!navigator.geolocation) { showSheetError('Your browser does not support location. Please search for your area below.'); return; }
    var text = el.gps.querySelector('span');
    var icon = el.gps.querySelector('i');
    el.gps.disabled = true;
    text.textContent = 'Finding you...';
    icon.className = 'bi bi-arrow-repeat spin';
    navigator.geolocation.getCurrentPosition(function (pos) {
      saveLocation(pos.coords.latitude, pos.coords.longitude, '', 'gps').finally(reset);
    }, function (err) {
      showSheetError(err.code === 1 ? 'Location permission is off. Please search for your area below instead.' : 'We could not find your location. Please search for your area below.');
      reset();
    }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
    function reset() {
      el.gps.disabled = false;
      text.textContent = 'Use my current location';
      icon.className = 'bi bi-crosshair';
    }
  });

  /* ---------------------------------------------------------------- search */

  var searchTimer, searchSeq = 0;

  function closeResults() {
    el.searchResults.hidden = true;
    el.searchInput.setAttribute('aria-expanded', 'false');
  }

  function emptyMessage(payload) {
    if (payload.pincode) {
      if (payload.pincode.length < 6) return 'Keep typing: a pincode has 6 digits.';
      return 'No care centers found in or near pincode ' + esc(payload.pincode) + ' yet.';
    }
    return 'Nothing found for &ldquo;' + esc(payload.query) + '&rdquo;';
  }

  function renderResults(payload) {
    var results = payload.results;
    el.searchResults.innerHTML = results.length ? results.map(function (r) {
      var href = '/customer/partner/' + r.vendor_id + '/' + (r.type === 'service' ? '?s=' + r.id : '');
      return '<a class="search-item" role="option" href="' + href + '">' +
        '<span class="search-item__icon"><i class="bi ' + (r.type === 'vendor' ? 'bi-hospital' : 'bi-clipboard2-pulse') + '"></i></span>' +
        '<span class="search-item__body"><strong>' + esc(r.title) + '</strong><small>' + esc(r.subtitle) + (r.distance_km != null ? ' &middot; ' + km(r.distance_km) : '') + '</small></span>' +
        (r.price != null ? '<span class="search-item__price">' + rupee(r.price) + '</span>' : '') + '</a>';
    }).join('') : '<div class="search-empty">' + emptyMessage(payload) + '</div>';
    el.searchResults.hidden = false;
    el.searchInput.setAttribute('aria-expanded', 'true');
  }

  el.searchInput.addEventListener('input', function () {
    clearTimeout(searchTimer);
    var q = el.searchInput.value.trim();
    if (q.length < 2) { closeResults(); return; }
    searchTimer = setTimeout(async function () {
      var seq = ++searchSeq;
      var result = await EW.api(urls.search + '?q=' + encodeURIComponent(q));
      if (seq !== searchSeq) return;
      if (result.success) renderResults(result.data);
    }, 250);
  });
  el.searchInput.addEventListener('keydown', function (event) { if (event.key === 'Escape') closeResults(); });
  document.addEventListener('click', function (event) { if (!event.target.closest('.home-search')) closeResults(); });

  load();
})();
