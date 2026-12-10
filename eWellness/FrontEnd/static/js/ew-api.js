/* Shared fetch helper for every "-api" endpoint. Sends the session cookie and the CSRF token. */
window.EW = window.EW || {};

EW.getCookie = function (name) {
  const match = document.cookie.split('; ').find(function (row) { return row.indexOf(name + '=') === 0; });
  return match ? decodeURIComponent(match.split('=').slice(1).join('=')) : '';
};

EW.api = async function (url, options) {
  const opts = options || {};
  const method = (opts.method || 'GET').toUpperCase();
  const headers = { Accept: 'application/json', 'X-CSRFToken': EW.getCookie('csrftoken') };
  let body;
  if (opts.data instanceof FormData) {
    body = opts.data;
  } else if (opts.data !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(opts.data);
  }

  let response;
  try {
    response = await fetch(url, { method: method, headers: headers, body: body, credentials: 'same-origin' });
  } catch (networkError) {
    return { success: false, error: 'No internet connection. Please check your network and try again.', httpStatus: 0 };
  }

  let json = null;
  try { json = await response.json(); } catch (parseError) { /* non JSON body */ }
  if (!json) json = { success: false, error: 'Unexpected response from the server.' };
  json.httpStatus = response.status;

  if (json.user_not_logged_in && !opts.skipAuthRedirect) {
    window.location.href = '/login/?next=' + encodeURIComponent(window.location.pathname);
  }
  if (json.passcode_required && !opts.skipAuthRedirect) {
    window.location.href = '/passcode/?next=' + encodeURIComponent(window.location.pathname + window.location.search);
  }
  return json;
};

// PAYMENT TAB SWITCH. This is the only place to change it.
//   false: payment opens in the same tab, and the customer lands on the confirmation page in that tab.
//   true:  payment opens in a new tab; the tab that started the booking follows along once it is paid, and the
//          payment tab closes itself (ew-pay.js reads this same value).
// The open_tab=true query parameter and the payment token are sent either way.
EW.OPEN_NEW_TAB = false;

// The original tab follows along once the payment is confirmed (only when EW.OPEN_NEW_TAB is on).
EW.payUrl = function (url) {
  if (!url) return url;
  const target = new URL(url, window.location.origin);
  target.searchParams.set('open_tab', 'true');
  return target.toString();
};

// Call this straight from the click, before any await, so the browser does not treat the tab as a blocked popup.
// Same tab mode needs no reserved tab, so this returns null and nothing is opened.
EW.reserveTab = function () {
  if (!EW.OPEN_NEW_TAB) return null;
  const tab = window.open('', '_blank');
  if (tab) { try { tab.opener = null; } catch (ignored) { /* cross origin */ } }
  return tab;
};

// Returns true only when the payment really opened in a new tab (callers use it to show the "new tab" hint).
EW.goToPayment = function (url, tab) {
  const target = EW.payUrl(url);
  if (!EW.OPEN_NEW_TAB) {
    window.location.href = target;
    return false;
  }
  EW.awaitingPayment = true;
  if (tab && !tab.closed) {
    tab.location.href = target;
    tab.focus();
    return true;
  }
  const fresh = window.open(target, '_blank');
  if (fresh) return true;
  window.location.href = target;
  return false;
};

document.addEventListener('click', function (event) {
  const link = event.target.closest && event.target.closest('a[data-pay-link]');
  if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  EW.goToPayment(link.getAttribute('href'));
});

(function () {
  if (!('BroadcastChannel' in window)) {
    EW.announcePaid = function (redirect, done) { done(false); };
    return;
  }
  const channel = new BroadcastChannel('ew-payment');
  let waiting = null;
  channel.onmessage = function (event) {
    const message = event.data || {};
    if (message.type === 'ack' && waiting) { waiting(true); return; }
    if (message.type === 'paid' && message.redirect && EW.awaitingPayment && !document.getElementById('pay')) {
      channel.postMessage({ type: 'ack' });
      window.location.href = message.redirect;
    }
  };
  // Tells the tab that opened the payment where to go. Resolves true when that tab answered.
  EW.announcePaid = function (redirect, done) {
    let settled = false;
    const settle = function (answered) {
      if (settled) return;
      settled = true;
      waiting = null;
      done(answered);
    };
    waiting = settle;
    channel.postMessage({ type: 'paid', redirect: redirect });
    setTimeout(function () { settle(false); }, 700);
  };
})();
