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
