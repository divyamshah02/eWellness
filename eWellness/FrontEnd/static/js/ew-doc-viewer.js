/*
 * Universal document viewer, shared by the customer and the partner pages.
 *
 *   EW.openDocument({
 *     url: '/some/inline/url',          required, where the file is streamed from
 *     downloadUrl: '/some/url?download=1', optional, defaults to url
 *     title: 'CBC report',              shown in the header
 *     subtitle: 'Report · 240 KB',      optional line under the title
 *     type: 'pdf' | 'image',            optional, otherwise guessed from mime, filename or url
 *     mime: 'application/pdf',          optional
 *     filename: 'cbc.pdf',              optional, used for the download name and type guess
 *   });
 *
 * PDFs render with PDF.js (loaded on first use), images render directly.
 * The old name openDoc(url, title, options) is kept as a thin alias.
 */
(function () {
  'use strict';
  window.EW = window.EW || {};

  const PDFJS_VERSION = '3.11.174';
  const PDFJS_SRC = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/' + PDFJS_VERSION + '/pdf.min.js';
  const PDFJS_WORKER = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/' + PDFJS_VERSION + '/pdf.worker.min.js';
  const IMAGE_EXT = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'avif'];
  const ZOOM_MIN = 0.5, ZOOM_MAX = 3, ZOOM_STEP = 0.25;

  let pdfJsPromise = null;

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function loadPdfJs() {
    if (window.pdfjsLib) return Promise.resolve(window.pdfjsLib);
    if (pdfJsPromise) return pdfJsPromise;
    pdfJsPromise = new Promise(function (resolve, reject) {
      const script = document.createElement('script');
      script.src = PDFJS_SRC;
      script.async = true;
      script.onload = function () {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
        resolve(window.pdfjsLib);
      };
      script.onerror = function () { pdfJsPromise = null; reject(new Error('The PDF viewer could not be loaded.')); };
      document.head.appendChild(script);
    });
    return pdfJsPromise;
  }

  function kindOf(opts) {
    if (opts.type) return opts.type;
    const mime = (opts.mime || '').toLowerCase();
    if (mime === 'application/pdf') return 'pdf';
    if (mime.indexOf('image/') === 0) return 'image';
    const source = (opts.filename || opts.url || '').split('?')[0];
    const ext = source.indexOf('.') === -1 ? '' : source.split('.').pop().toLowerCase();
    if (ext === 'pdf') return 'pdf';
    if (IMAGE_EXT.indexOf(ext) !== -1) return 'image';
    return 'other';
  }

  function shell(opts) {
    const download = opts.downloadUrl || opts.url;
    const wrap = document.createElement('div');
    wrap.className = 'modal fade ew-docview';
    wrap.tabIndex = -1;
    wrap.setAttribute('aria-hidden', 'true');
    wrap.setAttribute('aria-labelledby', 'ew-docview-title');
    wrap.innerHTML =
      '<div class="modal-dialog modal-dialog-centered modal-xl modal-fullscreen-md-down">' +
      '<div class="modal-content">' +
      '<div class="modal-header ew-docview__head">' +
      '<div class="ew-docview__heading"><h2 class="modal-title" id="ew-docview-title">' + esc(opts.title || 'Document') + '</h2>' +
      (opts.subtitle ? '<p>' + esc(opts.subtitle) + '</p>' : '') + '</div>' +
      '<button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button></div>' +
      '<div class="ew-docview__toolbar" hidden>' +
      '<div class="ew-docview__group" role="group" aria-label="Pages">' +
      '<button type="button" class="ew-docview__btn" data-dv="prev" aria-label="Previous page"><i class="bi bi-chevron-left"></i></button>' +
      '<span class="ew-docview__info" aria-live="polite">Page <b data-dv="page">1</b> of <b data-dv="pages">1</b></span>' +
      '<button type="button" class="ew-docview__btn" data-dv="next" aria-label="Next page"><i class="bi bi-chevron-right"></i></button></div>' +
      '<div class="ew-docview__group" role="group" aria-label="Zoom">' +
      '<button type="button" class="ew-docview__btn" data-dv="zoom-out" aria-label="Zoom out"><i class="bi bi-dash-lg"></i></button>' +
      '<button type="button" class="ew-docview__zoom" data-dv="fit" aria-label="Fit to width"><span data-dv="zoom">100%</span></button>' +
      '<button type="button" class="ew-docview__btn" data-dv="zoom-in" aria-label="Zoom in"><i class="bi bi-plus-lg"></i></button></div></div>' +
      '<div class="modal-body ew-docview__stage" tabindex="0"><div class="ew-docview__state"><span class="spinner-border" role="status" aria-hidden="true"></span><p>Opening document</p></div></div>' +
      '<div class="modal-footer ew-docview__foot">' +
      '<a class="btn btn-ew-outline" href="' + esc(opts.url) + '" target="_blank" rel="noopener"><i class="bi bi-box-arrow-up-right me-1"></i>Open in new tab</a>' +
      '<a class="btn btn-ew" href="' + esc(download) + '"' + (opts.filename ? ' download="' + esc(opts.filename) + '"' : ' download') + '><i class="bi bi-download me-1"></i>Download</a>' +
      '</div></div></div>';
    return wrap;
  }

  function showMessage(stage, icon, message, opts) {
    stage.innerHTML = '<div class="ew-docview__state"><i class="bi ' + icon + '"></i><p>' + esc(message) + '</p>' +
      '<a class="btn btn-ew" href="' + esc(opts.downloadUrl || opts.url) + '" download><i class="bi bi-download me-1"></i>Download file</a></div>';
  }

  function mountImage(stage, opts) {
    const img = new Image();
    img.className = 'ew-docview__image';
    img.alt = opts.title || 'Document';
    img.onload = function () { stage.innerHTML = ''; stage.appendChild(img); };
    img.onerror = function () { showMessage(stage, 'bi-image', 'This image could not be opened.', opts); };
    img.src = opts.url;
  }

  async function mountPdf(modal, stage, opts) {
    const toolbar = modal.querySelector('.ew-docview__toolbar');
    const q = function (name) { return modal.querySelector('[data-dv="' + name + '"]'); };
    const lib = await loadPdfJs();
    const pdf = await lib.getDocument({ url: opts.url, withCredentials: true }).promise;

    const canvas = document.createElement('canvas');
    canvas.className = 'ew-docview__canvas';
    const sheet = document.createElement('div');
    sheet.className = 'ew-docview__sheet';
    sheet.appendChild(canvas);
    stage.innerHTML = '';
    stage.appendChild(sheet);
    toolbar.hidden = false;

    const view = { page: 1, zoom: 1, token: 0, task: null };
    q('pages').textContent = pdf.numPages;
    if (pdf.numPages < 2) { q('prev').hidden = true; q('next').hidden = true; q('page').parentNode.hidden = true; }

    async function draw() {
      const token = ++view.token;
      if (view.task) { try { view.task.cancel(); } catch (e) { /* already finished */ } }
      const page = await pdf.getPage(view.page);
      if (token !== view.token) return;
      const base = page.getViewport({ scale: 1 });
      const available = Math.max(240, stage.clientWidth - 24);
      const scale = (available / base.width) * view.zoom;
      const ratio = Math.min(window.devicePixelRatio || 1, 2.5);
      const viewport = page.getViewport({ scale: scale * ratio });
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      canvas.style.width = Math.floor(viewport.width / ratio) + 'px';
      canvas.style.height = Math.floor(viewport.height / ratio) + 'px';
      view.task = page.render({ canvasContext: canvas.getContext('2d'), viewport: viewport });
      try { await view.task.promise; } catch (e) { if (e && e.name !== 'RenderingCancelledException') throw e; }
      if (token !== view.token) return;
      q('page').textContent = view.page;
      q('zoom').textContent = Math.round(view.zoom * 100) + '%';
      q('prev').disabled = view.page <= 1;
      q('next').disabled = view.page >= pdf.numPages;
      q('zoom-out').disabled = view.zoom <= ZOOM_MIN;
      q('zoom-in').disabled = view.zoom >= ZOOM_MAX;
    }

    function go(delta) {
      const next = Math.min(pdf.numPages, Math.max(1, view.page + delta));
      if (next === view.page) return;
      view.page = next;
      stage.scrollTop = 0;
      draw();
    }
    function zoom(next) {
      view.zoom = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(next * 100) / 100));
      draw();
    }

    modal.addEventListener('click', function (e) {
      const btn = e.target.closest('[data-dv]');
      if (!btn) return;
      switch (btn.dataset.dv) {
        case 'prev': go(-1); break;
        case 'next': go(1); break;
        case 'zoom-in': zoom(view.zoom + ZOOM_STEP); break;
        case 'zoom-out': zoom(view.zoom - ZOOM_STEP); break;
        case 'fit': zoom(1); break;
      }
    });
    modal.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight' || e.key === 'PageDown') { go(1); }
      else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { go(-1); }
    });

    let resizeTimer = 0;
    const onResize = function () { clearTimeout(resizeTimer); resizeTimer = setTimeout(draw, 150); };
    window.addEventListener('resize', onResize);
    modal.addEventListener('hidden.bs.modal', function () {
      window.removeEventListener('resize', onResize);
      view.token += 1;
      if (view.task) { try { view.task.cancel(); } catch (e) { /* ignore */ } }
      pdf.destroy();
    });

    await draw();
  }

  EW.openDocument = function (options) {
    const opts = options || {};
    if (!opts.url) return;
    const kind = kindOf(opts);

    const modal = shell(opts);
    document.body.appendChild(modal);
    const stage = modal.querySelector('.ew-docview__stage');
    const instance = new bootstrap.Modal(modal);
    modal.addEventListener('hidden.bs.modal', function () { instance.dispose(); modal.remove(); });

    modal.addEventListener('shown.bs.modal', function () {
      stage.focus({ preventScroll: true });
      if (kind === 'image') { mountImage(stage, opts); return; }
      if (kind === 'pdf') {
        mountPdf(modal, stage, opts).catch(function (err) {
          showMessage(stage, 'bi-file-earmark-x', (err && err.message) || 'This PDF could not be opened.', opts);
        });
        return;
      }
      showMessage(stage, 'bi-file-earmark', 'This file type cannot be previewed. Please download it to view.', opts);
    });
    instance.show();
  };

  window.openDoc = function (url, title, extra) {
    EW.openDocument(Object.assign({ url: url, title: title }, extra || {}));
  };
})();
