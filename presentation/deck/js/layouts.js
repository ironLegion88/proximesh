/* Layout renderers: (slide, ctx) -> html string. Content comes from slides.json; numbers from data/results.json. */
(function (g) {
  const L = {};

  const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');

  const title = (s, cls = 'a-left rot-l') =>
    `<h1 class="title display ${cls}" data-jitter${s.tsize ? ` style="font-size:${s.tsize}px"` : ''}>${s.title.split('|').map(l => `<span class="ln">${esc(l)}</span>`).join('')}</h1>`;
  const ROTS = [-3, 2, -2, 3];
  const badge = (t, i = 0) => `<span class="stamp ${t.type} a-slam" style="--i:${i};--rot:${ROTS[i % 4]}deg">${esc(t.text)}</span>`;
  const tags = (s) => `<div class="tags stagger" style="--d:1300ms">${(s.tags || []).map((t, i) => badge(t, i)).join('')}</div>`;
  /* placed sticker: stk(name, width, x, y, rot, delay[, extra classes]) ; x/y are stage px (right/bottom via {r:..}/{b:..}) */
  const stk = (n, w, x, y, rot, d, cls = 'wig', ex = '') => `<i class="stk stk-${n} abs a-pop ${cls}" style="--s:${w}px;--rot:${rot}deg;--d:${d}ms;${x.r != null ? 'right:' + x.r : 'left:' + x}px;${y.b != null ? 'bottom:' + y.b : 'top:' + y}px;${ex}"></i>`;
  const tape = (cls = '', st = '') => `<i class="tape-img ${cls}" style="${st}"></i>`;
  const framed = (inner, cap, cls = '', rot = -1) => `<div class="polaroid framed a-up ${cls}" style="--rot:${rot}deg;--d:250ms">${tape('corner')}${tape('corner r')}<div class="photo">${inner}</div><div class="cap">${esc(cap)}</div></div>`;
  const stars = (x, y, d) => `<span class="star a-pop abs" style="left:${x}px;top:${y}px;--d:${d}ms"></span>`;
  const bullets = (arr, ctx, extra = '') => `<ul class="bul stagger ${extra}">${arr.map((b, i) => `<li class="a-left" style="--i:${i};--d:350ms">${ctx.tpl(b)}</li>`).join('')}</ul>`;

  L.cover = (s, ctx) => `
    <div class="cover">
    <div class="art a-right" style="--d:420ms">${DeckArt.cover(ctx)}</div>
    ${stk('cat-3', 430, { r: 30 }, 40, 4, 900, 'wig cat')}
    ${title(s, 'a-left')}
    <div class="sub body-t a-left" style="--d:250ms">${esc(s.sub)}</div>
    <div class="band a-left" style="--d:350ms">${esc(s.band)}</div>
    <div class="bl stagger">${s.bullets.map((b, i) => `<div class="a-left" style="--i:${i};--d:450ms"><span class="num-bullet">${i + 1})</span>${esc(b)}</div>`).join('')}</div>
    <div class="sticker-gray abs a-pop wig" style="right:640px;top:215px;--d:1100ms;--rot:-6deg"><span class="display" style="font-size:90px;filter:none">?</span></div>
    ${stk('sparkle', 90, 1100, 70, 10, 1500)}
    </div>${tags(s)}`;

  L.split = (s, ctx) => `
    <div class="split ${s.paras ? '' : 'noparas'}">
    ${title(s)}
    <div class="col">${(s.paras || []).map((p, i) => `<p class="a-left" style="--d:${250 + i * 100}ms">${ctx.tpl(p)}</p>`).join('')}
      ${bullets(s.bullets || [], ctx)}</div>
    <div class="artbox">${s.frame ? framed(DeckArt[s.art](ctx), s.frame, 'tb', 1.2) : DeckArt[s.art](ctx)}</div>
    ${stk(s.cat || 'cat-2', s.cat_w || 190, s.cat_x || 1250, s.cat_y || 890, -5, 1500)}${stk('sparkle', 90, 880, 70, -8, 1700)}
    </div>${tags(s)}`;

  L.art = (s, ctx) => `
    <div class="art">
    ${title(s)}
    <div class="cap-r a-right" style="--d:300ms">${ctx.tpl(s.caption)}</div>
    <div class="artbox">${framed(DeckArt[s.art](ctx), s.fig, 'arch', -.6)}
      ${(s.stamps || []).map((t, i) => `<span class="stamp ${t.type} a-slam abs" style="--d:${1900 + i * 350}ms;--rot:${t.rot || -5}deg;left:${t.x}px;top:${t.y}px;font-size:${t.size || 28}px">${esc(t.text)}</span>`).join('')}</div>
    ${stk(s.cat || 'cat-chip', 120, 1730, 905, 6, 1600)}${stk('star-solid', 50, 1850, 4, 0, 1800, 'wig')}
    </div>${tags(s)}`;

  /* made in the lab: tilted polaroids; a build photo from assets/photos/ replaces the render when the file exists */
  L.lab = (s, ctx) => `
    <div class="lab">
    ${title(s)}
    <div class="col">${(s.paras || []).map((p, i) => `<p class="a-left" style="--d:${250 + i * 100}ms">${ctx.tpl(p)}</p>`).join('')}</div>
    <div class="shots stagger">${s.items.map((it, i) => `<div class="polaroid a-up shot" style="--i:${i};--d:300ms;--rot:${[-3, 2, -2, 3, -2, 2][i % 6]}deg">${tape('corner')}
      <div class="photo"><img src="${esc(it.photo)}" data-render="${esc(it.render)}" alt="${esc(it.cap)}" onerror="if(!this.dataset.fb){this.dataset.fb=1;this.src=this.dataset.render;this.classList.add('render')}"></div>
      <div class="cap">${esc(it.cap)}</div></div>`).join('')}</div>
    ${stk('camera', 170, 120, 790, -6, 1500)}${stk('sparkle', 80, 640, 50, 8, 1700)}
    </div>${tags(s)}`;

  L.cards = (s, ctx) => `
    <div class="cards">
    ${title(s)}
    <div class="cgrid stagger">${s.cards.map((c, i) => `<div class="card a-up ${c.hot ? 'hot' : ''}" style="--i:${i};--d:300ms;--rot:${[-1, .8, -.6, 1, -.8, .6][i % 6]}deg"><h3>${esc(c.h)}</h3>${c.stamp ? `<span class="stamp sm ${c.stamp.type}">${esc(c.stamp.text)}</span>` : ''}<p>${ctx.tpl(c.t)}</p></div>`).join('')}</div>
    </div>${stk(s.cat || 'cat-5', 470, 1380, 40, 3, 1400)}${stk('exclaim', 110, 1330, 190, -8, 1700)}${tags(s)}`;

  L.scene = (s, ctx) => {
    const sim = s.scene === 'sim', R = 'position:relative;left:auto;top:auto';
    const sw = (s.switch || []).map((it, i) => `<span class="${i === 0 ? 'on' : ''}" data-k="${i}" ${it.m ? `data-m="${it.m}"` : ''}>${esc(it.label)}</span>`).join('');
    return `
    <div class="scene ${(s.switch || []).length > 3 ? 'many' : ''}" data-scene="${s.scene}">
    <div class="hdr"><div class="stitle display a-left" data-jitter style="filter:none">${esc(s.title)}</div>
      <div class="react" ${(s.switch || []).length > 3 ? 'hidden' : ''}>${sim ? stk('cat-laptop', 150, 0, 0, -6, 700, 'wig r', R) + stk('plane', 90, 0, 0, 8, 900, 'wig r', R) + stk('sparkle', 70, 0, 0, 0, 1100, 'wig r', R)
        : stk('cat-headset', 150, 0, 0, -6, 700, 'wig r', R) + stk('lightning', 80, 0, 0, 8, 900, 'wig r', R) + stk('wifi', 80, 0, 0, -4, 1100, 'wig r', R)}</div>
      <div class="sp"></div>
      ${sw ? `<div class="sw" data-sw>${sw}</div>` : ''}</div>
    <div class="view"><iframe title="${esc(s.title)}" allow="fullscreen" hidden></iframe>
      <div class="offline">
        <div class="mock">${ctx.mockPanel(s)}${stk('cat-2', 220, { r: -50 }, -60, 6, 400)}${stk('question', 100, -30, -40, -10, 600)}</div>
        <div class="msg"><h2 data-fbh></h2><p data-fbp></p><p>${esc(s.start_hint || '')}</p>
          <button class="btn" data-retry>Retry</button>${s.replay_param ? '<button class="btn" data-fbreplay>Show replay</button>' : ''}</div></div></div>
    <div class="scene-q"><span class="q">${esc(s.qualifier || '')}</span>${(s.tags || []).map((t, i) => badge(t, i)).join('')}</div>
    ${s.caveat ? `<div class="cav-card a-pop" style="--d:900ms;--rot:-1.5deg">${tape('corner')}<b>Caveat</b> ${esc(s.caveat)}</div>` : ''}
    </div>`;
  };

  L.limits = (s, ctx) => `
    <div class="limits">
    ${title(s)}
    <div class="l card torn a-left" style="--d:300ms"><h3>${esc(s.left_h || 'Limits')}</h3>${bullets(s.limits, ctx)}</div>
    <div class="n card a-right" style="--d:450ms"><h3>${esc(s.right_h || 'Next')}</h3>${bullets(s.next, ctx)}</div>
    </div>${stk('cat-stopwatch', 200, 1100, 60, 6, 1400)}${stk('squiggle', 330, 1380, 120, 0, 1600)}${tags(s)}`;

  L.closing = (s, ctx) => `
    <div class="closing">
    ${title(s, 'a-left')}
    ${s.script ? `<div class="script script a-up" style="--d:500ms">${esc(s.script)}</div>` : ''}
    <div class="recap stagger">${s.recap.map((r, i) => `<div class="polaroid a-right" style="--i:${i};--d:700ms;--rot:${[-4, 2, -2][i]}deg"><div class="photo"><div class="big-num">${esc(r.big)}</div></div><div class="cap">${esc(r.t)}</div></div>`).join('')}</div>
    <div class="sticker-gray abs a-pop wig" style="left:150px;top:880px;--d:1600ms;--rot:-6deg"><span class="display" style="font-size:80px;filter:none">!!</span></div>
    ${stk('cat-1', 300, 1590, 850, 4, 1600)}${stk('heart', 90, 1680, 80, 10, 1700)}${stk('sparkle', 90, 120, 100, -8, 1900)}${stars(1740, 150, 1800)}
    </div>${tags(s)}`;

  L.thanks = (s, ctx) => `
    <div class="thanks">
    <div class="tile-paper paper-light a-pop" style="--d:150ms;--rot:-1.2deg"></div>
    ${title(s, 'a-left')}
    <div class="script a-up" style="--d:700ms">${esc(s.script)}</div>
    ${stk('cat-7', 600, { r: 110 }, 190, 5, 900, 'wig cat', '--s:600px')}
    <div class="bang abs a-pop wig" style="--d:1500ms;--rot:-8deg"><span class="display" style="filter:none">!!</span></div>
    ${stk('sparkle', 90, 1230, 90, -8, 1800)}
    </div>${tags(s)}`;

  /* evidence chips + one-line limit, bottom right of claim slides. The source is in the chip tooltip. */
  L.limitLine = (s) => `<div class="limit-line a-fade" style="--d:1400ms">${(s.ev || []).map(e => `<b class="evc" title="${esc(e.id)}">${esc(e.k)}</b>`).join('')}${s.limit ? `<span class="lim"><b>Limit:</b> ${esc(s.limit)}</span>` : ''}</div>`;
  g.DeckLayouts = L;
})(window);
