/* Layout renderers: (slide, ctx) -> html string. Content comes from slides.json.
   Scheme A (datasheet, light) is the default; a slide with "scheme": "b" is drawn as a PCB (dark).
   ctx: {tpl, mockPanel, i (slide index), n (slide count), meta, b (true on scheme B)}. */
(function (g) {
  const L = {};
  const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
  const pad = (n) => String(n).padStart(2, '0');
  const ttl = (s) => s.title.replace(/\|/g, ' ');
  const LED = { live: ['l-live', 'LIVE'], recorded: ['l-rec', 'RECORDED'], mock: ['l-mock', 'MOCK'], simulated: ['l-sim', 'SIMULATED'], illustrative: ['l-ill', 'ILLUSTRATIVE'],
    'host-tested': ['l-host', 'HOST-TESTED'], designed: ['l-des', 'DESIGNED'], planned: ['l-plan', 'PLANNED'] };
  const led = (type, off) => { const [c, t] = LED[type] || ['l-ill', String(type).toUpperCase()]; return `<span class="led ${c}${off ? ' off' : ''}">${t}</span>`; };
  const tagB = (type, off) => { const [c, t] = LED[type] || ['l-ill', String(type).toUpperCase()]; return `<span class="tag ${c}${off ? ' off' : ''}"><i></i>${t}</span>`; };
  const prov = (s, ctx) => (s.tags || []).map(t => ctx.b ? tagB(t.type) : led(t.type)).join('');
  L.led = led; L.tagB = tagB;

  /* ---------- drawing furniture ---------- */
  const src = (s) => (s.ev || []).length ? `<span class="src">SRC ${(s.ev || []).map(e => `<b title="${esc(e.id)}">${esc(e.k)}</b>`).join('')}</span>` : '';
  L.frameA = (s, ctx) => `<div class="bd"></div>${DeckArt.zones}<div class="rh"><b>ProxiMesh</b>${src(s)}<span class="m">${esc(ctx.meta.course || 'EMBEDDED SYSTEMS')} · REV ${esc(ctx.meta.rev || 'A')} · ${esc(ctx.meta.date || '')}</span></div>`;
  L.endA = (s, ctx) => `<div class="tb"><div><small>PROJECT</small><b>ProxiMesh</b></div><div><small>DRAWN</small><b>${esc(ctx.meta.drawn || '')}</b></div><div><small>REV</small><b>${esc(ctx.meta.rev || 'A')}</b></div>` +
    `<div class="wide"><small>TITLE</small><b>${esc(s.sheet || ttl(s))}</b></div><div class="red"><small>SHEET</small><b>${pad(ctx.i + 1)}/${pad(ctx.n)}</b></div></div>` + (s.droppable ? `<div class="opt">OPTIONAL SHEET</div>` : '');
  L.frameB = (s, ctx) => DeckArt.board(ctx.i);
  L.endB = (s, ctx) => `<div class="mark"><b>REV ${esc(ctx.meta.rev || 'A')}</b><span>PROXIMESH · ${pad(ctx.i + 1)}/${pad(ctx.n)}</span>${s.droppable ? '<span class="opt">OPTIONAL</span>' : ''}${src(s)}</div>`;

  const head = (s, ctx) => ctx.b
    ? `<div class="pn a-up"><span class="code">${pad(ctx.i + 1)}</span><h1>${esc(ttl(s))}</h1></div><div class="tags a-fade" style="--d:250ms">${prov(s, ctx)}</div>`
    : `<div class="pn a-up"><span class="code">PM-${pad(ctx.i + 1)}</span><h1>${esc(ttl(s))}</h1></div><div class="leds a-fade" style="--d:250ms">${prov(s, ctx)}</div>`;
  const lead = (txt, ctx, st = '') => txt ? `<p class="lead a-up" style="--d:100ms;${st}">${ctx.tpl(txt)}</p>` : '';
  /* red-pen margin notes: [{t, x, y, r, size, arrow (svg path in stage px), d}] */
  const pens = (s) => (s.pens || []).map(p => `<div class="pen a-fade" style="left:${p.x}px;top:${p.y}px;--r:${p.r == null ? -3 : p.r}deg;--d:${p.d || 1000}ms;${p.size ? `font-size:${p.size}px;` : ''}${p.w ? `width:${p.w}px;white-space:normal;` : ''}">${esc(p.t).replace(/\n/g, '<br>')}</div>` +
    (p.arrow ? `<svg class="pen-ar a-fade" style="--d:${p.d || 1000}ms" viewBox="0 0 1920 1080" aria-hidden="true"><path class="ink-pen" d="${p.arrow}"/></svg>` : '')).join('');
  /* bullets: a leading "KEY: rest" becomes a mono key */
  const bul = (arr, ctx, d = 300) => `<ul class="bul">${arr.map((b, i) => { const m = /^([A-Z0-9 ,.-]{3,}):\s*(.*)$/.exec(b); return `<li class="a-up" style="--i:${i};--d:${d}ms">${m ? `<b class="k">${esc(m[1])}</b> ${ctx.tpl(m[2])}` : ctx.tpl(b)}</li>`; }).join('')}</ul>`;
  const capLine = (items) => items.length ? `<div class="cap2 a-fade" style="--d:600ms">${items.join('')}</div>` : '';

  /* ---------- A: cover ---------- */
  L.cover = (s, ctx) => {
    let q = esc(s.sub);
    if (s.circle) q = q.replace(esc(s.circle), m => `<span class="circ">${m}<svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true"><path class="ink-pen a-draw" pathLength="1" style="--d:900ms" vector-effect="non-scaling-stroke" d="M6 8 C30 -2 78 -1 95 9 C103 16 98 33 76 37 C52 41 18 40 5 31 C-3 24 1 12 14 6 C24 2 40 1 52 2"/></svg></span>`);
    const lit = (s.tags || []).map(t => t.type);
    return `<h1 class="c-title a-up">${esc(ttl(s))}</h1>
    <div class="c-band a-up" style="--d:120ms">${esc(s.band)}</div>
    <p class="c-q a-up" style="--d:220ms">${q}</p>
    <div class="c-feat a-up" style="--d:340ms"><h3><span class="m">1</span>Features</h3><ul>${s.bullets.map(b => `<li>${esc(b)}</li>`).join('')}</ul></div>
    <svg class="c-fig a-fade" style="--d:250ms" viewBox="0 0 660 700" role="img" aria-label="${esc(s.fig_alt || '')}">${DeckArt.glyph()}</svg>
    ${s.fig ? `<p class="cap2 c-cap a-fade" style="--d:700ms">${led('designed')}${esc(s.fig)}</p>` : ''}
    <div class="key a-fade" style="--d:800ms"><span class="m">LIT = THIS SLIDE</span>${['live', 'recorded', 'simulated', 'illustrative', 'host-tested', 'designed'].map(t => led(t, !lit.includes(t))).join('')}</div>
    ${pens(s)}`;
  };

  /* ---------- A: text left, figure right ---------- */
  L.split = (s, ctx) => `${head(s, ctx)}
    <div class="sp-col">${(s.paras || []).map((p, i) => `<p class="a-up" style="--d:${150 + i * 90}ms">${ctx.tpl(p)}</p>`).join('')}${bul(s.bullets || [], ctx)}</div>
    <div class="sp-art a-fade" style="--d:250ms">${DeckArt[s.art](ctx)}</div>
    ${s.fig ? `<p class="cap2 sp-cap a-fade" style="--d:700ms">${(s.tags || []).slice(0, 1).map(t => led(t.type)).join('')}${esc(s.fig)}</p>` : ''}
    ${pens(s)}`;

  /* ---------- A: lead plus a full-width figure ---------- */
  L.art = (s, ctx) => `${head(s, ctx)}${lead(s.caption, ctx, 'width:1664px')}
    <div class="art-box a-fade" style="--d:250ms">${DeckArt[s.art](ctx)}</div>
    ${capLine((s.stamps || []).map(t => `<span>${led(t.type)}${esc(t.text)}</span>`).concat(s.fig ? [`<span class="fig">${esc(s.fig)}</span>`] : []))}
    ${pens(s)}`;

  /* ---------- A: system architecture: mesh schematic and a timing capture ---------- */
  L.system = (s, ctx) => `${head(s, ctx)}${lead(s.caption, ctx, 'width:1660px')}
    <svg class="mesh a-fade" data-mesh style="--d:200ms" viewBox="0 0 1060 590" role="img" aria-label="${esc(s.mesh_alt || '')}">${DeckArt.mesh('a', { planes: s.planes, estop: s.estop })}</svg>
    <div class="cap2 sys-leg a-fade" style="--d:700ms"><div class="legrow"><span><svg width="44" height="10" aria-hidden="true"><line x1="0" y1="5" x2="44" y2="5" stroke="#2364D2" stroke-width="4.5"/></svg> ESP-NOW link, one fixed channel</span><span><svg width="44" height="10" aria-hidden="true"><line x1="0" y1="5" x2="44" y2="5" stroke="#A87D00" stroke-width="3" stroke-dasharray="10 8"/></svg> ${esc(s.legend_uwb || 'UWB range')}</span><span><svg width="44" height="10" aria-hidden="true"><line x1="0" y1="5" x2="44" y2="5" stroke="#6C7075" stroke-width="4"/></svg> USB</span><span><svg width="26" height="26" aria-hidden="true"><circle cx="13" cy="13" r="11" fill="#FFFEFA" stroke="#17191C" stroke-width="2.5"/></svg> plane</span></div>
      <div class="footrow">${(s.foot || []).map(f => `<span>${f[0] ? led(f[0]) : ''}${ctx.tpl(f[1])}</span>`).join('')}</div></div>
    <div class="sys-ttl a-fade" style="--d:400ms">${esc(s.timing_title || '')}</div>
    <svg class="sys-cap cap-panel a-fade" style="--d:400ms" viewBox="0 0 560 486" role="img" aria-label="${esc(s.timing_alt || '')}">${DeckArt.timing()}</svg>
    ${s.timing_note ? `<p class="cap2 sys-note a-fade" style="--d:900ms">${led('designed')}${s.timing_note}</p>` : ''}
    ${pens(s)}`;

  /* ---------- A: six cards ---------- */
  L.cards = (s, ctx) => `${head(s, ctx)}${lead(s.lead, ctx, 'width:1664px')}
    <div class="cgrid${s.lead ? ' with-lead' : ''}">${s.cards.map((c, i) => `<div class="card a-up${c.hot ? ' hot' : ''}" style="--i:${i};--d:200ms"><h3><span class="bal">${i + 1}</span><span class="h">${esc(c.h)}</span>${c.stamp ? led(c.stamp.type) : ''}</h3><p>${ctx.tpl(c.t)}</p></div>`).join('')}</div>
    ${pens(s)}`;

  /* ---------- scene: an embedded page (simulation viewer or dashboard) with an offline fallback ---------- */
  L.scene = (s, ctx) => {
    const many = (s.switch || []).length > 3;
    const sw = (s.switch || []).map((it, i) => `<span class="${i === 0 ? 'on' : ''}" data-k="${i}" ${it.m ? `data-m="${it.m}"` : ''}>${esc(it.label)}</span>`).join('');
    return `
    <div class="scene${many ? ' many' : ''}" data-scene="${s.scene}">
    <div class="hdr"><span class="code">PM-${pad(ctx.i + 1)}</span><div class="stitle">${esc(ttl(s))}</div><div class="sp"></div>
      ${sw ? `<div class="sw" data-sw>${sw}</div>` : ''}<span class="sheet">SHEET <b>${pad(ctx.i + 1)}/${pad(ctx.n)}</b></span></div>
    <div class="view"><iframe title="${esc(ttl(s))}" allow="fullscreen" hidden></iframe>
      <div class="offline">
        <div class="mock">${ctx.mockPanel(s)}</div>
        <div class="msg"><div class="led l-plan off">NO SIGNAL</div><h2 data-fbh></h2><p data-fbp></p><p class="hint">${esc(s.start_hint || '')}</p>
          <button class="btn" data-retry>Retry</button>${s.replay_param ? '<button class="btn ghost" data-fbreplay>Show replay</button>' : ''}</div></div></div>
    <div class="scene-q"><span class="q">${esc(s.qualifier || '')}</span><span class="leds">${(s.tags || []).map(t => led(t.type)).join('')}</span></div>
    ${s.caveat ? `<div class="cav-card a-fade" style="--d:900ms"><b>Caveat</b> ${esc(s.caveat)}</div>` : ''}
    </div>`;
  };

  /* ---------- B: made in the lab: board and CAD renders; a build photo from assets/photos/ replaces the render when present ---------- */
  L.lab = (s, ctx) => `${head(s, ctx)}
    <div class="lab-col">${(s.paras || []).map((p, i) => `<p class="a-up" style="--d:${150 + i * 90}ms">${ctx.tpl(p)}</p>`).join('')}</div>
    <div class="lab-grid">${s.items.map((it, i) => `<figure class="lab-it a-up" style="--i:${i};--d:250ms"><div class="ph">
      <img src="${esc(it.photo)}" data-render="${esc(it.render)}" alt="${esc(it.cap)}" onerror="if(!this.dataset.fb){this.dataset.fb=1;this.src=this.dataset.render;this.classList.add('render')}"></div>
      <figcaption><span class="ref">${esc(it.ref || pad(i + 1))}</span>${esc(it.cap)}</figcaption></figure>`).join('')}</div>
    ${s.note ? `<p class="note a-fade" style="--d:900ms">${esc(s.note)}</p>` : ''}`;

  /* ---------- A: limits and next steps ---------- */
  L.limits = (s, ctx) => `${head(s, ctx)}${lead(s.lead, ctx)}
    <div class="lim l a-up" style="--d:200ms"><h3><span class="m">A</span>${esc(s.left_h || 'Limits')}</h3><ul class="chk">${s.limits.map(t => `<li>${ctx.tpl(t)}</li>`).join('')}</ul></div>
    <div class="lim r a-up" style="--d:320ms"><h3><span class="m">B</span>${esc(s.right_h || 'Next')}</h3><ul class="chk">${s.next.map(t => `<li>${ctx.tpl(t)}</li>`).join('')}</ul></div>
    ${pens(s)}`;

  /* ---------- A: questions, with three numbers ---------- */
  L.closing = (s, ctx) => `<h1 class="q-title a-up">${esc(ttl(s))}</h1><div class="leds a-fade" style="--d:250ms">${prov(s, ctx)}</div>
    <div class="recap">${s.recap.map((r, i) => `<div class="spec a-up" style="--i:${i};--d:300ms"><small>${esc(r.k || ['CHECKS', 'BOARDS', 'ZONE'][i] || '')}</small><div class="big">${esc(r.big)}</div><p>${esc(r.t)}</p></div>`).join('')}</div>
    ${pens(s)}`;

  /* ---------- A: thank you ---------- */
  L.thanks = (s, ctx) => `<h1 class="t-title a-up">${esc(ttl(s))}</h1>
    <div class="pen t-pen a-fade" style="--d:600ms;--r:-3deg">${esc(s.script || '')}</div>
    <svg class="t-fig a-fade" style="--d:300ms" viewBox="0 0 660 700" aria-hidden="true">${DeckArt.glyph()}</svg>
    <div class="leds t-leds a-fade" style="--d:250ms">${prov(s, ctx)}</div>`;

  /* ---------- B (dark) or A (light): a render with callouts; tips sit on image pixels taken from the render's JSON ---------- */
  L.hw = (s, ctx) => {
    const parts = [];
    let imgs = '';
    (s.renders || []).forEach((r, ri) => {
      const [c0, c1, c2, c3] = r.crop || [0, 0, r.w, r.h], cw = c2 - c0, ch = c3 - c1, [bx, by, bw, bh] = r.box;
      const sc = Math.min(bw / cw, bh / ch), ox = bx + (bw - cw * sc) / 2 - c0 * sc, oy = by + (bh - ch * sc) / 2 - c1 * sc;
      imgs += `<img class="rend a-fade" style="--d:${150 + ri * 120}ms;left:${ox.toFixed(1)}px;top:${oy.toFixed(1)}px;width:${(r.w * sc).toFixed(1)}px;height:${(r.h * sc).toFixed(1)}px" src="${esc(r.src)}" alt="${esc(r.alt || '')}">`;
      if (r.label) imgs += `<div class="rlab a-fade" style="--d:${200 + ri * 120}ms;left:${bx}px;top:${by - 52}px;width:${bw}px"><span class="ref">${esc(r.ref || '')}</span>${esc(r.label)}</div>`;
      if (r.stamp) imgs += `<div class="rstamp a-fade" style="--d:600ms;left:${bx + bw}px;top:${by - 50}px">${ctx.b ? tagB('designed') : led('designed')}</div>`;
      r._sc = sc; r._ox = ox; r._oy = oy;
    });
    (s.parts || []).forEach((p, i) => {
      const r = s.renders[p.r || 0];
      parts.push({ side: p.side, box: p.box, w: p.w, from: p.from, pts: p.at.map(([x, y]) => [+(r._ox + x * r._sc).toFixed(1), +(r._oy + y * r._sc).toFixed(1)]) });
    });
    const cfg = Object.assign({ top: 290, gap: 10, lim: { l: 1000, r: 1000 }, lx: 128, rx: 1372, w: 420 }, s.callouts || {});
    cfg.parts = parts;
    const co = (s.parts || []).map((p, i) => {
      const pos = p.box ? `left:${p.box[0]}px;top:${p.box[1]}px` : `${p.side === 'l' ? `left:${cfg.lx}px` : `left:${cfg.rx}px`};top:${cfg.top}px`;
      return `<div class="co a-fade" data-n="${i}" style="--d:${500 + i * 60}ms;${pos};width:${p.w || cfg.w}px"><h4>${p.ref ? `<span class="rd">${esc(p.ref)}</span>` : ''}${esc(p.name)}</h4>${p.t ? `<p>${esc(p.t)}</p>` : ''}</div>`;
    }).join('');
    return `${head(s, ctx)}${lead(s.lead, ctx, 'width:1560px')}
    <div class="hwbox" data-callouts="${esc(JSON.stringify(cfg))}">${imgs}${co}<svg class="ld a-fade" style="--d:700ms" viewBox="0 0 1920 1080" aria-hidden="true"></svg></div>
    ${s.note ? `<p class="note a-fade" style="--d:900ms;${s.note_at ? `left:${s.note_at[0]}px;top:${s.note_at[1]}px` : ''}">${esc(s.note)}</p>` : ''}`;
  };

  /* after a slide is in the DOM: stack the side callouts by measured height and draw their leader lines */
  L.settle = (root) => root.querySelectorAll('[data-callouts]').forEach(host => {
    const cfg = JSON.parse(host.dataset.callouts), svg = host.querySelector('svg.ld'), els = [...host.querySelectorAll('.co')];
    if (!svg || !els.length) return;
    const P = cfg.parts.map((p, i) => Object.assign({ i, el: els[i] }, p));
    ['l', 'r'].forEach(side => {
      const ps = P.filter(p => p.side === side && !p.box).sort((a, b) => a.pts[0][1] - b.pts[0][1]);
      if (!ps.length) return;
      const hs = ps.map(p => p.el.offsetHeight), ideal = ps.map(p => p.pts[0][1] - 30), t = ideal.slice();
      for (let i = 0; i < t.length; i++) t[i] = Math.max(t[i], i ? t[i - 1] + hs[i - 1] + cfg.gap : cfg.top);
      const d = Math.min(t.reduce((a, v, i) => a + v - ideal[i], 0) / t.length, t[0] - cfg.top);
      if (d > 0) for (let i = 0; i < t.length; i++) t[i] -= d;
      for (let i = t.length - 1; i >= 0; i--) t[i] = Math.min(t[i], i === t.length - 1 ? cfg.lim[side] - hs[i] : t[i + 1] - hs[i] - cfg.gap);
      ps.forEach((p, i) => { p.el.style.top = t[i] + 'px'; p.ly = t[i] + 30; });
    });
    svg.innerHTML = P.map(p => {
      const e = p.el, x0 = e.offsetLeft, y0 = e.offsetTop, w = e.offsetWidth, h = e.offsetHeight;
      return p.pts.map(([x, y]) => {
        let d;
        if (!p.box) { const ex = p.side === 'l' ? x0 + w : x0, el = p.side === 'l' ? ex + 24 : ex - 24; d = `M${ex} ${p.ly} H${el} L${x} ${y}`; }
        else {
          const f = p.from || (y < y0 ? 't' : y > y0 + h ? 'b' : x < x0 ? 'l' : 'r');
          const cx = Math.max(x0 + 24, Math.min(x0 + w - 24, x)), cy = Math.max(y0 + 20, Math.min(y0 + h - 20, y));
          d = f === 't' ? `M${cx} ${y0} L${x} ${y}` : f === 'b' ? `M${cx} ${y0 + h} L${x} ${y}` : f === 'l' ? `M${x0} ${cy} L${x} ${y}` : `M${x0 + w} ${cy} L${x} ${y}`;
        }
        return `<path d="${d}"/><circle class="ring" cx="${x}" cy="${y}" r="11"/><circle class="dot" cx="${x}" cy="${y}" r="6"/>`;
      }).join('');
    }).join('');
  });

  g.DeckLayouts = L;
})(window);
