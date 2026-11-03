(function () {
  const root = document.documentElement;

  function setLang(lang) {
    root.dataset.lang = lang;
    document.querySelectorAll('[data-set-lang]').forEach(function (button) {
      button.setAttribute('aria-pressed', String(button.dataset.setLang === lang));
    });
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (resolve, reject) {
      const area = document.createElement('textarea');
      area.value = text;
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      document.execCommand('copy') ? resolve() : reject();
      area.remove();
    });
  }

  document.addEventListener('click', function (event) {
    const langButton = event.target.closest('[data-set-lang]');
    if (langButton) { setLang(langButton.dataset.setLang); return; }
    const copyButton = event.target.closest('.ad-copy');
    if (!copyButton) return;
    const code = copyButton.closest('.ad-code').querySelector('code').textContent;
    copyText(code).then(function () {
      copyButton.textContent = 'Copied';
      copyButton.classList.add('is-done');
      setTimeout(function () { copyButton.textContent = 'Copy'; copyButton.classList.remove('is-done'); }, 1600);
    });
  });

  setLang('curl');

  const box = document.querySelector('.ad-nav__box');
  if (box && window.matchMedia('(max-width: 991.98px)').matches) box.open = false;

  const links = Array.from(document.querySelectorAll('.ad-nav a[href^="#"]'));
  const byId = {};
  links.forEach(function (link) { byId[link.getAttribute('href').slice(1)] = link; });
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting || !byId[entry.target.id]) return;
        links.forEach(function (link) { link.classList.remove('is-active'); });
        byId[entry.target.id].classList.add('is-active');
      });
    }, { rootMargin: '-20% 0px -70% 0px' });
    Object.keys(byId).forEach(function (id) {
      const section = document.getElementById(id);
      if (section) observer.observe(section);
    });
  }
})();
