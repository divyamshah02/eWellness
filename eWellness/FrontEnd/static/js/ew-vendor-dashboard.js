(function () {
  'use strict';
  const root = document.getElementById('dash');
  const esc = EW.esc;
  const V = EW.v;
  const detail = function (id) { return root.dataset.detailUrl.replace(/0\/?$/, id + '/'); };

  function card(a, cta) {
    return '<a class="v-card" href="' + detail(a.id) + '">' +
      '<div class="v-card__date"><b>' + esc(a.day) + '</b><small>' + esc(a.month) + '</small></div>' +
      '<div class="v-card__body"><strong>' + esc(a.services.slice(0, 2).join(', ') || a.category) + '</strong>' +
      '<span class="meta">' + esc(a.time) + ' &middot; ' + esc(a.patient_name) + '</span>' +
      (cta ? '<span class="v-card__cta">' + esc(cta) + '</span>' : '') + '</div>' +
      '<div class="v-card__side">' + V.badge(a.status_label, a.status) + '<span>' + EW.rupee(a.payable) + '</span></div></a>';
  }

  function kpi(label, value, icon, href, alert) {
    return '<a class="v-kpi' + (alert && Number(value) > 0 ? ' is-alert' : '') + '" href="' + href + '"><i class="bi ' + icon + '"></i>' +
      '<b>' + value + '</b><small>' + esc(label) + '</small></a>';
  }

  function render(d) {
    const s = d.stats;
    document.getElementById('dash-title').textContent = d.vendor.name;
    document.getElementById('dash-sub').textContent = d.vendor.category + ' partner \u00b7 ' + d.vendor.code;
    if (d.approval_status !== 'approved') {
      document.getElementById('dash-banner').innerHTML = '<div class="v-banner"><i class="bi bi-hourglass-split"></i><div>Your partner account is awaiting approval. Customers can see you once it is approved.</div></div>';
    }
    const A = root.dataset.appointmentsUrl, T = root.dataset.testsUrl, F = root.dataset.financeUrl;
    document.getElementById('dash-kpis').innerHTML =
      kpi('New requests', s.new, 'bi-inbox', A + '?tab=new', true) +
      kpi('Today', s.today, 'bi-calendar-day', A + '?tab=today') +
      kpi('Visit to mark', s.to_mark, 'bi-person-check', A + '?tab=to_mark', true) +
      kpi('Reports pending', s.reports_pending, 'bi-file-earmark-medical', A + '?tab=reports', true) +
      kpi('Earned this month', EW.rupee(s.earned_month), 'bi-graph-up-arrow', F) +
      kpi('To be settled', EW.rupee(s.unsettled), 'bi-wallet2', F);

    document.getElementById('dash-attention').innerHTML = d.attention.length
      ? d.attention.map(function (a) { return card(a, a.reason); }).join('')
      : V.empty('bi-check2-circle', 'You are all caught up.');
    document.getElementById('dash-today').innerHTML = d.schedule.length
      ? d.schedule.map(function (a) { return card(a); }).join('')
      : V.empty('bi-calendar-x', 'No appointments today.');

    const max = Math.max.apply(null, d.week.map(function (w) { return w.total; }).concat([1]));
    document.getElementById('dash-week').innerHTML = d.week.map(function (w, i) {
      const h = Math.round((w.total / max) * 100), done = w.total ? Math.round((w.completed / w.total) * 100) : 0;
      return '<div class="v-bar' + (i === d.week.length - 1 ? ' is-today' : '') + '"><b>' + w.total + '</b>' +
        '<div class="v-bar__col" style="height:' + Math.max(h, 3) + '%" title="' + w.completed + ' completed of ' + w.total + '"><span style="height:' + done + '%"></span></div>' +
        '<span>' + esc(w.label) + '</span></div>';
    }).join('');

    if (s.tests_pending) {
      document.getElementById('dash-banner').insertAdjacentHTML('beforeend',
        '<a class="v-banner" href="' + T + '?status=pending"><i class="bi bi-clipboard2-pulse"></i><div>' + s.tests_pending + ' test change(s) are waiting for approval.</div></a>');
    }
  }

  EW.api(root.dataset.api).then(function (res) {
    if (!res.success) {
      document.getElementById('dash-kpis').innerHTML = V.error(res.error);
      return;
    }
    render(res.data);
  });
})();
