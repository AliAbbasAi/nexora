// Jules Intel landing page: the intro assembly, live reference rates, Jules's eyes, the scroll dive
// into his screen, section reveals, and the login panel.
(() => {
  const root = document.documentElement;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  const wide = window.matchMedia('(min-width: 601px)');
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));

  // ---------------------------------------------------------------- start the intro once the display face is in
  const go = () => root.classList.add('go');
  if (document.fonts && document.fonts.ready) Promise.race([document.fonts.ready, new Promise((r) => setTimeout(r, 1200))]).then(go);
  else go();

  // ---------------------------------------------------------------- live reference rates (public market data only)
  const fmtDate = (d) => new Date(`${d}T00:00:00`).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
  const arrow = '<svg width="8" height="8" viewBox="0 0 8 8" aria-hidden="true"><path d="M4 1L7.5 7h-7z" fill="currentColor"/></svg>';
  fetch('/api/public/pulse').then((r) => r.json()).then((d) => {
    const b = $('[data-rate]'), s = $('[data-rate-date]');
    if (d && d.rate) {
      b.textContent = d.rate.toFixed(2);
      s.textContent = `USD/PKR · ${fmtDate(d.date)}`;
    } else { b.textContent = 'After the first download'; s.textContent = 'USD/PKR'; }

    const pairs = (d && d.pairs) || [];
    if (!pairs.length) return;
    const ticker = $('.ticker'), track = $('.ticker-track'), list = $('[data-ticker]');
    list.innerHTML = pairs.map((p) => {
      const dir = p.change_pct > 0 ? 'up' : p.change_pct < 0 ? 'dn' : '';
      const sign = p.change_pct > 0 ? '+' : '';
      const digits = p.rate < 10 ? 4 : 2;
      return `<li><b>${p.pair}</b><span>${p.rate.toFixed(digits)}</span>`
        + `<span class="ch ${dir}">${dir ? arrow : ''}${sign}${p.change_pct.toFixed(2)}%</span></li>`;
    }).join('');
    $('[data-tick-date]').textContent = `Latest fixings · ${fmtDate(pairs[0].date)} · vs previous day`;
    // repeat the list until it is wider than the band, then clone it once so the loop is seamless
    ticker.hidden = false;
    const base = list.innerHTML;
    for (let i = 0; i < 4 && list.scrollWidth < track.clientWidth; i += 1) list.innerHTML += base;
    const clone = list.cloneNode(true);
    clone.setAttribute('aria-hidden', 'true'); clone.removeAttribute('data-ticker');
    track.appendChild(clone);
    const secs = Math.max(24, list.scrollWidth / 60);
    [list, clone].forEach((l) => { l.style.animationDuration = `${secs}s`; });
  }).catch(() => {});

  // ---------------------------------------------------------------- the scroll dive (only with motion, on wide screens)
  const dive = $('.dive'), stage = $('.dive-stage'), jules = $('.jules'), screen = $('.jules .jules-screen');
  const copy = $('.hero-copy'), lines = $$('.hero-copy .ln'), rest = $$('.hero-more');
  const callouts = $('.callouts'), cue = $('.scroll-cue'), spec = $('.spec'), inside = $('.inside');
  const counter = $('.inside [data-count]');
  let geo = null, ticking = false;
  const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

  function measure() {
    jules.style.transform = 'none';
    const j = jules.getBoundingClientRect(), s = screen.getBoundingClientRect(), st = stage.getBoundingClientRect();
    geo = {
      ox: s.left - j.left + s.width / 2, oy: s.top - j.top + s.height / 2,
      bx: s.left - st.left + s.width / 2, by: s.top - st.top + s.height / 2,
      scale: Math.max(st.width / s.width, st.height / s.height) * 1.08,
      cx: st.width / 2, cy: st.height / 2 + 26, w: st.width,
      z: parseFloat(jules.style.zoom) || 1,   // transform lengths on a zoomed element are in its own (unzoomed) pixels
    };
    jules.style.transformOrigin = `${geo.ox / geo.z}px ${geo.oy / geo.z}px`;
  }

  function frame() {
    ticking = false;
    if (!geo) return;
    const total = dive.offsetHeight - window.innerHeight;
    const p = clamp(-dive.getBoundingClientRect().top / total);
    const e = easeInOut(clamp((p - 0.04) / 0.66));
    const s = 1 + (geo.scale - 1) * e;
    jules.style.transform = `translate(${((geo.cx - geo.bx) * e) / geo.z}px, ${((geo.cy - geo.by) * e) / geo.z}px) scale(${s})`;

    // the headline leaves line by line, each at its own speed; the rest fades a little sooner
    const out = clamp(p / 0.26);
    lines.forEach((ln, i) => {
      const k = easeInOut(clamp(out * (1 + i * 0.35)));
      ln.style.transform = k ? `translateX(${-k * geo.w * (0.55 + i * 0.12)}px)` : '';
    });
    const fade = 1 - clamp(p / 0.16);
    rest.forEach((el) => { el.style.opacity = fade; });
    copy.style.visibility = out >= 1 ? 'hidden' : '';
    callouts.style.opacity = 1 - clamp(p / 0.12);
    cue.style.opacity = 1 - clamp(p / 0.06);
    spec.style.transform = `translateY(${-clamp(p / 0.2) * 100}%)`;

    const io = clamp((p - 0.62) / 0.14);
    stage.style.setProperty('--inside', io);
    inside.setAttribute('aria-hidden', io > 0.5 ? 'false' : 'true');
    if (counter) counter.textContent = Math.round(Number(counter.dataset.count) * easeInOut(clamp((p - 0.7) / 0.14)));
  }
  const onScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(frame); } };

  // ---------------------------------------------------------------- fit Jules to the space beside the headline
  // He is drawn at a fixed size (340 px wide, 288 px from screen top to neck); here he is zoomed and placed so he
  // fills the column between the headline and the right edge, at any window size. Phones use the CSS layout instead.
  const plinth = $('.jules .plinth');
  const [c1, c2, c3] = ['.c1', '.c2', '.c3'].map((s) => $(s));
  function fit() {
    [c1, c2, c3].forEach((c) => { c.style.display = ''; });
    if (!wide.matches) { jules.style.zoom = ''; jules.style.right = ''; plinth.style.height = ''; plinth.style.minHeight = ''; cue.style.display = ''; return; }
    const W = stage.clientWidth, H = stage.clientHeight;
    const top = spec.offsetTop + spec.offsetHeight;                  // under the spec strip
    const pad = parseFloat(getComputedStyle(copy).left) || 40;
    const colStart = copy.offsetLeft + copy.offsetWidth + 32, colEnd = W - pad, colW = colEnd - colStart;
    const avail = H - top;
    // proportions of the right column: a little air, Jules's head and neck, then about a fifth for the plinth
    const zTall = (avail * 0.74) / 288;
    const zFor = (L, R) => Math.min(zTall, 2, colW / (340 + L + R));
    const best = zFor(0, 0);
    // Jules fills the space first; the labels stay only while they cost him almost nothing in size
    let L = 270, R = 210;                                              // label room, in Jules's own pixels
    if (zFor(L, R) < best * 0.88) R = 0;
    if (zFor(L, R) < best * 0.88) L = 0;
    const z = clamp(zFor(L, R), 0.5, 2);
    jules.style.setProperty('--jz', z);                                // keeps label text at its normal size
    c1.style.display = c3.style.display = L ? '' : 'none';
    c2.style.display = R ? '' : 'none';
    const left = colStart + L * z + Math.max(0, colW - (340 + L + R) * z) / 2;
    const plinthPx = Math.max(56, clamp(avail * 0.9 - 288 * z, avail * 0.16, avail * 0.3)); // head near the top; plinth takes the rest, within limits
    jules.style.zoom = z;
    jules.style.right = `${(W - left - 340 * z) / z}px`;
    plinth.style.height = `${plinthPx / z}px`; plinth.style.minHeight = "0";
    // the scroll hint sits bottom-right; drop it if Jules now stands over that corner
    cue.style.display = left + 340 * z > W - 150 ? 'none' : '';
  }

  fit();

  function setupDive() {
    fit();
    const on = !reduce.matches && wide.matches;
    root.classList.toggle('dive-on', on);
    window.removeEventListener('scroll', onScroll);
    if (!on) {
      jules.style.transform = ''; jules.style.transformOrigin = '';
      [copy, callouts, cue, spec, ...lines, ...rest].forEach((el) => { el.style.opacity = ''; el.style.visibility = ''; el.style.transform = ''; });
      if (counter) counter.textContent = counter.dataset.count;
      return;
    }
    measure(); frame();
    window.addEventListener('scroll', onScroll, { passive: true });
  }
  window.addEventListener('resize', () => {
    if (root.classList.contains('dive-on')) { jules.style.transform = 'none'; fit(); measure(); frame(); } else fit();
  });
  reduce.addEventListener('change', setupDive);
  wide.addEventListener('change', setupDive);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(setupDive); else setupDive();

  // ---------------------------------------------------------------- section reveals
  if (!reduce.matches && 'IntersectionObserver' in window) {
    root.classList.add('io');
    const io = new IntersectionObserver((entries) => {
      entries.forEach((en) => { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } });
    }, { threshold: 0.18, rootMargin: '0px 0px -8% 0px' });
    $$('.reveal').forEach((el) => io.observe(el));
  }

  // ---------------------------------------------------------------- every Jules's eyes follow the pointer
  if (!reduce.matches) {
    const screens = $$('.jules-screen');
    let px = 0, py = 0, raf = 0;
    const look = () => {
      raf = 0;
      screens.forEach((sc) => {
        const r = sc.getBoundingClientRect();
        if (r.bottom < 0 || r.top > window.innerHeight) return;
        const dx = px - (r.left + r.width / 2), dy = py - (r.top + r.height / 2);
        const d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 400), m = r.width / 264;
        sc.style.setProperty('--ex', `${(dx / d) * 9 * k * m}px`);
        sc.style.setProperty('--ey', `${(dy / d) * 7 * k * m}px`);
      });
    };
    window.addEventListener('pointermove', (ev) => { px = ev.clientX; py = ev.clientY; if (!raf) raf = requestAnimationFrame(look); }, { passive: true });
  }

  // ---------------------------------------------------------------- slide-over login panel
  const panel = $('#panel'), scrim = $('.scrim');
  let lastFocus = null;
  const focusables = () => [...panel.querySelectorAll('a[href], button:not([disabled]), input:not([disabled])')]
    .filter((el) => !el.closest('[hidden]'));

  // the password is checked right here in the panel; on success the browser goes straight to the Command Center
  const form = $('[data-login-form]'), pwRow = $('[data-password-row]'), pw = form.querySelector('input[name="password"]');
  const err = $('#panel-error'), goBtn = form.querySelector('.panel-go'), goLabel = $('[data-go-label]');
  let needsPassword = true;
  const showError = (msg) => { err.textContent = msg; err.hidden = !msg; pw.setAttribute('aria-invalid', msg ? 'true' : 'false'); };
  fetch('/api/public/session', { credentials: 'same-origin' }).then((r) => r.json()).then((s) => {
    if (s.password_required && !s.signed_in) return;
    needsPassword = false;
    pwRow.hidden = true;
    $('[data-panel-text]').textContent = s.password_required
      ? 'You are already signed in on this browser.'
      : 'This copy runs without a password, so you can go straight in.';
  }).catch(() => {});
  pw.addEventListener('input', () => { if (!err.hidden) showError(''); });
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    if (!needsPassword) { location.href = '/app'; return; }
    if (!pw.value) { showError('Enter the access password first.'); pw.focus(); return; }
    goBtn.disabled = true; goLabel.textContent = 'Checking';
    try {
      const r = await fetch('/login', {
        method: 'POST', credentials: 'same-origin', headers: { Accept: 'application/json' },
        body: new URLSearchParams({ password: pw.value }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) { goLabel.textContent = 'Opening'; location.href = d.next || '/app'; return; }
      showError(d.error || 'That password is not right. Check it and try again.');
      pw.select(); pw.focus();
    } catch (e) {
      showError('Could not reach Jules Intel. Check your connection and try again.');
    }
    goBtn.disabled = false; goLabel.textContent = 'Open the Command Center';
  });

  function openPanel(ev) {
    lastFocus = ev ? ev.currentTarget : document.activeElement;
    panel.hidden = false; scrim.hidden = false;
    requestAnimationFrame(() => { panel.classList.add('open'); scrim.classList.add('open'); });
    document.body.style.overflow = 'hidden';
    setTimeout(() => (needsPassword ? pw : goBtn).focus(), 60);
  }
  function closePanel() {
    panel.classList.remove('open'); scrim.classList.remove('open');
    document.body.style.overflow = '';
    const done = () => { panel.hidden = true; scrim.hidden = true; };
    if (reduce.matches) done(); else setTimeout(done, 330);
    if (lastFocus) lastFocus.focus();
  }
  $$('[data-open-panel]').forEach((b) => b.addEventListener('click', openPanel));
  $$('[data-close-panel]').forEach((b) => b.addEventListener('click', closePanel));
  document.addEventListener('keydown', (ev) => {
    if (panel.hidden) return;
    if (ev.key === 'Escape') { ev.preventDefault(); closePanel(); }
    if (ev.key === 'Tab') {
      const f = focusables(), first = f[0], last = f[f.length - 1];
      if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
      else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
    }
  });
})();
