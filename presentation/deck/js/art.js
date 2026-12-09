/* Hand-built SVG art for the deck (maroon ink on paper, halftone fills). Original drawings: car, UGV, anchors on stands,
   mesh nodes, coordinator, zone tape, stop line. Each A.name(ctx) returns an SVG string. */
(function (g) {
  const M = 'var(--maroon)', INK = 'var(--ink)', ST = 'var(--sticker)', PH = 'var(--paper-hi)', TG = 'var(--tape-gray)';
  const C = (n) => `var(--${n})`;
  const defs = (id) => `<defs>
    <pattern id="ht-${id}" width="9" height="9" patternUnits="userSpaceOnUse"><circle cx="4.5" cy="4.5" r="2.7" fill="#13110E"/></pattern>
    <pattern id="hd-${id}" width="9" height="9" patternUnits="userSpaceOnUse"><circle cx="4.5" cy="4.5" r="4" fill="#13110E"/></pattern>
    <pattern id="hl-${id}" width="9" height="9" patternUnits="userSpaceOnUse"><circle cx="4.5" cy="4.5" r="1.4" fill="#13110E"/></pattern>
    <pattern id="tp-${id}" width="22" height="22" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="11" height="22" fill="#662121" opacity=".85"/></pattern>
    <marker id="ar-${id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#662121"/></marker>
  </defs>`;
  const star = (x, y, s, d) => `<path class="a-pop" style="--d:${d}ms" transform="translate(${x} ${y}) scale(${s})" d="M0 -22l6 15 16 1-12 10 4 16-14-9-14 9 4-16-12-10 16-1z" fill="none" stroke="${M}" stroke-width="${2.4 / s}" stroke-linejoin="round"/>`;
  const T = (x, y, txt, sz = 28, cls = 'axis-t', anchor = 'middle', extra = '') => `<text x="${x}" y="${y}" text-anchor="${anchor}" class="${cls}" style="font-size:${sz}px;${extra}">${txt}</text>`;
  const L2 = (x, y, a, b, sz = 26, cls = 'axis-t') => T(x, y, a, sz, cls) + T(x, y + sz + 4, b, sz, cls);
  /* radio arcs, opening upward from (x, y) */
  const arcs = (x, y, n = 3, col = M, op = 1) => Array.from({ length: n }, (_, i) => `<path d="M${x - 14 - i * 14} ${y - 10 - i * 12}a${20 + i * 18} ${20 + i * 18} 0 0 1 ${28 + i * 28} 0" fill="none" stroke="${col}" stroke-width="4" stroke-linecap="round" opacity="${op}"/>`).join('');
  const sticky = (x, y, w, h, txt, rot, d, sz = 28) => `<g class="a-pop" style="--d:${d}ms;--rot:${rot}deg"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${TG}" stroke="${M}" stroke-width="3"/>${T(x + w / 2, y + h / 2 + sz * .36, txt, sz, 'lab-t')}</g>`;
  const planeTag = (x, y, n, txt, rot, d, w = 330) => `<g class="a-pop" style="--d:${d}ms;--rot:${rot}deg"><rect x="${x}" y="${y}" width="${w}" height="54" fill="${TG}" stroke="${M}" stroke-width="3"/><circle cx="${x + 30}" cy="${y + 27}" r="20" fill="${M}"/>${T(x + 30, y + 37, n, 30, 'lab-t', 'middle', 'fill:var(--paper-hi)')}${T(x + 62, y + 37, txt, 28, 'lab-t', 'start')}</g>`;

  /* ---- parts ---- */
  /* demo car, side view: printed body, deck, controller board, BU03 mast 160 mm up, four wheels (two visible). Width about 270. */
  const car = (id, x, y, s, rot) => `<g transform="translate(${x} ${y}) scale(${s}) rotate(${rot || 0})">
    <rect x="12" y="68" width="250" height="66" rx="12" fill="${ST}" stroke="${M}" stroke-width="5"/><rect x="12" y="68" width="250" height="66" rx="12" fill="url(#ht-${id})" opacity=".8"/>
    <rect x="30" y="56" width="214" height="14" fill="${M}"/>
    <rect x="62" y="34" width="86" height="24" rx="3" fill="${PH}" stroke="${M}" stroke-width="4"/><g fill="${M}"><circle cx="74" cy="46" r="3.5"/><circle cx="90" cy="46" r="3.5"/><circle cx="106" cy="46" r="3.5"/></g>
    <rect x="198" y="-70" width="12" height="128" fill="${M}"/><rect x="180" y="-118" width="48" height="50" rx="4" fill="${PH}" stroke="${M}" stroke-width="5"/><circle cx="204" cy="-93" r="9" fill="none" stroke="${M}" stroke-width="4"/>
    ${arcs(204, -128, 2)}
    <g fill="${INK}"><circle cx="62" cy="140" r="34"/><circle cx="212" cy="140" r="34"/></g><g fill="${ST}"><circle cx="62" cy="140" r="13"/><circle cx="212" cy="140" r="13"/></g></g>`;
  /* UGV, side view: bigger body, Jetson box, tag on a short mast, antenna. Width about 400. */
  const ugv = (id, x, y, s, rot) => `<g transform="translate(${x} ${y}) scale(${s}) rotate(${rot || 0})">
    <rect x="10" y="70" width="380" height="96" rx="16" fill="${ST}" stroke="${M}" stroke-width="5"/><rect x="10" y="70" width="380" height="96" rx="16" fill="url(#hd-${id})" opacity=".55"/>
    <rect x="50" y="22" width="150" height="52" rx="8" fill="${ST}" stroke="${M}" stroke-width="5"/><rect x="50" y="22" width="150" height="52" rx="8" fill="url(#hl-${id})"/>
    <rect x="72" y="36" width="52" height="24" fill="${PH}" stroke="${M}" stroke-width="3"/>
    <rect x="300" y="-26" width="10" height="98" fill="${M}"/><rect x="282" y="-62" width="46" height="40" rx="4" fill="${PH}" stroke="${M}" stroke-width="5"/><circle cx="305" cy="-42" r="8" fill="none" stroke="${M}" stroke-width="4"/>
    ${arcs(305, -70, 2)}
    <g fill="${INK}"><circle cx="70" cy="178" r="40"/><circle cx="200" cy="178" r="40"/><circle cx="330" cy="178" r="40"/></g><g fill="${ST}"><circle cx="70" cy="178" r="15"/><circle cx="200" cy="178" r="15"/><circle cx="330" cy="178" r="15"/></g></g>`;
  /* UWB anchor on a printed stand: base plate, mast, box with antenna end up. Height about 230. */
  const anchor = (id, x, y, s, label) => `<g transform="translate(${x} ${y}) scale(${s})">
    <path d="M-44 220l10-22h68l10 22z" fill="${INK}"/><rect x="-5" y="40" width="10" height="160" fill="${M}"/>
    <rect x="-26" y="-18" width="52" height="64" rx="5" fill="${ST}" stroke="${M}" stroke-width="5"/><rect x="-26" y="-18" width="52" height="64" rx="5" fill="url(#ht-${id})" opacity=".6"/><circle cx="0" cy="-2" r="7" fill="${M}"/>
    ${label ? `<text x="0" y="250" text-anchor="middle" class="lab-t" style="font-size:30px">${label}</text>` : ''}</g>`;
  /* mesh node: Glyph S3 in a box with a small screen and an antenna squiggle. Width about 110. */
  const node = (id, x, y, s, label, hot) => `<g transform="translate(${x} ${y}) scale(${s})">
    <rect x="9" y="9" width="110" height="84" rx="10" fill="${INK}"/><rect x="0" y="0" width="110" height="84" rx="10" fill="${hot ? ST : PH}" stroke="${M}" stroke-width="5"/>
    <rect x="14" y="14" width="56" height="42" fill="${hot ? M : INK}"/><rect x="14" y="14" width="56" height="42" fill="url(#hl-${id})" opacity="${hot ? 0 : 1}"/>
    <circle cx="90" cy="26" r="9" fill="none" stroke="${M}" stroke-width="4"/><circle cx="90" cy="26" r="3" fill="${M}"/>
    <rect x="14" y="64" width="22" height="9" fill="${M}"/><rect x="42" y="64" width="22" height="9" fill="${M}"/>
    ${label ? `<text x="55" y="122" text-anchor="middle" class="lab-t" style="font-size:26px">${label}</text>` : ''}</g>`;
  const laptop = (id, x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})">
    <rect x="9" y="9" width="260" height="170" rx="10" fill="${INK}"/><rect x="0" y="0" width="260" height="170" rx="10" fill="${PH}" stroke="${M}" stroke-width="5"/>
    <rect x="18" y="18" width="224" height="132" fill="${ST}" stroke="${M}" stroke-width="3"/>
    <path d="M30 120l40-44 36 26 44-58 40 46 30-20" fill="none" stroke="${M}" stroke-width="5" stroke-linejoin="round"/><circle cx="70" cy="76" r="7" fill="${M}"/><circle cx="150" cy="44" r="7" fill="${M}"/>
    <path d="M-20 180h300l-18 24H-2z" fill="${M}"/></g>`;
  /* shared zone: taped rectangle, stop line, optional label. (x, y) top-left, w x h. */
  const zone = (id, x, y, w, h, d) => `<g class="a-fade" style="--d:${d}ms"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${M}" opacity=".08"/>
    <path d="M${x} ${y}h${w}v${h}h${-w}z" fill="none" stroke="url(#tp-${id})" stroke-width="12"/></g>`;
  const stopLine = (x, y1, y2, d) => `<g class="a-fade" style="--d:${d}ms"><path d="M${x} ${y1}V${y2}" stroke="${INK}" stroke-width="10"/><path d="M${x} ${y1}V${y2}" stroke="${PH}" stroke-width="3" stroke-dasharray="10 12"/></g>`;
  const server = (id, x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})"><rect x="9" y="9" width="150" height="190" rx="8" fill="${INK}"/><rect x="0" y="0" width="150" height="190" rx="8" fill="${ST}" stroke="${M}" stroke-width="5"/><rect x="0" y="0" width="150" height="190" rx="8" fill="url(#ht-${id})" opacity=".35"/>
    <g fill="${PH}" stroke="${M}" stroke-width="4"><rect x="16" y="18" width="118" height="34"/><rect x="16" y="66" width="118" height="34"/><rect x="16" y="114" width="118" height="34"/></g><g fill="${M}"><circle cx="34" cy="35" r="6"/><circle cx="34" cy="83" r="6"/><circle cx="34" cy="131" r="6"/></g></g>`;
  const cross = (x, y, s, d) => `<g class="a-slam" style="--d:${d}ms;--rot:-6deg"><path d="M${x - s} ${y - s}L${x + s} ${y + s}M${x + s} ${y - s}L${x - s} ${y + s}" stroke="${C('brick')}" stroke-width="22" stroke-linecap="round"/><path d="M${x - s} ${y - s}L${x + s} ${y + s}M${x + s} ${y - s}L${x - s} ${y + s}" stroke="${PH}" stroke-width="6" stroke-linecap="round" opacity=".7"/></g>`;
  const link = (d, dly, w = 5, dash = '14 12') => `<path class="a-fade" style="--d:${dly}ms" d="${d}" fill="none" stroke="${M}" stroke-width="${w}" stroke-dasharray="${dash}" stroke-linecap="round"/>`;
  const uwbArc = (d, dly) => `<path class="a-fade" style="--d:${dly}ms" d="${d}" fill="none" stroke="${C('ochre')}" stroke-width="5" stroke-dasharray="3 10" stroke-linecap="round"/>`;

  const A = {};

  /* cover: a taped zone, the car and the UGV on either side, a coordinator and relays above */
  A.cover = () => `<svg viewBox="0 0 1000 900" style="width:100%;height:100%;overflow:visible">${defs('cv')}
    <g class="a-pop" style="--d:600ms;--rot:-2deg">${zone('cv', 330, 520, 340, 250, 0)}</g>
    ${stopLine(320, 530, 770, 900)}${stopLine(680, 530, 770, 1000)}
    <path d="M10 830H990" stroke="${M}" stroke-width="5" stroke-dasharray="26 16" opacity=".5"/>
    <g class="a-left" style="--d:200ms;--rot:-2deg">${car('cv', 40, 640, 1.0, 0)}</g>
    <g class="a-right" style="--d:350ms;--rot:2deg">${ugv('cv', 590, 596, .95, 0)}</g>
    ${link('M130 360L260 300', 1100)}${link('M340 300L460 350', 1200)}${link('M290 345L250 520', 1300)}${link('M500 385L865 520', 1300)}
    <g class="a-pop" style="--d:900ms;--rot:-3deg">${node('cvn1', 60, 320, .8, '')}</g>
    <g class="a-pop" style="--d:1000ms;--rot:2deg">${node('cvn2', 250, 250, .9, 'coordinator', true)}</g>
    <g class="a-pop" style="--d:1100ms;--rot:-2deg">${node('cvn3', 450, 320, .8, '')}</g>
    ${T(500, 480, 'one shared zone', 34, 'lab-t')}
    ${star(930, 600, 1, 1500)}${star(960, 660, .6, 1600)}</svg>`;

  /* the problem: no server, no GPS, two vehicles at one zone */
  A.floor = () => `<svg viewBox="0 0 860 880">${defs('fl')}
    <g class="a-pop" style="--d:300ms;--rot:-3deg">${server('fl', 40, 60, 1.05)}${cross(118, 165, 86, 900)}</g>
    ${T(118, 310, 'one server', 32, 'lab-t')}${T(118, 344, 'one point of failure', 25)}
    <g class="a-pop" style="--d:500ms;--rot:3deg"><circle cx="640" cy="170" r="96" fill="${ST}" stroke="${M}" stroke-width="5"/><circle cx="640" cy="170" r="96" fill="url(#hl-fl)" opacity=".7"/>
      <rect x="600" y="152" width="80" height="36" fill="${M}" transform="rotate(-30 640 170)"/><rect x="544" y="148" width="40" height="22" fill="${PH}" stroke="${M}" stroke-width="3" transform="rotate(-30 640 170)"/><rect x="696" y="170" width="40" height="22" fill="${PH}" stroke="${M}" stroke-width="3" transform="rotate(-30 640 170)"/>${cross(640, 170, 86, 1100)}</g>
    ${T(640, 310, 'GPS', 32, 'lab-t')}${T(640, 344, 'no sky indoors', 25)}
    <g class="a-pop" style="--d:900ms;--rot:-1deg">${zone('fl', 250, 520, 360, 240, 0)}</g>
    ${stopLine(238, 530, 770, 1200)}${stopLine(622, 530, 770, 1300)}
    <path d="M10 830H850" stroke="${M}" stroke-width="5" stroke-dasharray="26 16" opacity=".5"/>
    <g class="a-left" style="--d:400ms;--rot:-2deg">${car('fl', 0, 640, .72, 0)}</g>
    <g class="a-right" style="--d:550ms;--rot:2deg">${ugv('fl', 560, 618, .68, 0)}</g>
    <g class="a-pop" style="--d:1500ms;--rot:6deg"><path d="M390 470l32-40 40 20 30-30 20 60-60 30z" fill="${TG}"/>${T(458, 480, '?', 64, 'stampt')}</g>
    ${T(430, 868, 'two builders, one floor', 28, 'axis-t')}
    ${star(800, 480, 1, 1700)}</svg>`;

  /* v0.4 to now: two nodes and a 2 m gate, grown into a mesh with positions and coordination */
  A.growth = () => `<svg viewBox="0 0 860 880">${defs('gr')}
    <g class="a-left" style="--d:200ms;--rot:-2deg"><rect x="20" y="30" width="560" height="320" fill="${PH}" stroke="${M}" stroke-width="5"/>
      ${node('gr1', 60, 130, .95, 'node 1')}${node('gr2', 410, 130, .95, 'node 2')}
      <path d="M180 190H410" stroke="${M}" stroke-width="5" stroke-dasharray="3 10" stroke-linecap="round"/>
      <path d="M180 245V270H410V245" fill="none" stroke="${M}" stroke-width="5"/>${T(295, 308, '2 m UWB gate', 30, 'lab-t')}
      ${T(300, 66, 'v0.4: the midterm', 34, 'lab-t')}</g>
    <path class="a-draw" style="--d:900ms" pathLength="1" d="M300 370C300 420 520 410 520 470" fill="none" stroke="${M}" stroke-width="7" stroke-linecap="round" marker-end="url(#ar-gr)"/>
    <g class="a-right" style="--d:500ms;--rot:2deg"><rect x="130" y="480" width="710" height="380" fill="${PH}" stroke="${M}" stroke-width="5"/>
      ${T(485, 520, 'now', 34, 'lab-t')}
      ${link('M240 625L400 580L590 625', 1300)}${link('M400 600L262 690', 1350)}${link('M593 650L664 705', 1400)}
      ${node('gr3', 190, 600, .6, '')}${node('gr4', 370, 540, .6, '', true)}${node('gr5', 560, 600, .6, '')}
      ${car('gr', 180, 740, .36, 0)}${ugv('gr', 560, 735, .34, 0)}</g>
    ${star(80, 440, .8, 1900)}${star(40, 500, .5, 2000)}</svg>`;

  /* architecture: five planes */
  A.architecture = () => `<svg viewBox="0 0 1780 620">${defs('ar')}
    <!-- plane 2: the mesh, along the top -->
    <g class="a-fade" style="--d:400ms"><path d="M300 100H1500" fill="none" stroke="${INK}" stroke-width="16"/><path d="M300 100H1500" fill="none" stroke="${PH}" stroke-width="5" stroke-dasharray="3 14"/></g>
    <g fill="${C('ochre')}" stroke="${M}" stroke-width="3" class="a-fade" style="--d:1500ms"><circle r="13"><animateMotion dur="4s" repeatCount="indefinite" begin="0s" path="M300 84H1500"/></circle><circle r="13"><animateMotion dur="4s" repeatCount="indefinite" begin="2s" path="M300 84H1500"/></circle></g>
    <g class="a-pop" style="--d:600ms">${node('ar1', 420, 40, .6, '')}${node('ar2', 800, 40, .6, '')}${node('ar3', 1180, 40, .6, '')}</g>
    ${T(900, 24, 'ESP-NOW, one fixed channel (shared with the UGV Wi-Fi)', 28, 'lab-t')}
    <!-- vehicles: plane 3, positions computed on board -->
    <g class="a-left" style="--d:0ms;--rot:-1deg">${ugv('ar', 40, 262, .62, 0)}</g>
    <g class="a-left" style="--d:150ms;--rot:1deg">${car('ar', 380, 272, .72, 0)}</g>
    ${link('M232 218L330 114', 1000, 4, '4 10')}${link('M522 186L470 114', 1100, 4, '4 10')}
    ${T(170, 440, 'UGV', 30, 'lab-t')}${T(480, 440, 'demo car', 30, 'lab-t')}
    <!-- plane 1: UWB -->
    <g class="a-pop" style="--d:900ms">${anchor('ar', 70, 480, .3, '')}${anchor('ar', 170, 480, .3, '')}${anchor('ar', 270, 480, .3, '')}</g>
    ${T(170, 585, 'Qorvo anchors A1 to A3', 25)}
    ${uwbArc('M70 470C80 440 90 420 100 402', 1300)}${uwbArc('M170 470C170 440 170 420 170 402', 1350)}${uwbArc('M270 470C260 440 250 420 240 402', 1400)}
    <g class="a-pop" style="--d:1000ms">${anchor('ar', 760, 480, .3, '')}</g>${T(760, 585, 'BU03 lane reference', 25)}
    ${uwbArc('M745 470C700 440 640 420 570 400', 1450)}
    <!-- plane 4: coordination -->
    <g class="a-pop" style="--d:1100ms;--rot:2deg">${node('ar5', 1120, 235, 1.0, 'zone coordinator', true)}</g>
    ${link('M1175 232L1175 114', 1300, 5)}${link('M1120 290L570 350', 1400, 4, '4 10')}
    ${T(1175, 405, 'grants a lease;', 24)}${T(1175, 434, 'silence stops the car', 24)}
    <!-- plane 5: observer -->
    <g class="a-pop" style="--d:1300ms;--rot:-1.5deg">${laptop('ar', 1480, 290, .7)}</g>
    ${node('ar6', 1380, 150, .46, '')}${link('M1405 150L1405 114', 1500, 4)}${link('M1425 190L1530 290', 1600, 4, '4 10')}
    ${T(1590, 545, 'dashboard: watches', 28, 'lab-t')}${T(1590, 577, '(plus PIN-gated bridge commands)', 23)}
    ${planeTag(20, 70, 2, 'mesh', -2, 1700, 170)}
    ${planeTag(600, 205, 3, 'positions on the vehicles', 1.5, 1800, 440)}
    ${planeTag(350, 490, 1, 'UWB ranging', -1.5, 1900, 270)}
    ${planeTag(830, 150, 4, 'coordination', 2, 2000, 280)}
    ${planeTag(1520, 190, 5, 'observer', -2, 2100, 220)}
    <image class="a-plane" href="../assets/stickers/svg/plane.svg" x="-60" y="-60" width="110" height="110" style="--d:2200ms"/>
    ${star(1700, 60, 1, 2300)}${star(1740, 118, .6, 2400)}</svg>`;

  /* positions on the vehicles: UGV 2-D, car along a route, calibration in place */
  A.positions = () => `<svg viewBox="0 0 1780 620">${defs('po')}
    <g class="a-left" style="--d:0ms"><rect x="30" y="20" width="840" height="560" fill="none" stroke="${M}" stroke-width="4" stroke-dasharray="14 10"/>
      ${T(450, 66, 'UGV: 2-D position from three anchors', 32, 'lab-t')}
      <g style="--rot:0deg">${anchor('po', 120, 140, .42, '')}${anchor('po', 440, 120, .42, '')}${anchor('po', 760, 140, .42, '')}</g>
      ${T(120, 310, 'A1', 26, 'lab-t')}${T(440, 290, 'A2', 26, 'lab-t')}${T(760, 310, 'A3', 26, 'lab-t')}
      ${uwbArc('M140 200C200 300 330 400 400 440', 700)}${uwbArc('M440 190C440 270 450 340 450 420', 760)}${uwbArc('M740 200C690 300 560 400 500 440', 820)}
      <g class="a-pop" style="--d:900ms">${ugv('po', 350, 430, .5, 0)}</g>
      ${T(450, 562, 'Qorvo tag, solved on the Jetson (proximesh_ros)', 25)}</g>
    <g class="a-right" style="--d:200ms"><rect x="910" y="20" width="840" height="560" fill="none" stroke="${M}" stroke-width="4" stroke-dasharray="14 10"/>
      ${T(1330, 66, 'Car: range plus wheel encoders along a route', 32, 'lab-t')}
      <path d="M960 400H1690" stroke="${INK}" stroke-width="16"/><path d="M960 400H1690" stroke="${PH}" stroke-width="5" stroke-dasharray="3 14"/>
      ${Array.from({ length: 8 }, (_, i) => `<path d="M${970 + i * 100} 380v-22" stroke="${M}" stroke-width="4"/>`).join('')}
      ${T(1000, 340, 's = 0', 24, 'axis-t')}${T(1660, 340, 's', 24, 'axis-t')}
      ${zone('po', 1330, 330, 200, 140, 800)}${stopLine(1326, 330, 470, 900)}${T(1430, 505, 'zone', 24, 'lab-t')}
      <g class="a-pop" style="--d:700ms">${anchor('po', 1080, 130, .42, '')}</g>${T(1080, 254, 'lane reference (BU03)', 24)}
      ${uwbArc('M1110 190C1160 190 1200 220 1214 262', 1100)}
      <g class="a-pop" style="--d:900ms">${car('po', 1130, 300, .5, 0)}</g>
      ${T(1330, 562, 'BU03 range fused with wheel encoders: ROUTE_1D', 25)}</g>
    ${sticky(600, 470, 260, 54, 'range records', -3, 1500, 28)}
    ${star(870, 40, .8, 1900)}</svg>`;

  g.DeckArt = A;
})(window);
