(function () {
  'use strict';

  const root = document.getElementById('pay');
  if (!root || root.dataset.state !== 'ready') return;

  const button = document.getElementById('pay-now');
  const timer = document.getElementById('pay-timer');
  let left = Number(root.dataset.seconds) || 0;
  let paying = false;

  function tick() {
    if (left <= 0) {
      window.location.reload();
      return;
    }
    const m = Math.floor(left / 60);
    const s = left % 60;
    timer.textContent = String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
    left -= 1;
  }
  tick();
  const interval = setInterval(tick, 1000);

  function loadCheckout() {
    return new Promise(function (resolve, reject) {
      if (window.Razorpay) { resolve(); return; }
      const script = document.createElement('script');
      script.src = 'https://checkout.razorpay.com/v1/checkout.js';
      script.onload = resolve;
      script.onerror = function () { reject(new Error('Could not load the payment window. Check your connection.')); };
      document.head.appendChild(script);
    });
  }

  // open_tab=true stays on the link, but the page only behaves as a separate tab while EW.OPEN_NEW_TAB is on (ew-api.js).
  const openedInTab = EW.OPEN_NEW_TAB && new URLSearchParams(window.location.search).get('open_tab') === 'true';

  function finish(redirect) {
    clearInterval(interval);
    if (!openedInTab) {
      window.location.href = redirect;
      return;
    }
    EW.announcePaid(redirect, function (answered) {
      if (answered) window.close();
      setTimeout(function () { window.location.href = redirect; }, answered ? 800 : 0);
    });
  }

  function reset() {
    paying = false;
    EW.setBusy(button, false);
  }

  async function verify(response) {
    EW.setBusy(button, true, 'Confirming payment');
    const res = await EW.api(root.dataset.verifyUrl, {
      method: 'POST',
      data: {
        token: root.dataset.token, razorpay_order_id: response.razorpay_order_id,
        razorpay_payment_id: response.razorpay_payment_id, razorpay_signature: response.razorpay_signature,
      },
    });
    if (res.success) finish(res.data.redirect);
    else { reset(); EW.toast(res.error || 'We could not confirm your payment. If money was deducted, it will be refunded.'); }
  }

  async function pay() {
    if (paying) return;
    paying = true;
    EW.setBusy(button, true, 'Starting payment');
    const order = await EW.api(root.dataset.orderUrl, { method: 'POST', data: { token: root.dataset.token } });
    if (!order.success) {
      reset();
      EW.toast(order.error || 'Could not start the payment.');
      if (order.httpStatus === 410) setTimeout(function () { window.location.reload(); }, 1200);
      return;
    }

    if (order.data.mode === 'test') {
      const res = await EW.api(root.dataset.testUrl, { method: 'POST', data: { token: root.dataset.token } });
      if (res.success) finish(res.data.redirect);
      else { reset(); EW.toast(res.error || 'Test payment failed.'); }
      return;
    }

    try {
      await loadCheckout();
    } catch (err) {
      reset();
      EW.toast(err.message);
      return;
    }
    const d = order.data;
    const checkout = new window.Razorpay({
      key: d.key, order_id: d.order_id, amount: d.amount_paise, currency: 'INR', name: d.name, description: d.description,
      prefill: d.prefill, theme: { color: '#070f60' },
      handler: verify,
      modal: { ondismiss: reset },
    });
    checkout.on('payment.failed', function (event) {
      reset();
      EW.toast((event.error && event.error.description) || 'Payment failed. Please try again.');
    });
    checkout.open();
  }

  button.addEventListener('click', pay);
})();
