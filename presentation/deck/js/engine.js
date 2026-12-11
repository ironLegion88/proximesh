/* ProxiMesh deck engine. Slide content: slides.json. No dependencies. */
(function () {
  const P = new URLSearchParams(location.search);
  const FOLLOWER = P.has('follower'), STATIC = P.has('static'), PRINT = P.has('print');
  const NOFRAMES = FOLLOWER || STATIC || PRINT;
  const OFFSET = +(P.get('offset') || 0);
  if (P.has('pacetest')) { const tb = document.createElement('div'); tb.textContent = 'TEST CLOCK ' + P.get('pacetest') + 'x, NOT REAL TIME'; tb.style.cssText = 'position:fixed;left:50%;top:0;transform:translateX(-50%);z-index:200;background:#B8231C;color:#fff;font:600 26px "IBM Plex Mono",Consolas,monospace;letter-spacing:.04em;padding:6px 28px;border:2.5px solid #17191C;border-top:0'; document.body.appendChild(tb); }
  const T_SLIDE = matchMedia('(prefers-reduced-motion:reduce)').matches ? 1 : 700;
  const EASE = 'cubic-bezier(.65,0,.35,1)';
  const $ = (s, r = document) => r.querySelector(s);
  const stage = $('#stage'), viewport = $('#viewport');
  let slides = [], cur = -1, busy = false, queued = null, curEl = null;
  const chan = 'BroadcastChannel' in window ? new BroadcastChannel('proximesh-deck') : null;

  /* ---------- text binding: slide strings are plain text; every number carries its source in the slide's ev field or notes ---------- */
  const tpl = (str) => String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/`([^`]+)`/g, '<span class="m">$1</span>');
  function mockPanel(s) {
    const sim = s.scene === 'sim';
    const dots = Array.from({ length: sim ? 14 : 5 }, (_, i) => `<circle r="9" fill="${i % 4 === 0 ? '#D3261E' : '#2364D2'}" stroke="#FFFEFA" stroke-width="3"><animateMotion dur="${6 + i % 5}s" repeatCount="indefinite" begin="-${i}s" path="M${60 + i * 40} ${60 + (i * 53) % 380}C${200 + i * 20} ${40 + (i * 31) % 300} ${500 - i * 12} ${300 - (i * 17) % 200} ${680 - i * 20} ${120 + (i * 41) % 300}S${100 + i * 30} ${480 - (i * 23) % 120} ${60 + i * 40} ${60 + (i * 53) % 380}"/></circle>`).join('');
    const tiles = sim ? '' : [0, 1, 2].map(i => `<rect x="${24 + i * 240}" y="24" width="216" height="100" fill="#FFFEFA" stroke="#17191C" stroke-width="2.5"/><rect x="${40 + i * 240}" y="46" width="90" height="12" fill="#62666B"/><rect x="${40 + i * 240}" y="76" width="140" height="28" fill="#17191C"/>`).join('');
    return `<svg viewBox="0 0 760 560" style="width:100%;height:100%">${tiles}<g fill="none" stroke="#17191C" stroke-opacity=".3" stroke-width="3" stroke-dasharray="22 6 4 6"><path d="M0 250C120 210 240 320 380 270S640 200 760 280"/><path d="M0 420C140 370 300 470 460 420S660 400 760 450"/><path d="M200 ${sim ? 0 : 140}C230 260 170 380 230 560"/></g>${dots}<rect x="0" y="522" width="760" height="38" fill="#17191C"/><text x="380" y="548" text-anchor="middle" style="font:600 20px 'IBM Plex Mono',monospace;letter-spacing:.06em;fill:#F6F4EC">ILLUSTRATION, NOT DATA</text></svg>`;
  }
  const ctx = { tpl, mockPanel, i: 0, n: 0, meta: {}, b: false };

  /* ---------- rendering ---------- */
  function mount(i, o = {}) {
    const s = slides[i], el = document.createElement('section');
    const b = s.scheme === 'b', framed = s.layout !== 'scene';
    el.className = 'slide ' + (b ? 'pcb sb' : 'sa') + (framed ? '' : ' bare') + (o.static ? ' static' : '');
    el.dataset.i = i; el.dataset.id = s.id;
    el.style.setProperty('--base', (o.base || 0) + 'ms');
    Object.assign(ctx, { i, n: slides.length, meta: (window.DECK && window.DECK.meta) || {}, b });
    el.innerHTML = framed ? (b ? DeckLayouts.frameB(s, ctx) : DeckLayouts.frameA(s, ctx)) + DeckLayouts[s.layout](s, ctx) + (b ? DeckLayouts.endB(s, ctx) : DeckLayouts.endA(s, ctx))
      : DeckLayouts[s.layout](s, ctx);
    if (s.layout === 'scene') initScene(el, s, o);
    return el;
  }

  /* callouts are stacked by measured height, so measure again once the web fonts have loaded */
  const settle = (el) => {
    const run = () => { try { DeckLayouts.settle(el); } catch (e) { console.error(e); } };
    run();
    if (document.fonts && document.fonts.status !== 'loaded') document.fonts.ready.then(run);
  };

  /* ---------- scene slides (iframe + offline fallback) ---------- */
  const scenes = new WeakMap();
  /* slide.switch: [{label, m}] reloads the page in that mode (live / replay, replay_param is appended);
     [{label, cmd, value}] posts {type:'proximesh-deck', cmd, value} to the embedded page without reloading. First entry starts on. */
  function initScene(el, s, o) {
    const fr = $('iframe', el), fb = $('.offline', el), sw = $('[data-sw]', el);
    const st = { mode: 'live', fr, fb, s, started: false };
    scenes.set(el, st);
    const showFb = (h, p) => { $('[data-fbh]', el).textContent = h; $('[data-fbp]', el).textContent = p; fb.classList.add('on'); fr.hidden = true; };
    st.showFb = showFb;
    const dropButtons = () => { el.querySelectorAll('.btn').forEach(b => b.remove()); if (sw) sw.remove(); };
    if (PRINT && s.print_image) { // PDF export: a captured image of the live page; falls back to the placeholder if the file is missing
      const im = document.createElement('img'); im.className = 'print-shot'; im.alt = s.title + ' (captured view)';
      const cp = document.createElement('div'); cp.className = 'print-cap'; cp.textContent = s.print_caption || 'Captured view';
      const fallback = () => { im.remove(); cp.remove(); showFb(s.title, 'Live view. Shown in the interactive deck, not in this preview or PDF.'); };
      im.onerror = fallback; im.src = s.print_image;
      fr.hidden = true; $('.view', el).append(im, cp);
      dropButtons(); return;
    }
    if (o.noframes || NOFRAMES) { showFb(s.title, 'Live view. Shown in the interactive deck, not in this preview or PDF.'); dropButtons(); return; }
    if (sw) sw.addEventListener('click', e => {
      const d = e.target.dataset; if (!d || d.k == null) return;
      const it = s.switch[+d.k];
      sw.querySelectorAll('span').forEach(x => x.classList.toggle('on', x === e.target));
      if (it.cmd) { try { fr.contentWindow.postMessage({ type: 'proximesh-deck', cmd: it.cmd, value: it.value }, '*'); } catch (err) { } } else setMode(el, it.m);
    });
    $('[data-retry]', el).addEventListener('click', () => start(el));
    const rp = $('[data-fbreplay]', el); if (rp) rp.addEventListener('click', () => setMode(el, 'replay'));
  }
  function sceneUrl(st) {
    const u = (st.s.scene === 'sim' ? P.get('sim') : P.get('dash')) || st.s.url, rp = st.s.replay_param;
    return st.mode === 'replay' && rp ? u + (u.includes('?') ? '&' : '?') + rp : u;
  }
  async function probe(url) {
    const same = new URL(url, location.href).origin === location.origin;
    const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), 2500);
    try { const r = await fetch(url, same ? { signal: ctl.signal, cache: 'no-store' } : { mode: 'no-cors', signal: ctl.signal, cache: 'no-store' }); return same ? r.ok : true; }
    catch (e) { return false; } finally { clearTimeout(t); }
  }
  async function start(el) {
    const st = scenes.get(el); if (!st) return;
    const url = sceneUrl(st);
    const ok = await probe(url);
    if (!el.isConnected) return;
    if (!ok) { st.showFb(st.s.fb_head || 'Page offline', (st.s.fb_text || 'Could not reach ') + (st.s.fb_text ? '' : new URL(url, location.href).host + '. Start it, then Retry.')); return; }
    st.fb.classList.remove('on'); st.fr.hidden = false; st.fr.src = url; st.started = true;
    st.fr.addEventListener('load', () => { try { st.fr.contentWindow.postMessage({ type: 'proximesh-deck', cmd: st.mode }, '*'); } catch (e) { } }, { once: true });
  }
  function setMode(el, m) {
    const st = scenes.get(el); if (!st) return; st.mode = m;
    el.querySelectorAll('[data-m]').forEach(x => x.classList.toggle('on', x.dataset.m === m));
    st.fr.removeAttribute('src'); start(el);
  }
  function stopScene(el) { const st = scenes.get(el); if (st && st.fr) st.fr.removeAttribute('src'); }

  /* ---------- stage fit, progress ---------- */
  function fit() {
    const w = viewport.clientWidth, h = viewport.clientHeight, s = Math.min(w / 1920, h / 1080);
    stage.style.transform = `scale(${s})`; stage.style.left = (w - 1920 * s) / 2 + 'px'; stage.style.top = (h - 1080 * s) / 2 + 'px';
  }
  let prog;
  function buildProgress() {
    prog = document.createElement('div'); prog.className = 'progress'; prog.innerHTML = '<span class="cnt"></span>' + slides.map((s, i) => `<button class="pg" title="${i + 1}. ${s.title.replace('|', ' ')}" data-i="${i}"></button>`).join('');
    prog.addEventListener('click', e => { const b = e.target.closest('.pg'); if (b) goTo(+b.dataset.i); });
    stage.appendChild(prog);
    if (!document.getElementById('prog-style')) { }
  }
  function updateProgress() {
    $('.cnt', prog).textContent = `${String(cur + 1).padStart(2, '0')} / ${slides.length}`;
    prog.querySelectorAll('.pg').forEach((b, i) => { b.classList.toggle('done', i < cur); b.classList.toggle('cur', i === cur); });
    stage.classList.toggle('stage-scene', slides[cur].layout === 'scene');
    stage.classList.toggle('stage-b', slides[cur].scheme === 'b');
  }

  /* ---------- navigation ---------- */
  const clamp = (i) => Math.max(0, Math.min(slides.length - 1, i));
  function announce(n = cur) { if (chan && !FOLLOWER) chan.postMessage({ type: 'state', n, total: slides.length, ts: Date.now() }); }
  function shown(el) {
    if (!NOFRAMES && slides[cur].layout === 'scene') start(el);
    if (!FOLLOWER && !STATIC) try { history.replaceState(null, '', '#' + (cur + 1)); } catch (e) { }
    document.title = `ProxiMesh ${cur + 1}/${slides.length}: ${slides[cur].title.replace('|', ' ')}`;
  }
  async function goTo(i) {
    i = clamp(i);
    if (busy) { queued = i; return; }
    if (i === cur) return;
    const dir = i > cur ? 1 : -1, out = curEl, inn = mount(i, { base: 250, noframes: NOFRAMES });
    busy = true; announce(i);
    inn.style.transform = `translateX(${dir * 115}%)`; stage.insertBefore(inn, prog); settle(inn);
    inn.classList.add('play');
    const opt = { duration: T_SLIDE, easing: EASE, fill: 'forwards' };
    const a1 = out.animate([{ transform: 'translateX(0)' }, { transform: `translateX(${-dir * 115}%)` }], opt);
    const a2 = inn.animate([{ transform: `translateX(${dir * 115}%)` }, { transform: 'translateX(0)' }], opt);
    await Promise.all([a1.finished, a2.finished]).catch(() => { });
    a2.cancel(); inn.style.transform = '';
    stopScene(out); out.remove(); a1.cancel();
    cur = i; curEl = inn; busy = false; updateProgress(); announce(); shown(inn);
    if (queued != null) { const q = queued; queued = null; goTo(q); }
  }
  function replayBuilds() {
    if (busy) return; const old = curEl, el = mount(cur, { base: 0, noframes: NOFRAMES });
    stage.insertBefore(el, prog); settle(el); el.classList.add('play'); stopScene(old); old.remove(); curEl = el; shown(el);
  }
  const next = () => goTo(cur + 1), prev = () => goTo(cur - 1);

  /* ---------- overview, fullscreen, windows ---------- */
  let ov;
  function toggleOverview(force) {
    if (!ov) {
      ov = document.createElement('div'); ov.id = 'overview'; document.body.appendChild(ov);
    }
    const on = force != null ? force : !ov.classList.contains('on');
    if (!on) { ov.classList.remove('on'); ov.innerHTML = ''; return; }
    ov.innerHTML = '<div class="grid">' + slides.map((s, i) => `<div class="th ${i === cur ? 'cur' : ''}" data-i="${i}"><div class="inner"></div><span class="n">${i + 1}</span></div>`).join('') + '</div>';
    ov.classList.add('on');
    const th = ov.querySelectorAll('.th'), w = th[0].clientWidth;
    th.forEach((t, i) => { const inner = $('.inner', t); inner.style.transform = `scale(${w / 1920})`; const m = mount(i, { static: true, noframes: true }); inner.appendChild(m); settle(m); });
    ov.onclick = e => { const t = e.target.closest('.th'); toggleOverview(false); if (t) goTo(+t.dataset.i); };
  }
  function fullscreen() { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen && document.documentElement.requestFullscreen(); }
  const openPresenter = () => window.open('presenter.html' + (P.has('pacetest') ? '?pacetest=' + encodeURIComponent(P.get('pacetest')) : ''), 'proximesh-presenter', 'width=1500,height=900');
  const openPrint = () => window.open('index.html?print=1&autoprint=1', '_blank');

  /* ---------- input ---------- */
  let numBuf = '', numT = null, hud;
  function toast(t) { if (!hud) { hud = document.createElement('div'); hud.className = 'hud'; stage.appendChild(hud); } hud.textContent = t; hud.classList.add('on'); clearTimeout(hud._t); hud._t = setTimeout(() => hud.classList.remove('on'), 1200); }
  function key(k, ev) {
    if (ov && ov.classList.contains('on')) { if (k === 'Escape' || k === 'o' || k === 'g') { toggleOverview(false); return true; } }
    if (/^[0-9]$/.test(k)) { numBuf = (numBuf + k).slice(-2); toast('Go to ' + numBuf); clearTimeout(numT); numT = setTimeout(() => { const n = +numBuf; numBuf = ''; if (n >= 1) goTo(n - 1); }, 800); return true; }
    if (k === 'Enter' && numBuf) { clearTimeout(numT); const n = +numBuf; numBuf = ''; goTo(n - 1); return true; }
    switch (k) {
      case 'ArrowRight': case 'ArrowDown': case 'PageDown': case ' ': case 'Enter': case 'n': next(); return true;
      case 'ArrowLeft': case 'ArrowUp': case 'PageUp': case 'Backspace': prev(); return true;
      case 'Home': goTo(0); return true;
      case 'End': goTo(slides.length - 1); return true;
      case 'o': case 'g': case 'Escape': toggleOverview(); return true;
      case 'f': fullscreen(); return true;
      case 's': openPresenter(); return true;
      case 'r': replayBuilds(); return true;
      case 'P': openPrint(); return true;
    }
    return false;
  }
  function bindInput() {
    addEventListener('keydown', e => { if (e.ctrlKey || e.metaKey || e.altKey) return; if (key(e.key, e)) e.preventDefault(); });
    addEventListener('message', e => { if (e.data && e.data.type === 'proximesh-key') key(e.data.key); });
    /* a click inside a cross-origin iframe moves keyboard focus into it; take it back so arrows keep advancing slides. Belt and braces:
       blur event, a short poll, and embedded pages may also forward keys with postMessage {type:'proximesh-key'}. */
    const reclaim = () => { const a = document.activeElement; if (a && a.tagName === 'IFRAME') { a.blur(); window.focus(); } };
    addEventListener('blur', () => { setTimeout(reclaim, 20); setTimeout(reclaim, 200); });
    setInterval(reclaim, 400);
    let wheelT = 0;
    addEventListener('wheel', e => { if (ov && ov.classList.contains('on')) return; const n = Date.now(); if (n - wheelT < 900 || Math.abs(e.deltaY) < 40) return; wheelT = n; e.deltaY > 0 ? next() : prev(); }, { passive: true });
  }

  /* ---------- boot ---------- */
  async function boot() {
    const sl = await fetch('slides.json').then(r => r.json());
    slides = sl.slides; window.DECK = { slides, meta: sl.meta };
    addEventListener('resize', fit); fit();
    await (document.fonts && document.fonts.ready);
    if (PRINT) {
      document.body.classList.add('print'); stage.innerHTML = '';
      slides.forEach((s, i) => { const m = mount(i, { static: true, noframes: true }); stage.appendChild(m); settle(m); });
      if (P.has('autoprint')) setTimeout(() => print(), 800);
      window.__ready = true; return;
    }
    buildProgress();
    let start0 = clamp((+(P.get('s') || location.hash.slice(1) || 1)) - 1 + (FOLLOWER ? 0 : 0));
    if (STATIC || FOLLOWER) start0 = clamp(start0 + (STATIC && !FOLLOWER ? OFFSET : 0));
    cur = start0; curEl = mount(cur, { static: STATIC, noframes: NOFRAMES }); stage.insertBefore(curEl, prog); settle(curEl);
    if (!STATIC) curEl.classList.add('play');
    updateProgress(); shown(curEl); announce();
    if (STATIC || FOLLOWER) prog.style.display = 'none';
    if (!FOLLOWER && !STATIC) bindInput();
    if (chan) chan.onmessage = (e) => {
      const m = e.data;
      if (FOLLOWER) { if (m.type === 'state') { const n = clamp(m.n + OFFSET); if (STATIC) swapStatic(n); else goTo(n); } return; }
      if (m.type === 'hello') announce();
      if (m.type === 'cmd') { if (m.cmd === 'next') next(); else if (m.cmd === 'prev') prev(); else if (m.cmd === 'goto') goTo(m.n); else if (m.cmd === 'replay') replayBuilds(); }
    };
    if (FOLLOWER && chan) chan.postMessage({ type: 'hello' });
    window.__ready = true;
  }
  function swapStatic(n) { if (n === cur) return; const el = mount(n, { static: true, noframes: true }); stage.insertBefore(el, prog); settle(el); curEl.remove(); curEl = el; cur = n; el.classList.add('static'); }
  window.__deck = { goTo, next, prev, get cur() { return cur; }, get busy() { return busy; } };
  boot().catch(e => { document.body.insertAdjacentHTML('beforeend', `<pre style="position:fixed;left:20px;top:20px;background:#fff;color:#900;padding:20px;z-index:999">Deck failed to load: ${e}\nServe this folder over HTTP (python serve.py), not file://</pre>`); });
})();
