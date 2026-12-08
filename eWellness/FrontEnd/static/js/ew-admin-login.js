(function () {
  'use strict';

  var root = document.getElementById('auth-root');
  var loginUrl = root.dataset.loginUrl;
  var nextUrl = root.dataset.next || '';

  var form = document.getElementById('admin-form');
  var mobileInput = document.getElementById('mobile-input');
  var mobileField = document.getElementById('mobile-field');
  var passwordInput = document.getElementById('password-input');
  var passwordField = document.getElementById('password-field');
  var toggle = document.getElementById('toggle-password');
  var loginBtn = document.getElementById('login-btn');
  var errorBox = document.getElementById('login-error');
  var noPassword = document.getElementById('no-password');
  var steps = { login: document.getElementById('step-login'), success: document.getElementById('step-success') };

  function show(name) {
    Object.keys(steps).forEach(function (key) { steps[key].classList.toggle('is-active', key === name); });
  }

  function setError(message) {
    errorBox.classList.toggle('is-visible', !!message);
    errorBox.querySelector('span').textContent = message || '';
  }

  function cleanMobile() {
    var digits = mobileInput.value.replace(/\D/g, '');
    if (digits.length > 10 && digits.indexOf('91') === 0) digits = digits.slice(2);
    if (digits.length > 10 && digits.charAt(0) === '0') digits = digits.slice(1);
    return digits.slice(0, 10);
  }
  function mobileValid() { return /^[6-9]\d{9}$/.test(cleanMobile()); }
  function ready() { return mobileValid() && passwordInput.value.length > 0; }

  function setLoading(loading) {
    loginBtn.classList.toggle('is-loading', loading);
    loginBtn.querySelector('.spinner-border').classList.toggle('d-none', !loading);
    loginBtn.disabled = loading || !ready();
  }

  function clearProblems() {
    setError('');
    noPassword.hidden = true;
    mobileField.classList.remove('is-invalid');
    passwordField.classList.remove('is-invalid');
  }

  mobileInput.addEventListener('input', function () {
    var digits = cleanMobile();
    mobileInput.value = digits.length > 5 ? digits.slice(0, 5) + ' ' + digits.slice(5) : digits;
    clearProblems();
    loginBtn.disabled = !ready();
  });
  passwordInput.addEventListener('input', function () {
    clearProblems();
    loginBtn.disabled = !ready();
  });

  toggle.addEventListener('click', function () {
    var visible = passwordInput.type === 'text';
    passwordInput.type = visible ? 'password' : 'text';
    toggle.setAttribute('aria-pressed', String(!visible));
    toggle.setAttribute('aria-label', visible ? 'Show password' : 'Hide password');
    toggle.querySelector('i').className = 'bi ' + (visible ? 'bi-eye' : 'bi-eye-slash');
    passwordInput.focus();
  });

  form.addEventListener('submit', async function (event) {
    event.preventDefault();
    if (!mobileValid()) {
      mobileField.classList.add('is-invalid');
      setError('Enter a valid 10 digit mobile number.');
      return;
    }
    if (!passwordInput.value) {
      passwordField.classList.add('is-invalid');
      setError('Enter your password.');
      return;
    }
    clearProblems();
    setLoading(true);
    var result = await EW.api(loginUrl, {
      method: 'POST',
      data: { mobile: cleanMobile(), password: passwordInput.value, next: nextUrl },
      skipAuthRedirect: true
    });
    setLoading(false);

    if (!result.success) {
      if (result.password_not_set) {
        noPassword.hidden = false;
        noPassword.querySelector('a').focus();
        return;
      }
      passwordInput.value = '';
      passwordInput.focus();
      loginBtn.disabled = true;
      setError(result.error || 'Could not sign you in. Please try again.');
      return;
    }

    show('success');
    setTimeout(function () { window.location.href = result.data.redirect_url; }, 700);
  });
})();
