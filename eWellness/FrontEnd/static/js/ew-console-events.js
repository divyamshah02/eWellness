(function () {
  const root = document.getElementById('page');
  const api = root.dataset.api;
  const bookApi = root.dataset.bookApi;
  const canFinance = root.dataset.finance === '1';
  const esc = EW.esc;
  const filters = document.getElementById('filters');
  const listEl = document.getElementById('list');
  const pagerEl = document.getElementById('pager');
  let opts = { types: [], modes: [], statuses: [], registration_statuses: [], vendors: [] };
  let page = 1;
  let detailModal = null;

  const rupee = function (v) { return EW.rupee(v || 0); };
  const pad = function (n) { return String(n).padStart(2, '0'); };
  function toLocalInput(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + 'T' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }

  // ------------------------------------------------------------ events list
  function buildFilters() {
    filters.innerHTML =
      C.search('Title, code, city, speaker or vendor') +
      C.sel('when', 'When', '<option value="">Any time</option><option value="upcoming">Upcoming</option><option value="past">Past</option>') +
      C.sel('status', 'Status', C.options(opts.statuses)) +
      C.sel('event_type', 'Type', C.options(opts.types)) +
      C.sel('mode', 'Mode', C.options(opts.modes)) +
      C.sel('is_paid', 'Pricing', '<option value="">All</option><option value="1">Paid</option><option value="0">Free</option>') +
      C.sel('vendor_id', 'Vendor', C.options(opts.vendors, 'id', 'name')) +
      C.dateF('date_from', 'From') + C.dateF('date_to', 'To') + C.resetBtn();
    C.bindFilters(filters, function () { page = 1; loadEvents(); });
  }

  async function loadEvents() {
    listEl.innerHTML = C.skeleton(240);
    const res = await C.get(api, 'list', Object.assign({ page: page }, C.readFilters(filters)));
    if (!res.success) { listEl.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const d = res.data;
    document.getElementById('list-title').textContent = 'Events (' + d.total + ')';
    listEl.innerHTML = C.table([
      { label: 'Event', render: function (r) { return '<b>' + esc(r.title) + '</b><br><small class="text-muted">' + esc(r.code) + ' / ' + esc(r.event_type_label) + '</small>'; } },
      { label: 'When', render: function (r) { return esc(r.when_label) + '<br><small class="text-muted">' + esc(r.mode_label) + (r.city ? ' / ' + esc(r.city) : '') + '</small>'; } },
      { label: 'Vendor', render: function (r) { return esc(r.vendor_name || '-'); } },
      { label: 'Pricing', render: function (r) { return r.is_paid ? C.badge('paid', 'Paid ' + rupee(r.payable_amount)) : C.badge('free', 'Free'); } },
      { label: 'Seats', render: function (r) { return esc(r.registered + (r.capacity ? ' / ' + r.capacity : '')); } },
      { label: 'Collected', num: true, render: function (r) { return r.is_paid ? rupee(r.collected) : '-'; } },
      { label: 'Status', render: function (r) { return C.badge(r.status, r.status_label); } },
    ], d.rows, { rowKey: 'id', empty: 'No events match these filters.' });
    pagerEl.innerHTML = C.pager(d, 'events');
  }

  listEl.addEventListener('click', function (e) {
    const row = e.target.closest('[data-row]');
    if (row) openDetail(Number(row.dataset.row));
  });
  pagerEl.addEventListener('click', function (e) {
    const b = e.target.closest('[data-page]');
    if (b && !b.disabled) { page = Number(b.dataset.page); loadEvents(); }
  });

  // ------------------------------------------------------------ create / edit
  function eventSpecs(ev) {
    ev = ev || {};
    const yes = function (v, d) { return v == null ? d : v; };
    return [
      { heading: 'About the event' },
      { name: 'title', label: 'Title', required: true, full: true, value: ev.title },
      { name: 'event_type', label: 'Type', type: 'select', options: opts.types, value: ev.event_type },
      { name: 'mode', label: 'Mode', type: 'select', options: opts.modes, value: ev.mode },
      { name: 'short_description', label: 'Short description', full: true, value: ev.short_description, max: 255 },
      { name: 'description', label: 'Full description', type: 'textarea', full: true, value: ev.description },
      { name: 'speaker_name', label: 'Speaker or host', value: ev.speaker_name },
      { name: 'speaker_bio', label: 'Speaker bio', value: ev.speaker_bio },
      { heading: 'Schedule and place' },
      { name: 'start_datetime', label: 'Starts', type: 'datetime-local', required: true, value: toLocalInput(ev.start) },
      { name: 'end_datetime', label: 'Ends', type: 'datetime-local', required: true, value: toLocalInput(ev.end) },
      { name: 'registration_deadline', label: 'Registration closes', type: 'datetime-local', value: toLocalInput(ev.registration_deadline), help: 'Optional. Leave empty to allow registration until the event ends.' },
      { name: 'capacity', label: 'Seats', type: 'number', value: ev.capacity, help: 'Leave empty for unlimited.' },
      { name: 'venue_name', label: 'Venue name', value: ev.venue_name },
      { name: 'city', label: 'City', value: ev.city },
      { name: 'venue_address', label: 'Venue address', full: true, value: ev.venue_address },
      { name: 'meeting_link', label: 'Online meeting link', full: true, value: ev.meeting_link, help: 'Shown to registered customers only.' },
      { heading: 'Vendor and pricing' },
      { name: 'vendor_id', label: 'Vendor who runs the event', type: 'select', value: ev.vendor_id || '',
        options: [{ value: '', label: 'No vendor' }].concat(opts.vendors.map(function (v) { return { value: v.id, label: v.name + (v.city ? ' (' + v.city + ')' : '') }; })) },
      { name: 'is_paid', label: 'Customer pricing', type: 'select', value: ev.is_paid ? '1' : '0',
        options: [{ value: '0', label: 'Free for customers' }, { value: '1', label: 'Paid by customers' }] },
      { name: 'price', label: 'Price per person (Rs)', type: 'number', step: '0.01', value: ev.price, help: 'The amount the customer sees.' },
      { name: 'gst_percent', label: 'GST %', type: 'number', step: '0.01', value: yes(ev.gst_percent, 18) },
      { name: 'price_includes_gst', label: 'Price already includes GST (otherwise GST is added on top)', type: 'checkbox', full: true, value: yes(ev.price_includes_gst, false) },
      { name: 'vendor_fixed_cost', label: 'Fixed fee we pay the vendor (Rs)', type: 'number', step: '0.01', value: ev.vendor_fixed_cost, help: 'Free events only. Creates a payable invoice for the accounts team.' },
      { name: 'vendor_cost_per_participant', label: 'Vendor fee per participant (Rs)', type: 'number', step: '0.01', value: ev.vendor_cost_per_participant, help: 'Used to estimate the vendor payout.' },
      { name: 'allow_waitlist', label: 'Allow a waiting list when full', type: 'checkbox', value: yes(ev.allow_waitlist, false) },
      { name: 'track_attendance', label: 'Track attendance', type: 'checkbox', value: yes(ev.track_attendance, true) },
    ];
  }

  function openEventForm(ev, after) {
    C.formModal(ev ? 'Edit event' : 'New event', eventSpecs(ev), function (data) {
      if (ev) data.id = ev.id;
      return C.post(api, 'save', data);
    }, {
      size: 'modal-xl', cta: ev ? 'Save changes' : 'Create event',
      onOpen: function (form) {
        const toggle = function () {
          const paid = form.elements.is_paid.value === '1';
          [form.elements.price, form.elements.price_includes_gst].forEach(function (el) { el.closest('div').classList.toggle('d-none', !paid); });
          form.elements.vendor_fixed_cost.closest('div').classList.toggle('d-none', paid);
        };
        form.elements.is_paid.addEventListener('change', toggle);
        toggle();
      },
      onDone: function (data) {
        EW.toast(ev ? 'Event updated.' : 'Event created as a draft. Publish it when it is ready.');
        loadEvents();
        if (after) after(data);
        else if (!ev) openDetail(data.id);
      },
    });
  }
  document.getElementById('new-event').addEventListener('click', function () { openEventForm(null); });

  // ------------------------------------------------------------ event detail
  async function openDetail(id, keepModal) {
    if (!keepModal) {
      if (detailModal) detailModal.hide();
      detailModal = C.modal('Event', C.skeleton(320), { size: 'modal-xl', onClose: function () { detailModal = null; } });
    }
    const [ev, regs] = await Promise.all([C.get(api, 'detail', { event_id: id }), C.get(api, 'registrations', { event_id: id, page_size: 100 })]);
    if (!detailModal) return;
    if (!ev.success) { detailModal.setBody(C.empty(ev.error, 'bi-exclamation-circle')); return; }
    renderDetail(ev.data, regs.success ? regs.data.rows : []);
  }

  function statusButtons(ev) {
    const out = [];
    if (ev.status === 'draft') out.push(['published', 'Publish', 'bi-megaphone']);
    if (ev.status === 'published') { out.push(['completed', 'Mark completed', 'bi-check2-circle']); out.push(['draft', 'Unpublish', 'bi-eye-slash']); }
    if (ev.status !== 'cancelled' && ev.status !== 'completed') out.push(['cancelled', 'Cancel event', 'bi-x-circle']);
    return out.map(function (b) {
      return '<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-status="' + b[0] + '"><i class="bi ' + b[2] + '"></i> ' + b[1] + '</button>';
    }).join('');
  }

  function accountsBlock(ev) {
    const a = ev.accounts;
    const cards = [
      { label: 'Collected (incl. GST)', value: rupee(a.collected_total), note: a.paid_registrations + ' paid registration(s)' },
      { label: 'Base amount', value: rupee(a.collected_base) },
      { label: 'GST collected', value: rupee(a.collected_gst) },
      { label: 'Vendor cost (expected)', value: rupee(a.vendor_cost_expected) },
      { label: 'Payable to vendor', value: rupee(a.expense_payable), alert: a.expense_payable > 0 },
      { label: 'Settled to vendor', value: rupee(a.expense_settled) },
    ];
    const expenses = a.expenses.length ? C.table([
      { label: 'Invoice', render: function (x) { return '<b>' + esc(x.invoice_no) + '</b><br><small class="text-muted">' + esc(x.description) + '</small>'; } },
      { label: 'Vendor', render: function (x) { return esc(x.vendor_name); } },
      { label: 'Base', num: true, render: function (x) { return rupee(x.base_amount); } },
      { label: 'GST', num: true, render: function (x) { return rupee(x.gst_amount); } },
      { label: 'Total', num: true, render: function (x) { return '<b>' + rupee(x.total_amount) + '</b>'; } },
      { label: 'Status', render: function (x) { return C.badge(x.status, x.status_label); } },
      { label: '', render: function (x) {
        return '<a class="c-btn c-btn--ghost c-btn--sm" target="_blank" rel="noopener" href="/' + api + '/invoice/?expense_id=' + x.id + '"><i class="bi bi-receipt"></i> Invoice</a> ' +
          (x.status === 'unpaid' ? '<button type="button" class="c-btn c-btn--sm" data-expense-paid="' + x.id + '">Mark paid</button>' : '');
      } },
    ], a.expenses) : '<p class="text-muted small mb-0">No vendor payables yet.</p>';
    return '<h3 class="c-section">Accounts</h3>' + C.kpis(cards) +
      '<div class="d-flex justify-content-between align-items-center mt-3 mb-2"><b>Vendor payables</b>' +
      '<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-new-expense><i class="bi bi-plus-lg"></i> Raise payable</button></div>' + expenses;
  }

  function regActions(r) {
    const out = [];
    if (r.status === 'pending_payment') out.push('<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-send="' + r.id + '"><i class="bi bi-envelope"></i> Email link</button>');
    if (r.status === 'registered' || r.status === 'attended' || r.status === 'no_show') {
      out.push('<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-attend="' + r.id + '" data-v="1">Attended</button>');
      out.push('<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-attend="' + r.id + '" data-v="0">No show</button>');
    }
    if (r.status !== 'cancelled') out.push('<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-cancel="' + r.id + '" data-paid="' + (r.payment_status === 'paid' ? 1 : 0) + '">Cancel</button>');
    return out.join(' ');
  }

  function renderDetail(ev, regs) {
    detailModal.el.querySelector('.modal-title').textContent = ev.title;
    detailModal.ev = ev;
    const regTable = C.table([
      { label: 'Customer', render: function (r) { return '<b>' + esc(r.customer_name) + '</b><br><small class="text-muted">' + esc(r.mobile) + (r.booked_by ? ' / booked by ' + esc(r.booked_by) : '') + '</small>'; } },
      { label: 'Ref', render: function (r) { return esc(r.ref); } },
      { label: 'People', num: true, render: function (r) { return r.participants; } },
      { label: 'Amount', num: true, render: function (r) { return ev.is_paid ? rupee(r.amount) : '-'; } },
      { label: 'Status', render: function (r) { return C.badge(r.status, r.status_label) + (ev.is_paid ? '<br>' + C.badge(r.payment_status, r.payment_label) : ''); } },
      { label: '', render: regActions },
    ], regs, { empty: 'Nobody has registered yet.' });

    detailModal.setBody(
      '<div class="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-3"><div>' +
      C.badge(ev.status, ev.status_label) + ' ' + (ev.is_paid ? C.badge('paid', 'Paid ' + rupee(ev.payable_amount)) : C.badge('free', 'Free for customers')) + '</div>' +
      '<div class="d-flex flex-wrap gap-2">' + statusButtons(ev) +
      '<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-edit><i class="bi bi-pencil"></i> Edit</button>' +
      '<button type="button" class="c-btn c-btn--ghost c-btn--sm" data-delete><i class="bi bi-trash"></i> Delete</button></div></div>' +
      C.dl([
        ['Event code', ev.code], ['When', ev.when_label], ['Type', ev.event_type_label + ' / ' + ev.mode_label],
        ['Vendor', ev.vendor_name || 'None'], ['Venue', [ev.venue_name, ev.city].filter(Boolean).join(', ') || '-'],
        ['Seats', ev.registered + (ev.capacity ? ' of ' + ev.capacity + ' taken' : ' registered (unlimited)')],
        ['Speaker', ev.speaker_name || '-'], ['Meeting link', ev.meeting_link || '-'],
      ]) +
      '<div class="d-flex justify-content-between align-items-center mt-4 mb-2"><h3 class="c-section mb-0">Registrations</h3>' +
      '<button type="button" class="c-btn c-btn--sm" data-register' + (ev.status !== 'published' ? ' disabled title="Publish the event first"' : '') + '><i class="bi bi-person-plus"></i> Register a customer</button></div>' +
      regTable + (canFinance ? accountsBlock(ev) : ''));
  }

  document.addEventListener('click', async function (e) {
    if (!detailModal || !detailModal.el.contains(e.target)) return;
    const ev = detailModal.ev;
    const t = e.target.closest('button, a');
    if (!t || !ev) return;
    const refresh = function () { loadEvents(); return openDetail(ev.id, true); };

    if (t.dataset.status) {
      if (t.dataset.status === 'cancelled' && !window.confirm('Cancel this event? All active registrations and open payment links will be cancelled.')) return;
      const res = await C.post(api, 'status', { status: t.dataset.status }, { event_id: ev.id });
      EW.toast(res.success ? 'Event updated.' : res.error);
      if (res.success) refresh();
    } else if (t.hasAttribute('data-edit')) {
      openEventForm(ev, function () { openDetail(ev.id, true); });
    } else if (t.hasAttribute('data-delete')) {
      if (!window.confirm('Delete this event? Events with paid registrations cannot be deleted.')) return;
      const res = await C.post(api, 'delete', {}, { event_id: ev.id });
      EW.toast(res.success ? 'Event deleted.' : res.error);
      if (res.success) { detailModal.hide(); loadEvents(); }
    } else if (t.hasAttribute('data-register')) {
      openRegister(ev, refresh);
    } else if (t.dataset.send) {
      EW.setBusy(t, true, 'Sending');
      const res = await C.post(api, 'send-link', {}, { registration_id: t.dataset.send });
      EW.setBusy(t, false);
      EW.toast(res.success ? (res.data.delivered ? 'Payment link emailed.' : 'Link created. Email is not configured, so copy it manually.') : res.error);
    } else if (t.dataset.attend) {
      const res = await C.post(api, 'attendance', { attended: t.dataset.v === '1' }, { registration_id: t.dataset.attend });
      EW.toast(res.success ? 'Attendance saved.' : res.error);
      if (res.success) refresh();
    } else if (t.dataset.cancel) {
      const refunded = t.dataset.paid === '1';
      C.prompt('Cancel registration', [
        { name: 'reason', label: 'Reason', type: 'textarea', full: true, required: true },
        refunded ? { name: 'refunded', label: 'Mark the payment as refunded', type: 'checkbox', full: true } : { heading: '' },
      ].filter(function (s) { return s.name; }), 'Cancel registration', function (data) {
        return C.post(api, 'cancel-registration', data, { registration_id: t.dataset.cancel });
      }, refresh);
    } else if (t.dataset.expensePaid) {
      if (!window.confirm('Mark this payable as paid to the vendor?')) return;
      const res = await C.post(api, 'expense-paid', {}, { expense_id: t.dataset.expensePaid });
      EW.toast(res.success ? 'Marked as paid.' : res.error);
      if (res.success) refresh();
    } else if (t.hasAttribute('data-new-expense')) {
      C.formModal('Raise vendor payable', [
        { name: 'description', label: 'Description', full: true, value: 'Vendor fee for ' + ev.title },
        { name: 'base_amount', label: 'Amount before GST (Rs)', type: 'number', step: '0.01', required: true,
          value: ev.accounts.vendor_cost_expected || '' },
        { name: 'gst_percent', label: 'GST %', type: 'number', step: '0.01', value: ev.gst_percent },
        { name: 'vendor_invoice_number', label: 'Vendor invoice number' },
        { name: 'vendor_invoice_date', label: 'Vendor invoice date', type: 'date' },
      ], function (data) { data.vendor_id = ev.vendor_id; return C.post(api, 'create-expense', data, { event_id: ev.id }); },
      { size: 'modal-md', cta: 'Create payable', onDone: refresh });
    }
  });

  // ------------------------------------------------------------ register a customer (on their behalf)
  function openRegister(ev, onDone) {
    let timer = null;
    const m = C.modal('Register a customer for ' + ev.title, '', { size: 'modal-lg', onClose: function () { clearInterval(timer); onDone(); } });
    const body = m.body;

    function searchStep() {
      body.innerHTML =
        '<p class="text-muted small">Search by mobile number, name, email or customer ID. Details are shown only after the customer confirms their first and last name.</p>' +
        '<form class="b-search d-flex gap-2" id="r-form" role="search"><input type="search" class="form-control" id="r-q" placeholder="Mobile number, name, email or customer ID" aria-label="Search customer">' +
        '<button class="c-btn" type="submit"><i class="bi bi-search"></i></button></form><div id="r-out" class="mt-3"></div>';
      const out = document.getElementById('r-out');
      document.getElementById('r-form').addEventListener('submit', async function (e) {
        e.preventDefault();
        out.innerHTML = C.skeleton(80);
        const res = await C.get(bookApi, 'customers', { q: document.getElementById('r-q').value });
        if (!res.success) { out.innerHTML = '<div class="c-note c-note--warn">' + esc(res.error) + '</div>'; return; }
        const list = res.data.customers;
        out.innerHTML = list.length ? '<div class="b-list">' + list.map(function (c) {
          return '<button type="button" class="b-person" data-id="' + c.id + '"><span class="b-avatar">' + esc(c.initial) + '</span><span class="b-person__txt"><b>' +
            esc(c.mobile_masked) + '</b><small>' + esc([c.customer_id, c.city, c.name_hint ? 'Name starts ' + c.name_hint : 'Name not on file'].filter(Boolean).join(' / ')) +
            '</small></span><i class="bi bi-chevron-right"></i></button>';
        }).join('') + '</div>' : C.empty('No customer found. Ask them to register in the app first.', 'bi-person-x');
      });
      out.addEventListener('click', function (e) {
        const b = e.target.closest('[data-id]');
        if (b) verifyStep(Number(b.dataset.id));
      });
      document.getElementById('r-q').focus();
    }

    function verifyStep(id) {
      body.innerHTML = '<h3 class="c-section">Confirm the customer</h3><p class="text-muted small">Ask the caller for their first and last name and enter it exactly as they say it.</p>' +
        '<div id="v-err" class="c-note c-note--warn d-none"></div><form class="c-form" id="v-form" novalidate>' +
        C.fieldHtml({ name: 'first_name', label: 'First name', required: true }) + C.fieldHtml({ name: 'last_name', label: 'Last name', required: true }) +
        '<div class="c-full d-flex gap-2"><button type="submit" class="c-btn" id="v-go">Verify</button><button type="button" class="c-btn c-btn--ghost" id="v-back">Back</button></div></form>';
      const form = document.getElementById('v-form');
      document.getElementById('v-back').addEventListener('click', searchStep);
      form.addEventListener('submit', async function (e) {
        e.preventDefault();
        const btn = document.getElementById('v-go');
        EW.setBusy(btn, true, 'Checking');
        const res = await C.post(bookApi, 'verify', C.readForm(form), { customer_id: id });
        EW.setBusy(btn, false);
        if (!res.success) { const err = document.getElementById('v-err'); err.textContent = res.error; err.classList.remove('d-none'); return; }
        confirmStep(res.data);
      });
    }

    function confirmStep(customer) {
      const total = ev.is_paid ? 'Total: <b id="c-total">' + rupee(ev.payable_amount) + '</b> for 1 person' : 'This event is free for the customer.';
      body.innerHTML = '<h3 class="c-section">Customer verified</h3>' +
        C.dl([['Name', customer.full_name], ['Customer ID', customer.customer_id], ['Mobile', customer.mobile], ['Email', customer.email || 'Not on file']]) +
        '<div id="c-err" class="c-note c-note--warn d-none"></div><form class="c-form" id="c-form" novalidate>' +
        C.fieldHtml({ name: 'participants', label: 'Number of participants', type: 'number', value: 1 }) +
        C.fieldHtml({ name: 'notes', label: 'Notes (optional)' }) +
        '</form><p class="mt-2">' + total + '</p>' +
        (ev.is_paid ? '<div class="c-note">A secure payment link will be created. The seat is confirmed once the customer pays.</div>' : '') +
        '<div class="d-flex gap-2"><button type="button" class="c-btn" id="c-go">' + (ev.is_paid ? 'Create payment link' : 'Register customer') + '</button>' +
        '<button type="button" class="c-btn c-btn--ghost" id="c-back">Back</button></div>';
      const form = document.getElementById('c-form');
      form.elements.participants.addEventListener('input', function () {
        const n = Math.max(1, Math.min(10, Number(form.elements.participants.value) || 1));
        const t = document.getElementById('c-total');
        if (t) t.parentElement.innerHTML = 'Total: <b id="c-total">' + rupee(ev.payable_amount * n) + '</b> for ' + n + ' ' + (n === 1 ? 'person' : 'people');
      });
      document.getElementById('c-back').addEventListener('click', searchStep);
      document.getElementById('c-go').addEventListener('click', async function () {
        const btn = this;
        EW.setBusy(btn, true, 'Saving');
        const res = await C.post(api, 'register', C.readForm(form), { event_id: ev.id, customer_id: customer.id });
        EW.setBusy(btn, false);
        if (!res.success) { const err = document.getElementById('c-err'); err.textContent = res.error; err.classList.remove('d-none'); return; }
        resultStep(customer, res.data);
      });
    }

    function resultStep(customer, data) {
      const reg = data.registration;
      if (reg.status !== 'pending_payment') {
        body.innerHTML = '<div class="c-note c-note--ok"><b>' + (reg.status === 'waitlisted' ? 'Added to the waiting list.' : 'Customer registered.') + '</b><br>Reference ' +
          esc(reg.ref) + (customer.email && reg.status === 'registered' ? '. A confirmation email has been sent.' : '.') + '</div>' +
          '<button type="button" class="c-btn" data-bs-dismiss="modal">Done</button>';
        return;
      }
      body.innerHTML = '<div class="c-note c-note--ok"><b>Payment link ready</b><br>Amount ' + rupee(reg.amount) + ' / reference ' + esc(reg.ref) + '</div>' +
        '<label class="mb-1" for="p-url">Share this link with the customer</label>' +
        '<div class="d-flex gap-2 mb-2"><input class="form-control" id="p-url" readonly value="' + esc(data.pay_url) + '"><button type="button" class="c-btn" id="p-copy">Copy</button></div>' +
        '<div class="d-flex gap-2 flex-wrap mb-3"><button type="button" class="c-btn c-btn--ghost" id="p-mail"' + (customer.email ? '' : ' disabled') + '><i class="bi bi-envelope"></i> Email link</button>' +
        (customer.email ? '' : '<small class="text-muted align-self-center">No email on file.</small>') + '</div>' +
        '<div id="p-state" class="c-note"><i class="bi bi-hourglass-split"></i> Waiting for payment...</div>';
      document.getElementById('p-copy').addEventListener('click', function () {
        navigator.clipboard.writeText(data.pay_url).then(function () { EW.toast('Link copied.'); });
      });
      document.getElementById('p-mail').addEventListener('click', async function () {
        EW.setBusy(this, true, 'Sending');
        const res = await C.post(api, 'send-link', {}, { registration_id: reg.id });
        EW.setBusy(this, false);
        EW.toast(res.success ? (res.data.delivered ? 'Payment link emailed.' : 'Email is not configured. Please copy the link.') : res.error);
      });
      timer = setInterval(async function () {
        const res = await C.get(api, 'payment-status', { registration_id: reg.id });
        if (!res.success) return;
        const box = document.getElementById('p-state');
        if (!box) { clearInterval(timer); return; }
        if (res.data.state === 'paid') {
          clearInterval(timer);
          box.className = 'c-note c-note--ok';
          box.innerHTML = '<i class="bi bi-check-circle"></i> Payment received. The registration is confirmed.';
        } else if (res.data.state === 'expired' || res.data.state === 'cancelled') {
          clearInterval(timer);
          box.className = 'c-note c-note--warn';
          box.textContent = 'This payment link is no longer active.';
        }
      }, 4000);
    }

    searchStep();
  }

  // ------------------------------------------------------------ accounts tab
  const accFilters = document.getElementById('acc-filters');
  let accountsLoaded = false;

  function buildAccFilters() {
    accFilters.innerHTML = C.sel('is_paid', 'Event type', '<option value="">All</option><option value="1">Paid</option><option value="0">Free</option>') +
      C.dateF('date_from', 'From') + C.dateF('date_to', 'To') + C.resetBtn();
    C.bindFilters(accFilters, loadAccounts);
  }

  async function loadAccounts() {
    const params = C.readFilters(accFilters);
    document.getElementById('acc-csv').href = '/' + api + '/accounts-csv/' + C.qs(params);
    const list = document.getElementById('acc-list');
    list.innerHTML = C.skeleton(200);
    const res = await C.get(api, 'accounts', params);
    if (!res.success) { list.innerHTML = C.empty(res.error, 'bi-exclamation-circle'); return; }
    const t = res.data.totals;
    document.getElementById('acc-kpis').innerHTML = C.kpis([
      { label: 'Collected (incl. GST)', value: rupee(t.collected_total) }, { label: 'Base amount', value: rupee(t.collected_base) },
      { label: 'GST collected', value: rupee(t.collected_gst) }, { label: 'Payable to vendors', value: rupee(t.expense_payable), alert: t.expense_payable > 0 },
      { label: 'Settled to vendors', value: rupee(t.expense_settled) },
    ]);
    list.innerHTML = C.table([
      { label: 'Event', render: function (r) { return '<b>' + esc(r.title) + '</b><br><small class="text-muted">' + esc(r.code) + ' / ' + esc(r.vendor_name || 'No vendor') + '</small>'; } },
      { label: 'Type', render: function (r) { return r.kind === 'paid' ? C.badge('paid', 'Paid') : C.badge('free', 'Free'); } },
      { label: 'Paid regs', num: true, render: function (r) { return r.paid_registrations + ' (' + r.paid_participants + ' people)'; } },
      { label: 'Collected', num: true, render: function (r) { return rupee(r.collected_total); } },
      { label: 'Base', num: true, render: function (r) { return rupee(r.collected_base); } },
      { label: 'GST', num: true, render: function (r) { return rupee(r.collected_gst); } },
      { label: 'Payable', num: true, render: function (r) { return rupee(r.expense_payable); } },
      { label: 'Settled', num: true, render: function (r) { return rupee(r.expense_settled); } },
    ], res.data.rows, { rowKey: 'id', empty: 'No published events in this period.' });
  }
  document.getElementById('acc-list').addEventListener('click', function (e) {
    const row = e.target.closest('[data-row]');
    if (row) openDetail(Number(row.dataset.row));
  });

  C.tabs(document.getElementById('tabs'), function (tab) {
    document.getElementById('panel-events').classList.toggle('d-none', tab !== 'events');
    document.getElementById('panel-accounts').classList.toggle('d-none', tab !== 'accounts');
    document.getElementById('new-event').classList.toggle('d-none', tab !== 'events');
    if (tab === 'accounts' && !accountsLoaded) { accountsLoaded = true; buildAccFilters(); loadAccounts(); }
  });

  // ------------------------------------------------------------ boot
  (async function init() {
    if (canFinance) document.getElementById('tab-accounts').classList.remove('d-none');
    const res = await C.get(api, 'options');
    if (res.success) opts = res.data;
    buildFilters();
    loadEvents();
  })();
})();
