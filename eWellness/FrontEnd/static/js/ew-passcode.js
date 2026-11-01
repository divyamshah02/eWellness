(function () {
  'use strict';

  var root = document.getElementById('passcode-root');
  var mode = root.dataset.mode;
  var nextUrl = root.dataset.next || '';
  var state = { phase: mode === 'setup' ? 'create' : 'verify', first: '', busy: false };

  var grid = document.getElementById('pc-grid');
  var boxes = Array.prototype.slice.call(grid.querySelectorAll('.otp-box'));
  var form = document.getElementById('passcode-form');
  var button = document.getElementById('pc-btn');
  var label = document.getElementById('pc-btn-label');
  var title = document.getElementById('pc-title');
  var text = document.getElementById('pc-text');
  var redo = document.getElementById('pc-redo');

  function value() { return boxes.map(function (b) { return b.value; }).join(''); }
  function ready() { return value().length === 4; }

  function setError(message) {
    var el = document.getElementById('pc-error');
    el.classList.toggle('is-visible', !!message);
    el.querySelector('span').textContent = message || '';
  }

  function clearBoxes(focus) {
    boxes.forEach(function (b) { b.value = ''; b.classList.remove('is-filled'); });
    grid.classList.remove('is-error');
    button.disabled = true;
    if (focus !== false) boxes[0].focus();
  }

  function setLoading(loading) {
    state.busy = loading;
    button.classList.toggle('is-loading', loading);
    button.querySelector('.spinner-border').classList.toggle('d-none', !loading);
    button.disabled = loading || !ready();
  }

  function showSuccess() {
    document.getElementById('step-passcode').classList.remove('is-active');
    document.getElementById('step-success').classList.add('is-active');
  }

  function goTo(url) {
    showSuccess();
    setTimeout(function () { window.location.href = url; }, 700);
  }

  boxes.forEach(function (box, index) {
    box.addEventListener('input', function () {
      var digits = box.value.replace(/\D/g, '');
      if (digits.length > 1) {
        clearBoxes(false);
        digits.slice(0, 4).split('').forEach(function (d, i) { boxes[i].value = d; boxes[i].classList.add('is-filled'); });
        boxes[Math.min(digits.length, 4) - 1].focus();
      } else {
        box.value = digits;
        box.classList.toggle('is-filled', !!digits);
        if (digits && index < boxes.length - 1) boxes[index + 1].focus();
      }
      grid.classList.remove('is-error');
      setError('');
      button.disabled = !ready();
      if (ready() && !state.busy) form.requestSubmit();
    });
    box.addEventListener('keydown', function (event) {
      if (event.key === 'Backspace' && !box.value && index > 0) boxes[index - 1].focus();
      if (event.key === 'ArrowLeft' && index > 0) boxes[index - 1].focus();
      if (event.key === 'ArrowRight' && index < boxes.length - 1) boxes[index + 1].focus();
    });
    box.addEventListener('focus', function () { box.select(); });
  });

  function enterConfirmPhase() {
    state.phase = 'confirm';
    state.first = value();
    title.textContent = 'Confirm your passcode';
    text.textContent = 'Enter the same 4 digits again.';
    label.textContent = 'Save passcode';
    redo.classList.remove('d-none');
    clearBoxes();
  }

  function enterCreatePhase() {
    state.phase = 'create';
    state.first = '';
    title.textContent = 'Create a 4 digit passcode';
    text.textContent = 'You will enter it every time you open E-Wellness.';
    label.textContent = 'Continue';
    redo.classList.add('d-none');
    setError('');
    clearBoxes();
  }

  redo.addEventListener('click', enterCreatePhase);

  form.addEventListener('submit', async function (event) {
    event.preventDefault();
    if (!ready() || state.busy) return;

    if (state.phase === 'create') { enterConfirmPhase(); return; }

    setLoading(true);
    var result;
    if (state.phase === 'confirm') {
      result = await EW.api(root.dataset.setUrl, {
        method: 'POST', skipAuthRedirect: true,
        data: { passcode: state.first, confirm_passcode: value(), next: nextUrl }
      });
    } else {
      result = await EW.api(root.dataset.verifyUrl, {
        method: 'POST', skipAuthRedirect: true,
        data: { passcode: value(), next: nextUrl }
      });
    }
    setLoading(false);

    if (result.user_not_logged_in) { window.location.href = '/login/'; return; }
    if (!result.success) {
      grid.classList.add('is-error');
      setError(result.error);
      if (state.phase === 'confirm' && /match/i.test(result.error || '')) {
        setTimeout(enterCreatePhase, 900);
        return;
      }
      setTimeout(function () { clearBoxes(); }, 450);
      return;
    }
    goTo(result.data.redirect_url);
  });

  async function leave(target) {
    await EW.api(root.dataset.logoutUrl, { method: 'POST', skipAuthRedirect: true });
    window.location.href = target;
  }

  var forgot = document.getElementById('pc-forgot');
  if (forgot) forgot.addEventListener('click', function () { leave('/login/?forgot=1'); });
  document.getElementById('pc-switch').addEventListener('click', function () { leave('/login/'); });
})();
