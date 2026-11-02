(function () {
  'use strict';

  const EW = (window.EW = window.EW || {});

  EW.esc = function (value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };

  EW.rupee = function (value) {
    const n = Number(value || 0);
    return '\u20B9' + n.toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  };

  EW.km = function (value) {
    if (value == null) return '';
    return value < 1 ? '<1 km' : value + ' km';
  };

  EW.param = function (name) {
    return new URLSearchParams(window.location.search).get(name);
  };

  EW.toast = function (message) {
    let el = document.getElementById('ew-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'ew-toast';
      el.className = 'ew-toast';
      el.setAttribute('role', 'status');
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add('is-visible');
    clearTimeout(EW._toastTimer);
    EW._toastTimer = setTimeout(function () { el.classList.remove('is-visible'); }, 3200);
  };

  EW.setBusy = function (button, busy, label) {
    if (!button) return;
    if (busy) {
      button.dataset.label = button.innerHTML;
      button.disabled = true;
      button.innerHTML = '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>' + EW.esc(label || 'Please wait');
    } else {
      button.disabled = false;
      if (button.dataset.label) button.innerHTML = button.dataset.label;
    }
  };

  EW.schedulePicker = function (opts) {
    const state = { date: null, time: null, label: '' };
    let days = [];
    let slots = [];
    let seq = 0;

    function renderDates() {
      const scroll = opts.dateEl.scrollLeft;
      opts.dateEl.innerHTML = days.map(function (d) {
        const active = d.date === state.date;
        return '<button type="button" class="date-pill' + (active ? ' is-active' : '') + '" data-date="' + d.date + '"' +
          (d.open_slots ? '' : ' disabled') + ' aria-pressed="' + active + '">' +
          '<small>' + EW.esc(d.is_today ? 'Today' : d.weekday) + '</small><b>' + EW.esc(d.day) + '</b><em>' + EW.esc(d.month) + '</em></button>';
      }).join('');
      opts.dateEl.scrollLeft = scroll;
    }

    function renderSlots() {
      if (!slots.length) {
        opts.slotEl.innerHTML = '<div class="empty-state"><i class="bi bi-calendar-x"></i>No slots on this day. Please pick another date.</div>';
        return;
      }
      const order = [];
      const groups = {};
      slots.forEach(function (s) {
        if (!groups[s.period]) { groups[s.period] = []; order.push(s.period); }
        groups[s.period].push(s);
      });
      opts.slotEl.innerHTML = order.map(function (period) {
        return '<div class="slot-group"><h3>' + EW.esc(period) + '</h3><div class="slot-grid">' + groups[period].map(function (s) {
          const active = s.time === state.time;
          return '<button type="button" class="slot-btn' + (active ? ' is-active' : '') + '" data-time="' + s.time + '" data-label="' + EW.esc(s.label) + '"' +
            (s.available ? '' : ' disabled') + (s.current ? ' title="Current appointment time"' : '') + ' aria-pressed="' + active + '">' +
            EW.esc(s.label) + (s.current ? '<small class="d-block">Current</small>' : '') + '</button>';
        }).join('') + '</div></div>';
      }).join('');
    }

    async function load(date) {
      const mine = ++seq;
      opts.slotEl.innerHTML = '<div class="skeleton" style="height:120px"></div>';
      const params = new URLSearchParams({ vendor_id: opts.vendorId });
      if (date) params.set('date', date);
      if (opts.appointmentId) params.set('appointment_id', opts.appointmentId);
      const res = await EW.api(opts.url + '?' + params.toString());
      if (mine !== seq) return;
      if (!res.success) {
        opts.slotEl.innerHTML = '<div class="empty-state"><i class="bi bi-wifi-off"></i>' + EW.esc(res.error || 'Could not load available slots.') + '</div>';
        return;
      }
      days = res.data.days;
      slots = res.data.slots;
      state.date = res.data.selected_date;
      state.time = null;
      state.label = '';
      renderDates();
      renderSlots();
      if (opts.onChange) opts.onChange(state);
    }

    opts.dateEl.addEventListener('click', function (e) {
      const btn = e.target.closest('.date-pill');
      if (btn && !btn.disabled && btn.dataset.date !== state.date) load(btn.dataset.date);
    });
    opts.slotEl.addEventListener('click', function (e) {
      const btn = e.target.closest('.slot-btn');
      if (!btn || btn.disabled) return;
      state.time = btn.dataset.time;
      state.label = btn.dataset.label;
      renderSlots();
      if (opts.onChange) opts.onChange(state);
    });

    return { state: state, load: load };
  };

  EW.directionsUrl = function (vendor) {
    if (vendor && vendor.latitude != null && vendor.longitude != null) {
      return 'https://www.google.com/maps/dir/?api=1&destination=' + vendor.latitude + ',' + vendor.longitude;
    }
    return 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent((vendor && (vendor.name + ' ' + (vendor.address || ''))) || '');
  };
})();
