/* Ah Liki SMS: shared page behaviour (no dependencies).
   - mobile menu and the desktop sidebar collapse
   - wide tables scroll sideways
   - animated counters:   <span data-count="1234.5" data-decimals="0" data-prefix="WST ">…</span>
   - animated bars:       <i data-width="64"></i>
   - reveal on scroll:    class="reveal"
   - toasts:              SMS.toast('Saved')
   - busy buttons on uploads and a note when a download starts
   Everything degrades to the plain server-rendered page when JavaScript or animation is off. */
(function () {
  'use strict';
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var SMS = window.SMS = window.SMS || {};

  function store(key, value) {   // localStorage can be blocked (private windows, site data off)
    try {
      if (value === undefined) return window.localStorage.getItem(key);
      window.localStorage.setItem(key, value);
    } catch (e) { return null; }
  }

  /* ── Menu ─────────────────────────────────────────────────────────── */
  window.toggleMenu = function (open) {
    var sb = document.getElementById('sidebar'), bd = document.getElementById('sidebar-backdrop');
    if (!sb) return;
    sb.classList.toggle('open', open);
    if (bd) bd.classList.toggle('open', open);
    document.body.classList.toggle('menu-open', open);
  };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') window.toggleMenu(false); });
  document.querySelectorAll('#sidebar a').forEach(function (a) {
    a.addEventListener('click', function () { window.toggleMenu(false); });
  });
  var mini = document.getElementById('sb-collapse');
  if (store('sms.sidebar') === 'mini') document.body.classList.add('sb-mini');
  if (mini) {
    mini.setAttribute('aria-pressed', document.body.classList.contains('sb-mini') ? 'true' : 'false');
    mini.addEventListener('click', function () {
      var on = document.body.classList.toggle('sb-mini');
      mini.setAttribute('aria-pressed', on ? 'true' : 'false');
      store('sms.sidebar', on ? 'mini' : 'full');
    });
  }
  // In the icon-only sidebar, a link's name shows as its tooltip
  document.querySelectorAll('#sidebar .nav-item-custom').forEach(function (a) {
    var t = a.querySelector('.nav-text');
    if (t && !a.title) a.title = t.textContent.trim();
  });
  var active = document.querySelector('#sidebar .nav-item-custom.active');
  if (active && active.scrollIntoView) active.scrollIntoView({ block: 'nearest' });

  /* ── Wide tables scroll sideways instead of stretching the page ───── */
  document.querySelectorAll('.main-content table').forEach(function (t) {
    var p = t.parentElement;
    if (p.classList.contains('table-scroll') || p.classList.contains('table-responsive') || getComputedStyle(p).overflowX === 'auto') return;
    var wrap = document.createElement('div');
    wrap.className = 'table-scroll';
    p.insertBefore(wrap, t);
    wrap.appendChild(t);
  });

  /* ── Number formatting shared with the charts ─────────────────────── */
  SMS.money = function (v, digits) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    return Number(v).toLocaleString(undefined, { minimumFractionDigits: digits || 0, maximumFractionDigits: digits || 0 });
  };
  SMS.short = function (v) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    var a = Math.abs(v);
    if (a >= 1e9) return (v / 1e9).toFixed(a >= 1e10 ? 0 : 1).replace(/\.0$/, '') + 'B';
    if (a >= 1e6) return (v / 1e6).toFixed(a >= 1e7 ? 0 : 1).replace(/\.0$/, '') + 'M';
    if (a >= 1e3) return (v / 1e3).toFixed(a >= 1e4 ? 0 : 1).replace(/\.0$/, '') + 'k';
    return String(Math.round(v));
  };

  /* ── Counters ─────────────────────────────────────────────────────── */
  function countUp(el) {
    var end = parseFloat(el.getAttribute('data-count'));
    if (isNaN(end)) return;
    var dec = parseInt(el.getAttribute('data-decimals') || '0', 10);
    var pre = el.getAttribute('data-prefix') || '', suf = el.getAttribute('data-suffix') || '';
    var fmt = el.getAttribute('data-format');
    function show(v) { el.textContent = pre + (fmt === 'short' ? SMS.short(v) : SMS.money(v, dec)) + suf; }
    if (reduce || !window.requestAnimationFrame) { show(end); return; }
    var t0 = null, dur = 1100;
    function step(t) {
      if (t0 === null) t0 = t;
      var k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 4);
      show(end * e);
      if (k < 1) requestAnimationFrame(step); else show(end);
    }
    requestAnimationFrame(step);
  }
  function grow(el) { el.style.width = Math.max(0, Math.min(100, parseFloat(el.getAttribute('data-width')) || 0)) + '%'; }

  /* ── Reveal on scroll, and start counters/bars when they come into view ── */
  function start(el) {
    if (el.hasAttribute('data-count')) countUp(el);
    if (el.hasAttribute('data-width')) grow(el);
    el.classList.add('in');
  }
  var watched = document.querySelectorAll('.reveal, [data-count], [data-width]');
  if ('IntersectionObserver' in window && !reduce) {
    document.documentElement.classList.add('js-reveal');
    // safety net: whatever happens, everything is shown after a moment
    setTimeout(function () { document.querySelectorAll('.reveal:not(.in)').forEach(start); }, 2500);
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { start(en.target); io.unobserve(en.target); } });
    }, { rootMargin: '0px 0px -40px 0px' });
    watched.forEach(function (el, i) {
      if (el.classList.contains('reveal')) el.style.transitionDelay = Math.min(i, 8) * 40 + 'ms';
      io.observe(el);
    });
  } else {
    watched.forEach(start);
  }
  SMS.animate = function (root) { (root || document).querySelectorAll('[data-count], [data-width]').forEach(start); };

  /* ── Toasts ───────────────────────────────────────────────────────── */
  SMS.toast = function (text, ms) {
    var box = document.querySelector('.sms-toasts');
    if (!box) { box = document.createElement('div'); box.className = 'sms-toasts'; box.setAttribute('aria-live', 'polite'); document.body.appendChild(box); }
    var t = document.createElement('div');
    t.className = 'sms-toast';
    t.textContent = text;
    box.appendChild(t);
    setTimeout(function () { t.classList.add('out'); setTimeout(function () { t.remove(); }, 320); }, ms || 3600);
  };

  /* ── Uploads: show the button is working (never disabled, so its name/value is still sent) ── */
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form || e.defaultPrevented || !form.querySelector('input[type="file"]')) return;
    var btn = e.submitter || form.querySelector('button[type="submit"], button:not([type])');
    if (btn && btn.classList.contains('btn-sms')) btn.classList.add('is-busy');
  });
  window.addEventListener('pageshow', function () {   // back button: clear any busy state
    document.querySelectorAll('.btn-sms.is-busy').forEach(function (b) { b.classList.remove('is-busy'); });
  });

  /* ── Downloads: a note that the file is on its way ─────────────────── */
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[data-download], a[download]');
    if (!a || e.defaultPrevented) return;
    SMS.toast('Preparing your download…', 2800);
  });
  document.addEventListener('submit', function (e) {
    if (!e.defaultPrevented && e.target.hasAttribute && e.target.hasAttribute('data-download')) SMS.toast('Preparing your download…', 2800);
  });
})();
