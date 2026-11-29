(function () {
  var header = document.getElementById('site-header');
  var toggle = document.querySelector('.nav-toggle');
  var nav = document.getElementById('primary-nav');
  var dd = document.querySelector('.has-dropdown');
  var ddBtn = document.querySelector('.dropdown-toggle');

  function onScroll() { header.classList.toggle('scrolled', window.scrollY > 8); }
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll();

  function setMenu(open) {
    nav.classList.toggle('open', open);
    toggle.setAttribute('aria-expanded', open);
    toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  }
  function setDropdown(open) {
    dd.classList.toggle('open', open);
    ddBtn.setAttribute('aria-expanded', open);
  }
  toggle.addEventListener('click', function () { setMenu(!nav.classList.contains('open')); });
  ddBtn.addEventListener('click', function () { setDropdown(!dd.classList.contains('open')); });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { setMenu(false); setDropdown(false); }
  });
  document.addEventListener('click', function (e) {
    if (!dd.contains(e.target)) setDropdown(false);
    if (!header.contains(e.target)) setMenu(false);
  });
})();

(function () {
  var btn = document.querySelector('.marquee-toggle');
  var m = document.querySelector('.marquee');
  if (!btn || !m) return;
  btn.addEventListener('click', function () {
    var paused = m.classList.toggle('paused');
    btn.setAttribute('aria-pressed', paused);
    btn.querySelector('span').textContent = paused ? 'Play' : 'Pause';
  });
})();

(function () {
  // Pointer spotlight on tiles
  var tiles = document.querySelectorAll('.card,.why,.step,.division');
  tiles.forEach(function (el) {
    el.addEventListener('pointermove', function (e) {
      var r = el.getBoundingClientRect();
      el.style.setProperty('--mx', (e.clientX - r.left) + 'px');
      el.style.setProperty('--my', (e.clientY - r.top) + 'px');
    });
  });

  // Scroll reveal
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var targets = document.querySelectorAll('.grid > *,.steps > *,.section-head,.intro-grid > *,.md-grid > *,.split > *,.faq details');
  if ('IntersectionObserver' in window && !reduce) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
    targets.forEach(function (el, i) {
      el.classList.add('reveal');
      el.style.setProperty('--rd', ((i % 3) * 0.08) + 's');
      io.observe(el);
    });
  }

  // Services filter
  var btns = document.querySelectorAll('.filter-btn');
  if (btns.length) {
    var cards = document.querySelectorAll('.filterable .card');
    btns.forEach(function (b) {
      b.addEventListener('click', function () {
        var f = b.getAttribute('data-filter');
        btns.forEach(function (x) { x.setAttribute('aria-pressed', x === b); });
        cards.forEach(function (c) {
          var show = f === 'all' || c.getAttribute('data-division') === f;
          c.hidden = !show;
          c.classList.remove('pop');
          if (show) { void c.offsetWidth; c.classList.add('pop'); }
        });
      });
    });
  }
})();
