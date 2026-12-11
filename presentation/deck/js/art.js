/* Hand-built SVG art for the deck, drawn as datasheet line art (scheme A): ink outlines on paper, light hatching,
   blue ESP-NOW links, amber dashed UWB ranges, red pen for what fails. Original drawings: car, UGV, anchors on stands,
   mesh nodes, coordinator, zone, stop line; the Glyph wiring figure, the mesh schematic and the timing capture.
   Each A.name(ctx) returns SVG markup. */
(function (g) {
  const INK = '#17191C', PAPER = '#FFFEFA', PAP2 = '#ECE9DF', GREY = '#62666B', DAT = '#2364D2', UWB = '#A87D00', PEN = '#D3261E';
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const defs = (id) => `<defs>
    <pattern id="ht-${id}" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="12" stroke="${INK}" stroke-width="1.6" opacity=".28"/></pattern>
    <pattern id="hl-${id}" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><line x1="0" y1="0" x2="0" y2="12" stroke="${INK}" stroke-width="1.4" opacity=".16"/></pattern>
    <pattern id="hz-${id}" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="14" stroke="${INK}" stroke-width="1.5" opacity=".2"/></pattern>
    <marker id="ar-${id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="${INK}"/></marker>
  </defs>`;
  const T = (x, y, txt, sz = 28, cls = 'axis-t', anchor = 'middle', extra = '') => `<text x="${x}" y="${y}" text-anchor="${anchor}" class="${cls}" style="font-size:${sz}px;${extra}">${txt}</text>`;
  /* radio arcs, opening upward from (x, y) */
  const arcs = (x, y, n = 3, col = DAT) => Array.from({ length: n }, (_, i) => `<path d="M${x - 14 - i * 14} ${y - 10 - i * 12}a${20 + i * 18} ${20 + i * 18} 0 0 1 ${28 + i * 28} 0" fill="none" stroke="${col}" stroke-width="4" stroke-linecap="round"/>`).join('');
  /* a boxed label (was a sticky note) */
  const sticky = (x, y, w, h, txt, rot, d, sz = 26) => `<g class="a-fade" style="--d:${d}ms"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${PAPER}" stroke="${INK}" stroke-width="2.5"/>${T(x + w / 2, y + h / 2 + sz * .36, txt, sz, 'lab-t')}</g>`;
  /* plane tag: a numbered balloon and a boxed label, as on an assembly drawing */
  const planeTag = (x, y, n, txt, rot, d, w = 330) => `<g class="a-fade" style="--d:${d}ms"><rect x="${x}" y="${y}" width="${w}" height="50" fill="${PAPER}" stroke="${INK}" stroke-width="2.5"/><circle cx="${x + 27}" cy="${y + 25}" r="17" fill="${PAPER}" stroke="${INK}" stroke-width="2.5"/>${T(x + 27, y + 33, n, 22, 'num-t')}${T(x + 54, y + 34, txt, 26, 'lab-t', 'start')}</g>`;

  /* ---- parts ---- */
  /* demo car, side view: printed body, deck, controller board, BU03 mast 160 mm up, four wheels (two visible). Width about 270. */
  const car = (id, x, y, s, rot) => `<g transform="translate(${x} ${y}) scale(${s}) rotate(${rot || 0})">
    <rect x="12" y="68" width="250" height="66" rx="10" fill="${PAPER}" stroke="${INK}" stroke-width="4.5"/><rect x="12" y="68" width="250" height="66" rx="10" fill="url(#ht-${id})"/>
    <rect x="30" y="56" width="214" height="12" fill="${PAP2}" stroke="${INK}" stroke-width="3"/>
    <rect x="62" y="34" width="86" height="22" rx="2" fill="${PAPER}" stroke="${INK}" stroke-width="3.5"/><g fill="#D9B44A" stroke="${INK}" stroke-width="1.5"><rect x="70" y="41" width="8" height="8"/><rect x="86" y="41" width="8" height="8"/><rect x="102" y="41" width="8" height="8"/></g>
    <rect x="199" y="-70" width="10" height="126" fill="${PAPER}" stroke="${INK}" stroke-width="3"/><rect x="180" y="-118" width="48" height="50" rx="3" fill="${PAPER}" stroke="${INK}" stroke-width="4"/><circle cx="204" cy="-93" r="9" fill="none" stroke="${INK}" stroke-width="3.5"/>
    ${arcs(204, -128, 2, UWB)}
    <g fill="${INK}"><circle cx="62" cy="140" r="32"/><circle cx="212" cy="140" r="32"/></g><g fill="${PAPER}"><circle cx="62" cy="140" r="11"/><circle cx="212" cy="140" r="11"/></g></g>`;
  /* UGV, side view: bigger body, Jetson box, tag on a short mast. Width about 400. */
  const ugv = (id, x, y, s, rot) => `<g transform="translate(${x} ${y}) scale(${s}) rotate(${rot || 0})">
    <rect x="10" y="70" width="380" height="96" rx="14" fill="${PAPER}" stroke="${INK}" stroke-width="4.5"/><rect x="10" y="70" width="380" height="96" rx="14" fill="url(#hl-${id})"/>
    <rect x="50" y="22" width="150" height="50" rx="6" fill="${PAPER}" stroke="${INK}" stroke-width="4"/>
    <rect x="72" y="35" width="52" height="24" fill="${PAP2}" stroke="${INK}" stroke-width="2.5"/>${T(160, 54, 'JETSON', 15, 'num-t')}
    <rect x="300" y="-26" width="10" height="98" fill="${PAPER}" stroke="${INK}" stroke-width="3"/><rect x="282" y="-62" width="46" height="40" rx="3" fill="${PAPER}" stroke="${INK}" stroke-width="4"/><circle cx="305" cy="-42" r="8" fill="none" stroke="${INK}" stroke-width="3.5"/>
    ${arcs(305, -70, 2, UWB)}
    <g fill="${INK}"><circle cx="70" cy="178" r="38"/><circle cx="200" cy="178" r="38"/><circle cx="330" cy="178" r="38"/></g><g fill="${PAPER}"><circle cx="70" cy="178" r="13"/><circle cx="200" cy="178" r="13"/><circle cx="330" cy="178" r="13"/></g></g>`;
  /* UWB anchor on a printed stand: base plate, mast, box with an antenna mark. Height about 230. */
  const anchor = (id, x, y, s, label) => `<g transform="translate(${x} ${y}) scale(${s})">
    <path d="M-44 220l10-22h68l10 22z" fill="${PAP2}" stroke="${INK}" stroke-width="4"/><rect x="-5" y="40" width="10" height="158" fill="${PAPER}" stroke="${INK}" stroke-width="3.5"/>
    <rect x="-26" y="-18" width="52" height="64" rx="4" fill="${PAPER}" stroke="${INK}" stroke-width="5"/><rect x="-26" y="-18" width="52" height="64" rx="4" fill="url(#ht-${id})"/><path d="M0 4V-8M-10 -18L0 -8L10 -18" fill="none" stroke="${UWB}" stroke-width="5" stroke-linejoin="round"/>
    ${label ? `<text x="0" y="250" text-anchor="middle" class="lab-t" style="font-size:30px">${label}</text>` : ''}</g>`;
  /* mesh node: Glyph S3 in a box with a small screen. Width about 110. The coordinator is drawn in signal yellow. */
  const node = (id, x, y, s, label, hot) => `<g transform="translate(${x} ${y}) scale(${s})">
    <rect x="0" y="0" width="110" height="84" rx="6" fill="${hot ? '#FCE7A0' : PAPER}" stroke="${INK}" stroke-width="5"/>
    <rect x="14" y="14" width="56" height="40" fill="${INK}"/><path d="M20 44l12-12 10 8 14-16" fill="none" stroke="#5AA9FF" stroke-width="3"/>
    <circle cx="90" cy="26" r="9" fill="none" stroke="${INK}" stroke-width="3.5"/><circle cx="90" cy="26" r="3" fill="${INK}"/>
    <g fill="#D9B44A" stroke="${INK}" stroke-width="1.5"><rect x="14" y="64" width="12" height="9"/><rect x="32" y="64" width="12" height="9"/><rect x="50" y="64" width="12" height="9"/></g>
    ${label ? `<text x="55" y="122" text-anchor="middle" class="lab-t" style="font-size:26px">${label}</text>` : ''}</g>`;
  const laptop = (id, x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})">
    <rect x="0" y="0" width="260" height="170" rx="8" fill="${PAPER}" stroke="${INK}" stroke-width="5"/>
    <rect x="18" y="18" width="224" height="132" fill="#111418"/>
    <path d="M30 120l40-44 36 26 44-58 40 46 30-20" fill="none" stroke="#5AA9FF" stroke-width="5" stroke-linejoin="round"/><circle cx="70" cy="76" r="6" fill="#FFC22E"/><circle cx="150" cy="44" r="6" fill="#FFC22E"/>
    <path d="M-20 180h300l-18 24H-2z" fill="${PAP2}" stroke="${INK}" stroke-width="4" stroke-linejoin="round"/></g>`;
  /* shared zone: hatched rectangle with a dashed border. (x, y) top-left, w x h. */
  const zone = (id, x, y, w, h, d) => `<g class="a-fade" style="--d:${d}ms"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="url(#hz-${id})" stroke="${INK}" stroke-width="4" stroke-dasharray="14 8"/></g>`;
  const stopLine = (x, y1, y2, d) => `<g class="a-fade" style="--d:${d}ms"><path d="M${x} ${y1}V${y2}" stroke="${INK}" stroke-width="9"/></g>`;
  const server = (id, x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})"><rect x="0" y="0" width="150" height="190" rx="6" fill="${PAPER}" stroke="${INK}" stroke-width="5"/><rect x="0" y="0" width="150" height="190" rx="6" fill="url(#hl-${id})"/>
    <g fill="${PAPER}" stroke="${INK}" stroke-width="3.5"><rect x="16" y="18" width="118" height="34"/><rect x="16" y="66" width="118" height="34"/><rect x="16" y="114" width="118" height="34"/></g><g fill="${INK}"><circle cx="34" cy="35" r="5"/><circle cx="34" cy="83" r="5"/><circle cx="34" cy="131" r="5"/></g></g>`;
  /* red-pen cross: this is what fails */
  const cross = (x, y, s, d) => `<g class="a-fade" style="--d:${d}ms"><path d="M${x - s} ${y - s * .9}C${x - s * .3} ${y - s * .3} ${x + s * .4} ${y + s * .45} ${x + s} ${y + s}M${x + s * .95} ${y - s}C${x + s * .2} ${y - s * .2} ${x - s * .4} ${y + s * .5} ${x - s} ${y + s * .95}" fill="none" stroke="${PEN}" stroke-width="11" stroke-linecap="round"/></g>`;
  const link = (d, dly, w = 4.5, dash = '') => `<path class="a-fade" style="--d:${dly}ms" d="${d}" fill="none" stroke="${DAT}" stroke-width="${w}" ${dash ? `stroke-dasharray="${dash}"` : ''} stroke-linecap="round" stroke-linejoin="round"/>`;
  const uwbArc = (d, dly) => `<path class="a-fade" style="--d:${dly}ms" d="${d}" fill="none" stroke="${UWB}" stroke-width="4" stroke-dasharray="10 8" stroke-linecap="round"/>`;

  const A = {};

  /* the problem: no server, no GPS, two vehicles at one zone */
  A.floor = () => `<svg viewBox="0 0 860 880">${defs('fl')}
    <g class="a-fade" style="--d:300ms">${server('fl', 40, 60, 1.05)}${cross(118, 165, 80, 900)}</g>
    ${T(118, 310, 'ONE SERVER', 30, 'lab-t')}${T(118, 344, 'one point of failure', 25)}
    <g class="a-fade" style="--d:500ms"><circle cx="640" cy="170" r="96" fill="${PAPER}" stroke="${INK}" stroke-width="5"/><circle cx="640" cy="170" r="96" fill="url(#hl-fl)"/>
      <g transform="rotate(-30 640 170)"><rect x="600" y="152" width="80" height="36" fill="${PAP2}" stroke="${INK}" stroke-width="3.5"/><rect x="544" y="148" width="40" height="22" fill="${PAPER}" stroke="${INK}" stroke-width="3"/><rect x="696" y="170" width="40" height="22" fill="${PAPER}" stroke="${INK}" stroke-width="3"/></g>${cross(640, 170, 80, 1100)}</g>
    ${T(640, 310, 'GPS', 30, 'lab-t')}${T(640, 344, 'no sky indoors', 25)}
    ${zone('fl', 250, 520, 360, 240, 900)}
    ${stopLine(238, 530, 770, 1200)}${stopLine(622, 530, 770, 1300)}
    <path d="M10 830H850" stroke="${GREY}" stroke-width="2.5" stroke-dasharray="22 6 4 6"/>
    <g class="a-fade" style="--d:400ms">${car('fl', 0, 640, .72, 0)}</g>
    <g class="a-fade" style="--d:550ms">${ugv('fl', 560, 618, .68, 0)}</g>
    <text x="430" y="500" text-anchor="middle" class="pen-t a-fade" style="--d:1500ms;font-size:96px">?</text>
    ${T(430, 868, 'two builders, one floor', 26, 'axis-t')}</svg>`;

  /* v0.4 to now: two nodes and a 2 m gate, grown into a mesh with positions and coordination */
  A.growth = () => `<svg viewBox="0 0 860 880">${defs('gr')}
    <g class="a-fade" style="--d:200ms"><rect x="20" y="30" width="560" height="320" fill="${PAPER}" stroke="${INK}" stroke-width="3"/>
      ${node('gr1', 60, 130, .95, 'node 1')}${node('gr2', 410, 130, .95, 'node 2')}
      <path d="M180 190H410" stroke="${UWB}" stroke-width="4" stroke-dasharray="10 8" stroke-linecap="round"/>
      <path d="M180 245V270H410V245" fill="none" stroke="${INK}" stroke-width="3"/>${T(295, 308, '2 M UWB GATE', 28, 'lab-t')}
      <rect x="20" y="30" width="560" height="52" fill="${INK}"/>${T(300, 66, 'v0.4: THE MIDTERM', 28, 'lab-t', 'middle', 'fill:#F6F4EC')}</g>
    <path class="a-draw" style="--d:900ms" pathLength="1" d="M300 370C300 420 520 410 520 470" fill="none" stroke="${INK}" stroke-width="4" stroke-linecap="round" marker-end="url(#ar-gr)"/>
    <g class="a-fade" style="--d:500ms"><rect x="130" y="480" width="710" height="380" fill="${PAPER}" stroke="${INK}" stroke-width="3"/>
      <rect x="130" y="480" width="710" height="52" fill="${INK}"/>${T(485, 516, 'NOW', 28, 'lab-t', 'middle', 'fill:#F6F4EC')}
      ${link('M240 625L400 580L590 625', 1300)}${link('M400 600L262 690', 1350)}${link('M593 650L664 705', 1400)}
      ${node('gr3', 190, 600, .6, '')}${node('gr4', 370, 550, .6, '', true)}${node('gr5', 560, 600, .6, '')}
      ${car('gr', 180, 740, .36, 0)}${ugv('gr', 560, 735, .34, 0)}</g></svg>`;

  /* positions on the vehicles: UGV 2-D, car along a route, calibration in place */
  A.positions = () => `<svg viewBox="0 0 1780 620">${defs('po')}
    <g class="a-fade" style="--d:0ms"><rect x="30" y="20" width="840" height="560" fill="${PAPER}" stroke="${INK}" stroke-width="3"/>
      <rect x="30" y="20" width="840" height="56" fill="${INK}"/>${T(450, 58, 'UGV: 2-D POSITION FROM THREE ANCHORS', 28, 'lab-t', 'middle', 'fill:#F6F4EC')}
      ${anchor('po', 120, 140, .42, '')}${anchor('po', 440, 120, .42, '')}${anchor('po', 760, 140, .42, '')}
      ${T(120, 310, 'A1', 26, 'num-t')}${T(440, 290, 'A2', 26, 'num-t')}${T(760, 310, 'A3', 26, 'num-t')}
      ${uwbArc('M140 200C200 300 330 400 400 440', 700)}${uwbArc('M440 190C440 270 450 340 450 420', 760)}${uwbArc('M740 200C690 300 560 400 500 440', 820)}
      <g class="a-fade" style="--d:900ms">${ugv('po', 350, 430, .5, 0)}</g>
      ${T(450, 562, 'Qorvo tag, solved on the Jetson (proximesh_ros)', 25)}</g>
    <g class="a-fade" style="--d:200ms"><rect x="910" y="20" width="840" height="560" fill="${PAPER}" stroke="${INK}" stroke-width="3"/>
      <rect x="910" y="20" width="840" height="56" fill="${INK}"/>${T(1330, 58, 'CAR: RANGE PLUS WHEEL ENCODERS ALONG A ROUTE', 28, 'lab-t', 'middle', 'fill:#F6F4EC')}
      <path d="M960 400H1690" stroke="${GREY}" stroke-width="2.5" stroke-dasharray="22 6 4 6"/>
      ${Array.from({ length: 8 }, (_, i) => `<path d="M${970 + i * 100} 392v-18" stroke="${INK}" stroke-width="3"/>`).join('')}
      ${T(1000, 350, 's = 0', 24, 'num-t')}${T(1660, 350, 's', 24, 'num-t')}
      ${zone('po', 1330, 330, 200, 140, 800)}${stopLine(1326, 330, 470, 900)}${T(1430, 505, 'ZONE', 24, 'lab-t')}
      <g class="a-fade" style="--d:700ms">${anchor('po', 1080, 130, .42, '')}</g>${T(1080, 254, 'lane reference (BU03)', 24)}
      ${uwbArc('M1110 190C1160 190 1200 220 1214 262', 1100)}
      <g class="a-fade" style="--d:900ms">${car('po', 1130, 300, .5, 0)}</g>
      ${T(1330, 562, 'BU03 range fused with wheel encoders: ROUTE_1D', 25)}</g>
    ${sticky(600, 470, 260, 54, 'RANGE RECORDS', 0, 1500, 26)}</svg>`;

  /* ---------- cover figure: the car's Glyph S3 as wired (nets from the car controller netlist) ---------- */
  A.glyph = () => {
    const P = (cx, y) => `<rect x="${cx - 7}" y="${y - 7}" width="14" height="14" fill="#D9B44A" stroke="${INK}" stroke-width="2"/>`;
    let s = `<defs><pattern id="a-can" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="12" stroke="${INK}" stroke-width="1.6" opacity=".28"/></pattern></defs>`;
    s += `<g fill="none" stroke="${DAT}" stroke-width="4" stroke-linecap="round"><path d="M592 92 a34 34 0 0 1 34 34"/><path d="M592 66 a60 60 0 0 1 60 60"/><path d="M592 40 a86 86 0 0 1 86 86"/></g>`;
    s += `<text x="574" y="62" text-anchor="end" font-size="20" font-weight="600" fill="${DAT}">ESP-NOW, ONE FIXED CHANNEL</text>`;
    s += `<rect x="40" y="140" width="560" height="200" rx="16" fill="${PAPER}" stroke="${INK}" stroke-width="3.5"/>`;
    [[64, 164], [576, 164], [64, 316], [576, 316]].forEach(([x, y]) => s += `<circle cx="${x}" cy="${y}" r="9" fill="#F6F4EC" stroke="${INK}" stroke-width="2.5"/>`);
    s += `<rect x="14" y="208" width="48" height="64" rx="12" fill="#E8E6DE" stroke="${INK}" stroke-width="3"/><rect x="24" y="226" width="28" height="28" rx="6" fill="none" stroke="${INK}" stroke-width="2"/><text x="4" y="246" text-anchor="end" font-size="16" fill="${GREY}">USB-C</text>`;
    s += `<rect x="292" y="182" width="208" height="116" fill="url(#a-can)" stroke="${INK}" stroke-width="3"/><rect x="318" y="222" width="156" height="36" fill="${PAPER}" stroke="${INK}" stroke-width="1.5"/><text x="396" y="248" text-anchor="middle" font-size="22" font-weight="600" fill="${INK}">ESP32-S3</text>`;
    s += `<rect x="510" y="176" width="80" height="128" fill="none" stroke="${INK}" stroke-width="1.6" stroke-dasharray="6 5"/><path d="M520 292 V188 H536 V280 H552 V188 H568 V280 H582 V188" fill="none" stroke="${INK}" stroke-width="3"/>`;
    s += `<text x="84" y="226" style="font:700 36px 'IBM Plex Sans Condensed',sans-serif" fill="${INK}">Glyph S3</text><text x="84" y="258" style="font:500 19px 'IBM Plex Sans',sans-serif" fill="${GREY}">U1 on the car board</text>`;
    for (let i = 0; i < 14; i++) { s += P(92 + i * 28, 156); s += P(92 + i * 28, 324); }
    const W = [[92, 92, '#D62D2A', '#8E1715', '+5V', 'from U4 via D1'], [148, 246, '#2B2D31', '#000', 'GND', 'common return'], [260, 400, '#F2B705', '#A87D00', 'nSLEEP', 'to U2, U3 DRV8833'], [372, 554, DAT, '#123C85', 'UART RX', 'from J8, BU03 TX']];
    W.forEach(([px, hx, c, o, f, n], i) => {
      const d = `M${px} 372 C${px} 440 ${hx} 420 ${hx} 500`;
      s += `<g class="a-draw-g" style="--d:${400 + i * 160}ms"><path d="${d}" fill="none" stroke="${o}" stroke-width="15" stroke-linecap="round"/><path d="${d}" fill="none" stroke="${c}" stroke-width="10" stroke-linecap="round"/><path d="${d}" fill="none" stroke="#fff" stroke-opacity=".45" stroke-width="2.5" stroke-linecap="round" transform="translate(-2.5 0)"/></g>`;
      s += `<rect x="${px - 9}" y="318" width="18" height="56" rx="2" fill="#1E2023"/><rect x="${px - 6}" y="322" width="4" height="48" fill="#fff" opacity=".18"/>`;
      s += `<rect x="${hx - 12}" y="498" width="24" height="58" rx="2" fill="#1E2023"/><rect x="${hx - 9}" y="502" width="5" height="50" fill="#fff" opacity=".18"/><rect x="${hx - 2.5}" y="556" width="5" height="16" fill="#B8B9BB"/>`;
      const fw = f.length * 12.5 + 30;
      s += `<path d="M${hx - fw / 2} 586 H${hx + fw / 2 - 14} L${hx + fw / 2} 604 L${hx + fw / 2 - 14} 622 H${hx - fw / 2} Z" fill="${c}" fill-opacity=".16" stroke="${INK}" stroke-width="2.5"/><text x="${hx - 7}" y="611" text-anchor="middle" font-size="20" font-weight="600" fill="${INK}">${esc(f)}</text>`;
      s += `<text x="${hx}" y="652" text-anchor="middle" style="font:500 17px 'IBM Plex Sans',sans-serif" fill="#3C4044">${esc(n)}</text>`;
    });
    return s;
  };

  /* ---------- mesh schematic: dashboard, bridge, ring of relays, coordinator, far node, vehicles, anchors ---------- */
  A.mesh = (k = 'a', o = {}) => {
    const N = [
      { x: 0, y: 24, t: 'DASHBOARD', s: 'watches only' },
      { x: 0, y: 240, t: 'BRIDGE', r: 'N1' }, { x: 250, y: 24, t: 'RELAY R1', r: 'N2' }, { x: 250, y: 486, t: 'RELAY R2', r: 'N3' },
      { x: 520, y: 240, t: 'COORDINATOR', r: 'N7' }, { x: 520, y: 486, t: 'FAR NODE F', r: 'N4' }];
    let s = `<defs><pattern id="${k}-hatch" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="14" stroke="${k == 'a' ? INK : '#F3F1E7'}" stroke-width="1.5" opacity="${k == 'a' ? .16 : .22}"/></pattern></defs>`;
    s += `<line class="cl" x1="690" y1="277" x2="1060" y2="277"/><line class="cl" x1="898" y1="0" x2="898" y2="556"/>`;
    s += `<rect class="zn" x="818" y="197" width="160" height="160"/>`;
    const L = ['M160 262 H300 V98', 'M160 292 H360 V486', 'M410 61 H600 V240', 'M410 523 H520', 'M600 486 V314', 'M680 277 H722', 'M650 240 V90 H863'];
    s += L.map((d, i) => `<path class="lk a-fade" style="--d:${500 + i * 80}ms" d="${d}"/>`).join('');
    s += `<path class="usb" d="M80 98 V240"/>`;
    const AN = [[760, 176, 'A1'], [1030, 176, 'A2'], [990, 530, 'A3']];
    s += AN.map(([x, y]) => `<path class="uwb" d="M${x} ${y - 36} L898 92"/>`).join('');
    s += `<path class="uwb" d="M762 262 H1022"/>`;
    N.forEach(n => {
      s += `<g class="nd"><rect class="bx" x="${n.x}" y="${n.y}" width="160" height="74" rx="${k == 'a' ? 2 : 8}"/>`;
      for (let i = 0; i < 3; i++) s += `<rect class="pd" x="${n.x - 7}" y="${n.y + 16 + i * 17}" width="14" height="9" rx="2"/><rect class="pd" x="${n.x + 153}" y="${n.y + 16 + i * 17}" width="14" height="9" rx="2"/>`;
      s += `<text class="rl" x="${n.x + 80}" y="${n.y + (n.s ? 33 : 45)}" text-anchor="middle">${esc(n.t)}</text>`;
      if (n.s) s += `<text class="s2" x="${n.x + 80}" y="${n.y + 58}" text-anchor="middle">${esc(n.s)}</text>`;
      if (n.r) s += `<text class="rf" x="${n.x}" y="${n.y - 9}">${n.r}</text>`;
      s += `</g>`;
    });
    [[160, 262], [300, 98], [160, 292], [360, 486], [410, 61], [600, 240], [410, 523], [520, 523], [600, 486], [600, 314], [680, 277], [650, 240], [80, 98], [80, 240]].forEach(([x, y]) => s += `<circle class="pin" cx="${x}" cy="${y}" r="5"/>`);
    s += `<text class="net" x="196" y="252">ESPNOW</text><text class="net" x="430" y="51">ESPNOW</text><text class="net" x="670" y="80">ZONE_STATUS</text><text class="net" x="92" y="176">USB</text>`;
    s += `<g><rect class="veh" x="722" y="254" width="76" height="46" rx="6"/><rect class="whl" x="728" y="246" width="16" height="7" rx="2"/><rect class="whl" x="774" y="246" width="16" height="7" rx="2"/><rect class="whl" x="728" y="301" width="16" height="7" rx="2"/><rect class="whl" x="774" y="301" width="16" height="7" rx="2"/><circle cx="734" cy="277" r="6" class="whl"/></g>`;
    s += `<line class="stop" x1="809" y1="242" x2="809" y2="312"/>`;
    s += `<text class="lb" x="752" y="336" text-anchor="middle">CAR N6</text><text class="lbs" x="750" y="358" text-anchor="middle">BU03, encoders</text>`;
    s += `<g><rect class="veh" x="863" y="44" width="70" height="96" rx="8"/><rect class="whl" x="853" y="52" width="9" height="80" rx="3"/><rect class="whl" x="934" y="52" width="9" height="80" rx="3"/><circle cx="898" cy="92" r="7" class="whl"/></g>`;
    s += `<text class="lb" x="954" y="70">UGV N30</text><text class="lbs" x="954" y="94">2-D on its Jetson</text>`;
    s += `<text class="lb" x="970" y="324" text-anchor="end">ZONE</text><text class="lbs" x="970" y="346" text-anchor="end">0.8 m</text>`;
    AN.forEach(([x, y, t]) => { s += `<path class="ant" d="M${x} ${y} V${y - 36} M${x - 14} ${y - 50} L${x} ${y - 36} L${x + 14} ${y - 50}"/><text class="lb" x="${x + (t == 'A3' ? 20 : -18)}" y="${y - 8}" text-anchor="${t == 'A3' ? 'start' : 'end'}">${t}</text>`; });
    s += `<text class="lbs" x="1060" y="586" text-anchor="end">A1–A3: Qorvo DWM3001CDK</text>`;
    s += `<path class="ant" d="M1036 300 V264 M1022 250 L1036 264 L1050 250"/><text class="lbs" x="1060" y="238" text-anchor="end">BU03 ref</text>`;
    s += `<path class="usb" d="M680 523 H716" style="stroke-width:3"/>`;
    if (k == 'a') s += `<circle class="btn" cx="722" cy="523" r="5"/><circle class="btn" cx="770" cy="523" r="5"/><path class="btn" d="M716 506 H776 M746 506 V488 M736 488 H756"/>`;
    else s += `<rect class="btn" x="720" y="500" width="48" height="46" rx="5"/><circle class="btnf" cx="744" cy="523" r="15"/>`;
    s += `<text class="lbp" x="712" y="${k == 'a' ? 566 : 572}">${esc(o.estop || 'E-STOP')}</text>`;
    /* the five planes as numbered balloons */
    if (o.planes) o.planes.forEach(([n, x, y], i) => { s += `<g class="a-fade" style="--d:${1200 + i * 120}ms"><circle class="bal" cx="${x}" cy="${y}" r="17"/><text class="balt" x="${x}" y="${y + 7}" text-anchor="middle">${n}</text></g>`; });
    return s;
  };

  /* ---------- timing capture, drawn from the coordination spec (not a recording) ---------- */
  A.timing = () => {
    const W = 560, H = 486, lw = 136, x0 = lw + 12, x1 = W - 20, TT = 1050;
    const X = t => x0 + t * (x1 - x0) / TT;
    const rows = [86, 198, 310], rh = 112;
    let s = `<rect class="pnl" width="${W}" height="${H}" rx="10"/><rect class="bar" width="${W}" height="38" rx="10"/><rect class="bar" y="20" width="${W}" height="18"/>`;
    s += `<circle cx="20" cy="19" r="6" fill="#FF5B4F"/><circle cx="40" cy="19" r="6" fill="#FFC22E"/><circle cx="60" cy="19" r="6" fill="#2BC46A"/>`;
    s += `<text class="tt" x="82" y="25">3 ch · drawn to spec, not a recording</text>`;
    rows.forEach((y, i) => s += `<rect class="row${i}" x="0" y="${y}" width="${W}" height="${rh}"/>`);
    for (let t = 0; t <= TT; t += 150) { s += `<line class="tk" x1="${X(t)}" y1="${t % 300 ? 56 : 50}" x2="${X(t)}" y2="66"/>`; if (t % 300 == 0) s += `<text class="tkl" x="${X(t)}" y="80" text-anchor="middle">${t}</text>`; }
    s += `<text class="tkl" x="${x1}" y="80" text-anchor="end">ms</text>`;
    s += `<line class="tk" x1="${x0}" y1="66" x2="${x1}" y2="66"/>`;
    const lab = [['D0', 'ZONE_STATUS', 'from C'], ['D1', 'STOP', 'F, 3 copies'], ['D2', 'run_enable', 'on the vehicle']];
    lab.forEach(([d, n, sub], i) => { const y = rows[i]; s += `<rect class="c${i}" x="12" y="${y + 14}" width="38" height="24" rx="4"/><text class="bt" x="31" y="${y + 32}" text-anchor="middle">${d}</text><text class="chn" x="12" y="${y + 64}">${n}</text><text class="chs" x="12" y="${y + 86}">${sub}</text>`; });
    const hb = []; for (let t = 0; t <= TT; t += 150) hb.push(t);
    const lo0 = rows[0] + 90, hi0 = rows[0] + 58, pw = 7;
    let d = `M${x0} ${lo0}`; hb.forEach(t => { const a = X(t); d += ` H${a} V${hi0} H${a + pw} V${lo0}`; }); d += ` H${x1}`;
    s += `<path class="wv w0" d="${d}"/>`;
    hb.forEach(t => { const v = t <= 450 ? 1 : 0, a = X(t) + pw / 2; s += `<rect class="bub ${v ? 'c0' : 'c1'}" x="${a - 13}" y="${rows[0] + 16}" width="26" height="24" rx="12"/><text class="bt" x="${a}" y="${rows[0] + 33}" text-anchor="middle">${v}</text>`; });
    s += `<path d="M${X(0) + pw / 2} ${lo0 + 8} v6 H${X(150) + pw / 2} v-6" fill="none" stroke="#97A1AB" stroke-width="1.5"/><text class="chs" x="${X(150) + 12}" y="${lo0 + 19}">150 ms</text>`;
    const st = [520, 670, 820], lo1 = rows[1] + 90, hi1 = rows[1] + 58;
    d = `M${x0} ${lo1}`; st.forEach(t => { const a = X(t); d += ` H${a} V${hi1} H${a + pw} V${lo1}`; }); d += ` H${x1}`;
    s += `<path class="wv w1" d="${d}"/>`;
    st.forEach(t => { const a = X(t) + pw / 2; s += `<rect class="bub c1" x="${a - 25}" y="${rows[1] + 16}" width="50" height="24" rx="12"/><text class="bt" x="${a}" y="${rows[1] + 33}" text-anchor="middle">STOP</text>`; });
    const lo2 = rows[2] + 92, hi2 = rows[2] + 46, fall = 600, lapse = 950;
    s += `<path class="wv w2" d="M${x0} ${hi2} H${X(fall)} V${lo2} H${x1}"/>`;
    s += `<path class="ghost" d="M${X(fall)} ${hi2} H${X(lapse)} V${lo2}"/>`;
    s += `<text class="an" x="${x0 + 6}" y="${hi2 - 10}">fresh: may move</text>`;
    s += `<text class="an" x="${X(fall) + 8}" y="${hi2 - 10}">C silent?</text>`;
    s += `<text class="an" x="${X(fall) + 8}" y="${lo2 - 10}">0 at next beat</text>`;
    [[450, 'A'], [lapse, 'B']].forEach(([t, c]) => { const a = X(t) + (c == 'A' ? pw / 2 : 0); s += `<line class="cur" x1="${a}" y1="44" x2="${a}" y2="428"/><rect class="curf" x="${a - 11}" y="40" width="22" height="20" rx="3"/><text class="curt" x="${a}" y="55" text-anchor="middle">${c}</text>`; });
    const ya = 452, aA = X(450) + pw / 2, aB = X(lapse);
    s += `<path class="msl" d="M${aA} ${ya} H${aB} M${aA + 8} ${ya - 6} L${aA} ${ya} L${aA + 8} ${ya + 6} M${aB - 8} ${ya - 6} L${aB} ${ya} L${aB - 8} ${ya + 6}" fill="none"/>`;
    s += `<text class="ms" x="${(aA + aB) / 2}" y="${ya + 26}" text-anchor="middle">B − A = 500 ms = T_ctl</text>`;
    s += `<text class="chs" x="12" y="${ya + 6}">cursors</text>`;
    return s;
  };

  /* ---------- scheme B board furniture: background copper, mounting holes, fiducials ---------- */
  const BG = [
    ['M0 560 H44 L84 600 V700', 'M0 590 H32 L60 618 V700', 'M1920 230 H1860 L1830 260 V300', 'M1920 260 H1872 L1858 274 V300', 'M1500 0 V40 L1530 70 H1700', 'M1535 0 V28 L1550 43 H1720'],
    ['M0 220 H60 L90 250 V300', 'M0 250 H48 L70 272 V300', 'M1920 940 H1700 L1660 980 V1080', 'M1920 975 H1712 L1690 997 V1080', 'M1150 0 V40 L1180 70 H1500', 'M1185 0 V30 L1200 45 H1520'],
    ['M1150 1080 V1010 L1190 970 H1480', 'M1190 1080 V1022 L1214 998 H1500', 'M1920 600 H1860 L1820 640 V820', 'M1920 640 H1872 L1846 666 V840', 'M0 300 H40 L70 330 V420']];
  A.board = (i = 0) => `<svg class="bgtr" viewBox="0 0 1920 1080" aria-hidden="true">${BG[i % BG.length].map(d => `<path d="${d}"/>`).join('')}</svg>` +
    [[30, 30], [1832, 30], [30, 992], [1832, 992]].map(([x, y]) => `<i class="hole" style="left:${x}px;top:${y}px"></i>`).join('') +
    [[100, 40], [1790, 1012]].map(([x, y]) => `<i class="fid" style="left:${x}px;top:${y}px"></i>`).join('');

  /* ---------- scheme A drawing frame: zone marks 8..1 and D..A around a 36 px border ---------- */
  A.zones = (() => {
    let s = ''; const W = 1920, H = 1080, i0 = 36, cols = 8, rows = 4, cw = (W - 2 * i0) / cols, rh = (H - 2 * i0) / rows;
    for (let i = 0; i < cols; i++) { const x = i0 + cw * (i + .5); s += `<text x="${x}" y="26" text-anchor="middle">${cols - i}</text><text x="${x}" y="${H - 12}" text-anchor="middle">${cols - i}</text>`; if (i) s += `<line x1="${i0 + cw * i}" y1="22" x2="${i0 + cw * i}" y2="36"/><line x1="${i0 + cw * i}" y1="${H - 36}" x2="${i0 + cw * i}" y2="${H - 22}"/>`; }
    for (let j = 0; j < rows; j++) { const y = i0 + rh * (j + .5) + 5, Lt = 'DCBA'[j]; s += `<text x="18" y="${y}" text-anchor="middle">${Lt}</text><text x="${W - 18}" y="${y}" text-anchor="middle">${Lt}</text>`; if (j) s += `<line x1="22" y1="${i0 + rh * j}" x2="36" y2="${i0 + rh * j}"/><line x1="${W - 36}" y1="${i0 + rh * j}" x2="${W - 22}" y2="${i0 + rh * j}"/>`; }
    return `<svg class="zm" viewBox="0 0 1920 1080" aria-hidden="true">${s}</svg>`;
  })();

  g.DeckArt = A;
})(window);
