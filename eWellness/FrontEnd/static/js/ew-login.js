(function () {
  'use strict';

  var root = document.getElementById('auth-root');
  var urls = { send: root.dataset.sendUrl, verify: root.dataset.verifyUrl };
  var nextUrl = root.dataset.next || '';
  var forgotPasscode = !!root.dataset.forgot;
  var state = { mobile: '', isNew: false, otpLength: 6, timer: null };

  var steps = {
    mobile: document.getElementById('step-mobile'),
    otp: document.getElementById('step-otp'),
    success: document.getElementById('step-success')
  };
  var mobileForm = document.getElementById('mobile-form');
  var mobileInput = document.getElementById('mobile-input');
  var mobileField = document.getElementById('mobile-field');
  var sendBtn = document.getElementById('send-btn');
  var otpForm = document.getElementById('otp-form');
  var otpGrid = document.getElementById('otp-grid');
  var boxes = Array.prototype.slice.call(otpGrid.querySelectorAll('.otp-box'));
  var verifyBtn = document.getElementById('verify-btn');
  var resendBtn = document.getElementById('resend-btn');
  var resendTimer = document.getElementById('resend-timer');
  var nameWrap = document.getElementById('name-wrap');
  var nameInput = document.getElementById('name-input');
  var emailInput = document.getElementById('email-input');
  var devChip = document.getElementById('dev-chip');

  function show(name) {
    Object.keys(steps).forEach(function (key) { steps[key].classList.toggle('is-active', key === name); });
  }

  function setError(id, message) {
    var el = document.getElementById(id);
    el.classList.toggle('is-visible', !!message);
    el.querySelector('span').textContent = message || '';
  }

  function setLoading(btn, loading) {
    btn.classList.toggle('is-loading', loading);
    btn.querySelector('.spinner-border').classList.toggle('d-none', !loading);
    btn.disabled = loading || (btn === sendBtn ? !mobileValid() : !otpReady());
  }

  /* ---------- Step 1 ---------- */
  function cleanMobile() {
    var digits = mobileInput.value.replace(/\D/g, '');
    if (digits.length > 10 && digits.indexOf('91') === 0) digits = digits.slice(2);
    if (digits.length > 10 && digits.charAt(0) === '0') digits = digits.slice(1);
    return digits.slice(0, 10);
  }
  function mobileValid() { return /^[6-9]\d{9}$/.test(cleanMobile()); }

  mobileInput.addEventListener('input', function () {
    var digits = cleanMobile();
    mobileInput.value = digits.length > 5 ? digits.slice(0, 5) + ' ' + digits.slice(5) : digits;
    mobileField.classList.remove('is-invalid');
    setError('mobile-error', '');
    sendBtn.disabled = !mobileValid();
  });

  async function sendOtp() {
    var mobile = cleanMobile();
    var result = await EW.api(urls.send, { method: 'POST', data: { mobile: mobile }, skipAuthRedirect: true });
    return { mobile: mobile, result: result };
  }

  mobileForm.addEventListener('submit', async function (event) {
    event.preventDefault();
    if (!mobileValid()) {
      mobileField.classList.add('is-invalid');
      setError('mobile-error', 'Enter a valid 10 digit mobile number.');
      return;
    }
    setLoading(sendBtn, true);
    var out = await sendOtp();
    setLoading(sendBtn, false);

    if (!out.result.success) {
      mobileField.classList.add('is-invalid');
      setError('mobile-error', out.result.error);
      return;
    }
    openOtpStep(out.mobile, out.result.data);
  });

  /* ---------- Step 2 ---------- */
  function otpValue() { return boxes.map(function (b) { return b.value; }).join(''); }
  function otpReady() {
    return otpValue().length === state.otpLength && (!state.isNew || (nameInput.value.trim().length > 1 && emailValid()));
  }
  function emailValid() { return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(emailInput.value.trim()); }
  function refreshVerify() { verifyBtn.disabled = !otpReady(); }

  function clearBoxes() {
    boxes.forEach(function (b) { b.value = ''; b.classList.remove('is-filled'); });
    otpGrid.classList.remove('is-error');
    refreshVerify();
  }

  function fillBoxes(code, animate) {
    code.split('').slice(0, boxes.length).forEach(function (digit, i) {
      var fill = function () { boxes[i].value = digit; boxes[i].classList.add('is-filled'); refreshVerify(); };
      if (animate) setTimeout(fill, 90 * i); else fill();
    });
  }

  function startTimer(seconds) {
    clearInterval(state.timer);
    var left = seconds;
    resendBtn.disabled = true;
    function tick() {
      if (left <= 0) {
        clearInterval(state.timer);
        resendBtn.disabled = false;
        resendTimer.textContent = '';
        return;
      }
      resendTimer.textContent = 'in 0:' + String(left).padStart(2, '0');
      left -= 1;
    }
    tick();
    state.timer = setInterval(tick, 1000);
  }

  function openOtpStep(mobile, data) {
    state.mobile = mobile;
    state.isNew = !!data.is_new_user;
    state.otpLength = data.otp_length || 6;
    document.getElementById('otp-target').textContent = '+91 ' + data.masked_mobile;
    nameWrap.classList.toggle('d-none', !state.isNew);
    clearBoxes();
    setError('otp-error', '');
    show('otp');
    startTimer(data.resend_in || 30);

    if (data.otp) {
      devChip.classList.remove('d-none');
      fillBoxes(data.otp, true);
      setTimeout(function () { (state.isNew ? nameInput : verifyBtn).focus(); }, 90 * state.otpLength + 100);
    } else {
      devChip.classList.add('d-none');
      boxes[0].focus();
    }
  }

  boxes.forEach(function (box, index) {
    box.addEventListener('input', function () {
      var digits = box.value.replace(/\D/g, '');
      if (digits.length > 1) { // browser one time code autofill drops the whole code in one box
        clearBoxes();
        fillBoxes(digits, false);
        boxes[Math.min(digits.length, boxes.length) - 1].focus();
        return;
      }
      box.value = digits;
      box.classList.toggle('is-filled', !!digits);
      otpGrid.classList.remove('is-error');
      setError('otp-error', '');
      if (digits && index < boxes.length - 1) boxes[index + 1].focus();
      refreshVerify();
    });
    box.addEventListener('keydown', function (event) {
      if (event.key === 'Backspace' && !box.value && index > 0) boxes[index - 1].focus();
      if (event.key === 'ArrowLeft' && index > 0) boxes[index - 1].focus();
      if (event.key === 'ArrowRight' && index < boxes.length - 1) boxes[index + 1].focus();
    });
    box.addEventListener('focus', function () { box.select(); });
    box.addEventListener('paste', function (event) {
      var text = (event.clipboardData || window.clipboardData).getData('text').replace(/\D/g, '');
      if (!text) return;
      event.preventDefault();
      clearBoxes();
      fillBoxes(text, false);
      boxes[Math.min(text.length, boxes.length) - 1].focus();
    });
  });

  nameInput.addEventListener('input', refreshVerify);
  emailInput.addEventListener('input', refreshVerify);

  document.getElementById('back-btn').addEventListener('click', function () {
    clearInterval(state.timer);
    show('mobile');
    mobileInput.focus();
  });

  resendBtn.addEventListener('click', async function () {
    resendBtn.disabled = true;
    setError('otp-error', '');
    var out = await sendOtp();
    if (!out.result.success) {
      setError('otp-error', out.result.error);
      startTimer(out.result.retry_after || 30);
      return;
    }
    openOtpStep(out.mobile, out.result.data);
  });

  otpForm.addEventListener('submit', async function (event) {
    event.preventDefault();
    if (!otpReady()) return;
    setLoading(verifyBtn, true);
    var result = await EW.api(urls.verify, {
      method: 'POST',
      skipAuthRedirect: true,
      data: { mobile: state.mobile, otp: otpValue(), name: nameInput.value.trim(), email: emailInput.value.trim(), next: nextUrl, reset_passcode: forgotPasscode }
    });
    setLoading(verifyBtn, false);

    if (!result.success) {
      otpGrid.classList.add('is-error');
      setError('otp-error', result.error);
      if (result.otp_expired) { resendBtn.disabled = false; resendTimer.textContent = ''; }
      return;
    }

    var user = result.data.user;
    document.getElementById('success-title').textContent =
      (result.data.is_new_user ? 'Welcome, ' : 'Welcome back, ') + (user.name || 'there');
    show('success');
    setTimeout(function () { window.location.href = result.data.redirect_url; }, 1100);
  });
})();
