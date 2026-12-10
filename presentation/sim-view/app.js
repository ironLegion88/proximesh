/* ProxiMesh simulation viewer. Plain canvas + DOM, no dependencies, works from file://.
   Reads proximesh.simtrace/1 traces (presentation/sim/SCHEMA.md) from data/*.js; draws, never computes. */
(function () {
'use strict';
var Q = new URLSearchParams(location.search);
var EMBED = Q.get('embed') === '1';
if (EMBED) document.body.classList.add('embed');
var SPRITE_DIR = '../assets/stickers/svg/';
var HOP = 0.35, FADE = 1.2;                       // visual seconds per message hop and fade-out (sim time)
var SPEEDS = [1, 2, 4, 8];
var MAX_MSG = 90;                                 // messages drawn at once on a large scenario
var C = { paper: '#F2DAAE', hi: '#F6E0B4', lo: '#E4CCA4', crease: '#D9BE92', maroon: '#662121', ink: '#13110E', brick: '#8E2D1F', ochre: '#7A5410', olive: '#4B5A28', slate: '#3E4A56', sticker: '#FBE4C8', brown: '#C49C7C' };
var MSG_COL = { request: C.slate, grant: C.olive, wait: C.ochre, renew: C.maroon, release: C.slate, status: C.ink, alert: C.brick, data: C.maroon, ack: C.olive };
var EV_COL = { fault: C.brick, alert: C.brick, expire: C.brick, drop: C.brick, recover: C.olive, grant: C.olive, deliver: C.olive, wait: C.ochre, release: C.slate, info: C.slate };
var AG_COL = { WAITING: C.ochre, IN_ZONE: C.olive, STOPPED: C.brick, FAULT: C.ink, DONE: C.slate };
var SPR = { car: ['sim-car', 58, 35], ugv: ['sim-ugv', 90, 55], robot: ['sim-robot', 48, 42], person: ['sim-person', 34, 34], handheld: ['sim-handheld', 44, 27] };
var KEYS_UP = { ArrowLeft: 1, ArrowRight: 1, PageUp: 1, PageDown: 1, Home: 1, End: 1, Escape: 1, o: 1, f: 1 };

function $(s) { return document.querySelector(s); }
function el(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; }
function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
function mulberry(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; var t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function hash(s) { var h = 2166136261; for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function jitter(e) {
  var txt = e.textContent, rng = mulberry(hash(txt)); e.textContent = ''; e.setAttribute('aria-label', txt);
  for (var i = 0; i < txt.length; i++) {
    var s = el('span', 'ch', txt[i] === ' ' ? ' ' : txt[i]); s.setAttribute('aria-hidden', 'true');
    s.style.setProperty('--r', ((rng() - .5) * 6).toFixed(1) + 'deg'); s.style.setProperty('--y', ((rng() - .5) * 4).toFixed(1) + 'px'); e.appendChild(s);
  }
}
function fmt(t) { return t.toFixed(1); }

/* ---------- state ---------- */
var S = { id: null, tr: null, P: null, t: 0, playing: false, speed: 1 };
var ids = [], K = 1, DPR = 1, dirty = true, lastTs = 0, lastPulse = 0, imgs = {}, tints = {}, hatches = {};
var stage = $('#stage'), map = $('#map'), mctx = map.getContext('2d'), sc = $('#scrubc'), sctx = sc.getContext('2d');
var geo = { sc: 1, ox: 0, oy: 0 };

/* ---------- loading ---------- */
function loadScript(src) {
  return new Promise(function (res) { var s = document.createElement('script'); s.src = src; s.onload = function () { res(true); }; s.onerror = function () { res(false); }; document.head.appendChild(s); });
}
// The tabs come from PM_SIM.order; a trace file is loaded when its scenario is first selected (the large ones are over 1 MB).
function loadAll() {
  ids = (window.PM_SIM && PM_SIM.order || []).slice();
  if (!ids.length) return loadScript('data/_sample.js').then(function () { ids = PM_SIM.traces._sample ? ['_sample'] : []; });
  return Promise.resolve();
}
function titleOf(id) { var t = PM_SIM.traces[id]; return t ? t.title : ((PM_SIM.titles && PM_SIM.titles[id]) || id); }
function ensure(id) {
  if (PM_SIM.traces[id]) return Promise.resolve(true);
  return loadScript('data/' + id + '.js').then(function (ok) { return !!(ok && PM_SIM.traces[id]); });
}
function loadSprites() {
  Object.keys(SPR).concat(['sim-anchor', 'sim-mesh-node']).forEach(function (k) {
    var n = SPR[k] ? SPR[k][0] : k, im = new Image(); im.onload = function () { tints = {}; dirty = true; }; im.src = SPRITE_DIR + n + '.svg'; imgs[n] = im;
  });
}

/* ---------- trace preparation ---------- */
function prepare(tr) {
  var P = { nodes: {}, nodeList: tr.world.nodes || [], agents: {}, agentList: tr.agents || [], zones: [], stateIdx: {}, msgs: [], maxMsgDur: 0, lease: {}, n: tr.frames.t.length, dt: tr.frames.dt };
  P.nodeList.forEach(function (n) { P.nodes[n.id] = n; });
  P.agentList.forEach(function (a) { P.agents[a.id] = a; });
  ['agent', 'zone', 'node'].forEach(function (k) { P.stateIdx[k] = {}; (tr.states[k] || []).forEach(function (nm, i) { P.stateIdx[k][nm] = i; }); });
  P.zones = tr.world.zones || [];
  P.msgs = (tr.messages || []).slice().sort(function (a, b) { return a.t - b.t; });
  P.msgs.forEach(function (m) { var d = Math.max(0, m.path.length - 1) * HOP + FADE; if (d > P.maxMsgDur) P.maxMsgDur = d; });
  P.events = (tr.events || []).slice().sort(function (a, b) { return a.t - b.t; });
  P.zones.forEach(function (z) { var f = tr.frames.zones && tr.frames.zones[z.id], mx = 0; if (f && f.lease_ms) f.lease_ms.forEach(function (v) { if (v > mx) mx = v; }); P.lease[z.id] = mx || 2000; });
  P.dur = tr.duration_s || tr.frames.t[P.n - 1] || 1;
  // large scenarios (many nodes or agents) draw with less detail so playback stays smooth in the deck's iframe
  P.bigNodes = P.nodeList.length > 40; P.bigAgents = P.agentList.length > 35; P.big = P.bigNodes || P.bigAgents;
  return P;
}
// positions in metres; a step larger than JUMP_M between frames is a teleport (e.g. a vehicle re-entering its lane), not motion
var JUMP_M = 1.5;
function sample(arr, fi) { var n = arr.length, i0 = clamp(Math.floor(fi), 0, n - 1), i1 = Math.min(i0 + 1, n - 1), a = arr[i0], b = arr[i1]; if (a == null) return null; if (b == null) return a; if (Math.abs(b - a) > JUMP_M) return fi - i0 < .5 ? a : b; return a + (b - a) * (fi - i0); }
function sampleAng(arr, fi) { var n = arr.length, i0 = clamp(Math.floor(fi), 0, n - 1), i1 = Math.min(i0 + 1, n - 1), a = arr[i0], b = arr[i1]; if (a == null) return 0; if (b == null) return a; var d = Math.atan2(Math.sin(b - a), Math.cos(b - a)); return a + d * (fi - i0); }
function at(arr, fi) { return arr[clamp(Math.floor(fi + 1e-6), 0, arr.length - 1)]; }
function agentPos(id, t) {
  var f = S.tr.frames.agents[id]; if (!f) return null; var fi = t / S.P.dt, x = sample(f.x, fi), y = sample(f.y, fi); return x == null || y == null ? null : [x, y];
}
function pointOf(id, t) { var n = S.P.nodes[id]; if (n) return [n.x, n.y]; return agentPos(id, t); }

/* ---------- layout ---------- */
function fit() {
  var vw = window.innerWidth, vh = window.innerHeight; K = Math.min(vw / 1920, vh / 1080); DPR = window.devicePixelRatio || 1;
  stage.style.width = (vw / K) + 'px'; stage.style.height = (vh / K) + 'px'; stage.style.transform = 'scale(' + K + ')';
  sizeCanvas(map, mctx); sizeCanvas(sc, sctx); tints = {}; hatches = {}; dirty = true;
}
function sizeCanvas(c, ctx) {
  var w = c.offsetWidth, h = c.offsetHeight, r = K * DPR; c.width = Math.max(1, Math.round(w * r)); c.height = Math.max(1, Math.round(h * r)); c._w = w; c._h = h; c._r = r;
  ctx.setTransform(r, 0, 0, r, 0, 0);
}

/* ---------- drawing helpers ---------- */
function poly(ctx, pts) { ctx.beginPath(); pts.forEach(function (p, i) { var x = geo.ox + p[0] * geo.sc, y = geo.oy + p[1] * geo.sc; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.closePath(); }
function wx(x) { return geo.ox + x * geo.sc; }
function wy(y) { return geo.oy + y * geo.sc; }
function centroid(pts) { var x = 0, y = 0; pts.forEach(function (p) { x += p[0]; y += p[1]; }); return [x / pts.length, y / pts.length]; }
function bbox(pts) { var a = [1e9, 1e9, -1e9, -1e9]; pts.forEach(function (p) { a[0] = Math.min(a[0], p[0]); a[1] = Math.min(a[1], p[1]); a[2] = Math.max(a[2], p[0]); a[3] = Math.max(a[3], p[1]); }); return a; }
function text(ctx, s, x, y, size, o) {
  o = o || {}; ctx.font = (o.w || 400) + ' ' + size + "px 'Londrina Solid','Impact',sans-serif"; ctx.textAlign = o.align || 'center'; ctx.textBaseline = 'middle';
  if (o.halo !== false) { ctx.lineJoin = 'round'; ctx.lineWidth = 4; ctx.strokeStyle = C.hi; ctx.strokeText(s, x, y); }
  ctx.fillStyle = o.color || C.maroon; ctx.fillText(s, x, y);
}
function hatch(color) {
  var key = color + K; if (hatches[key]) return hatches[key];
  var r = K * DPR, s = Math.round(12 * r), c = document.createElement('canvas'); c.width = c.height = s; var g = c.getContext('2d');
  g.strokeStyle = color; g.lineWidth = 2.6 * r; g.lineCap = 'square'; g.beginPath(); g.moveTo(-s, s * 2); g.lineTo(s * 2, -s); g.moveTo(-s * 2, s); g.lineTo(s, -s * 2); g.moveTo(0, s); g.lineTo(s, 0); g.moveTo(-s / 2, s / 2); g.lineTo(s / 2, -s / 2); g.moveTo(s / 2, s * 1.5); g.lineTo(s * 1.5, s / 2); g.stroke();
  var p = mctx.createPattern(c, 'repeat'); if (p.setTransform) p.setTransform(new DOMMatrix().scale(1 / r)); hatches[key] = p; return p;
}
function tinted(kind, color, w, h) {
  var n = SPR[kind] ? SPR[kind][0] : kind, im = imgs[n]; if (!im || !im.complete || !im.naturalWidth) return null;
  var key = n + color + w; if (tints[key]) return tints[key];
  var r = K * DPR * 1.5, c = document.createElement('canvas'); c.width = Math.round(w * r); c.height = Math.round(h * r); var g = c.getContext('2d');
  g.drawImage(im, 0, 0, c.width, c.height);
  if (color) { g.globalCompositeOperation = 'source-atop'; g.globalAlpha = .5; g.fillStyle = color; g.fillRect(0, 0, c.width, c.height); }
  tints[key] = c; return c;
}

/* ---------- map ---------- */
// Areas, their labels, the dashed paths and the scale bar never change during a run: they are drawn once into an
// offscreen canvas (rebuilt on resize or scenario change) and copied each frame.
var stat = { c: null, key: '' };
function drawStatic(ctx, W, H, tr, f) {
  var w = tr.world;
  (w.areas || []).forEach(function (a) {
    ctx.save(); poly(ctx, a.poly);
    switch (a.kind) {
      case 'floor': ctx.fillStyle = 'rgba(246,224,180,.55)'; ctx.fill(); ctx.strokeStyle = 'rgba(102,33,33,.45)'; ctx.lineWidth = 2; ctx.stroke(); break;
      case 'road': ctx.fillStyle = C.crease; ctx.fill(); ctx.strokeStyle = 'rgba(102,33,33,.75)'; ctx.lineWidth = 3; ctx.stroke(); break;
      case 'aisle': ctx.fillStyle = 'rgba(228,204,164,.85)'; ctx.fill(); ctx.setLineDash([8, 6]); ctx.strokeStyle = 'rgba(102,33,33,.75)'; ctx.lineWidth = 2; ctx.stroke(); break;
      case 'shelf': ctx.fillStyle = C.brown; ctx.fill(); ctx.strokeStyle = C.maroon; ctx.lineWidth = 3; ctx.stroke(); break;
      case 'room': ctx.fillStyle = C.sticker; ctx.fill(); ctx.strokeStyle = C.maroon; ctx.lineWidth = 3; ctx.stroke(); break;
      case 'wall': ctx.fillStyle = C.ink; ctx.fill(); ctx.strokeStyle = C.ink; ctx.lineWidth = 3; ctx.stroke(); break;
      case 'hazard': ctx.fillStyle = 'rgba(246,224,180,.6)'; ctx.fill(); ctx.fillStyle = hatch(C.brick); ctx.fill(); ctx.setLineDash([10, 6]); ctx.strokeStyle = C.brick; ctx.lineWidth = 3; ctx.stroke(); break;
      default: ctx.fillStyle = 'rgba(228,204,164,.6)'; ctx.fill(); ctx.strokeStyle = 'rgba(102,33,33,.6)'; ctx.lineWidth = 2; ctx.stroke();
    }
    ctx.restore();
  });
  (w.areas || []).forEach(function (a) { if (a.label && a.kind !== 'floor' && a.kind !== 'wall') { var c = centroid(a.poly); text(ctx, a.label, wx(c[0]), wy(c[1]), 15 * f, { color: a.kind === 'hazard' ? C.brick : C.maroon }); } });
  // paths
  ctx.save(); ctx.setLineDash([10, 8]); ctx.strokeStyle = 'rgba(102,33,33,.8)'; ctx.lineWidth = 2.5; ctx.lineCap = 'round';
  (w.paths || []).forEach(function (p) { ctx.beginPath(); p.pts.forEach(function (q, i) { i ? ctx.lineTo(wx(q[0]), wy(q[1])) : ctx.moveTo(wx(q[0]), wy(q[1])); }); ctx.stroke(); });
  ctx.restore();
  // scale bar
  var m5 = Math.max(1, w.w >= 20 ? 5 : 2), bx = geo.ox + 6, by = H - 14; ctx.strokeStyle = C.maroon; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(bx, by - 5); ctx.lineTo(bx, by); ctx.lineTo(bx + m5 * geo.sc, by); ctx.lineTo(bx + m5 * geo.sc, by - 5); ctx.stroke();
  text(ctx, m5 + ' m', bx + m5 * geo.sc / 2, by - 12, 15, {});
}
function drawMap(now) {
  var ctx = mctx, W = map._w, H = map._h, tr = S.tr, P = S.P, w = tr.world; ctx.clearRect(0, 0, W, H);
  var pad = 26; geo.sc = Math.min((W - 2 * pad) / w.w, (H - 2 * pad) / w.h); geo.ox = (W - w.w * geo.sc) / 2; geo.oy = (H - w.h * geo.sc) / 2;
  var f = clamp(geo.sc / 52, .75, 1.35), fi = S.t / P.dt, t = S.t;
  // sprites and node shapes shrink with the world on a large floor (the labels keep their size)
  var fs = P.big ? clamp(geo.sc / 52, .55, 1.35) : f;
  var key = S.id + '|' + map.width + 'x' + map.height + '|' + K;
  if (!stat.c) stat.c = document.createElement('canvas');
  if (stat.key !== key) {
    stat.c.width = map.width; stat.c.height = map.height; var sx = stat.c.getContext('2d'); sx.setTransform(map._r, 0, 0, map._r, 0, 0); drawStatic(sx, W, H, tr, f); stat.key = key;
  }
  ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(stat.c, 0, 0); ctx.restore();
  // zones
  (P.zones).forEach(function (z) {
    var zf = tr.frames.zones && tr.frames.zones[z.id], zs = zf ? at(zf.s, fi) : 0, nm = tr.states.zone[zs] || 'FREE', col = nm === 'HELD' ? C.brick : nm === 'NO_COORDINATOR' ? C.ochre : C.olive;
    ctx.save(); poly(ctx, z.poly); ctx.fillStyle = 'rgba(246,224,180,.5)'; ctx.fill(); ctx.fillStyle = hatch(col); ctx.fill(); ctx.strokeStyle = col; ctx.lineWidth = 3.5; ctx.setLineDash(nm === 'NO_COORDINATOR' ? [4, 6] : []); ctx.stroke(); ctx.restore();
    var bb = bbox(z.poly), cx = wx((bb[0] + bb[2]) / 2), cy = wy((bb[1] + bb[3]) / 2);
    var holder = zf && zf.holder ? zf.holder[clamp(Math.floor(fi + 1e-6), 0, zf.holder.length - 1)] : null, lease = zf && zf.lease_ms ? at(zf.lease_ms, fi) : null;
    // label band above the zone
    var lbl = (z.label || ('Zone ' + z.id)) + ' ' + nm.replace('_', ' ');
    ctx.font = '400 ' + 15 * f + "px 'Londrina Solid',sans-serif"; var lw = ctx.measureText(lbl.toUpperCase()).width + 14 * f, lh = 22 * f, lx = cx - lw / 2, ly = wy(bb[1]) - lh - 3;
    ctx.fillStyle = C.maroon; ctx.fillRect(lx, ly, lw, lh); ctx.fillStyle = C.hi; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(lbl.toUpperCase(), cx, ly + lh / 2 + 1);
    if (holder) {
      var R = 26 * f; ctx.fillStyle = C.hi; ctx.strokeStyle = C.ink; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fill(); ctx.stroke();
      if (lease != null) { var frac = clamp(lease / P.lease[z.id], 0, 1); ctx.strokeStyle = frac < .3 ? C.brick : C.olive; ctx.lineWidth = 6; ctx.lineCap = 'butt'; ctx.beginPath(); ctx.arc(cx, cy, R + 7, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac); ctx.stroke(); }
      var hl = (P.agents[holder] && P.agents[holder].label) || holder; text(ctx, hl, cx, cy + 1, 22 * f, { halo: false });
    }
  });
  // stop lines
  (w.stop_lines || []).forEach(function (s) {
    ctx.save(); ctx.lineCap = 'butt'; ctx.beginPath(); ctx.moveTo(wx(s.a[0]), wy(s.a[1])); ctx.lineTo(wx(s.b[0]), wy(s.b[1]));
    ctx.strokeStyle = C.ink; ctx.lineWidth = 8; ctx.stroke(); ctx.strokeStyle = C.hi; ctx.lineWidth = 3.5; ctx.setLineDash([7, 7]); ctx.stroke(); ctx.restore();
  });
  // nodes
  P.nodeList.forEach(function (n) { drawNode(ctx, n, f, fs, fi, now); });
  // messages (under agents so sprites stay readable)
  drawMessages(ctx, t, f);
  // agents
  var order = P.agentList.map(function (a) { var A = tr.frames.agents[a.id]; return { a: a, y: A ? sample(A.y, fi) : 0 }; }).sort(function (p, q) { return p.y - q.y; });
  order.forEach(function (o) { drawAgent(ctx, o.a, f, fs, fi); });
}

// On a floor with many nodes only the nodes that matter are labelled: the bridge, coordinators, anchors, named sensors, failed nodes.
var GENERIC = /^[A-Z]{1,2}\d+$/;
function drawNode(ctx, n, f, fs, fi, now) {
  var P = S.P, nf = S.tr.frames.nodes && S.tr.frames.nodes[n.id], si = nf ? at(nf.s, fi) : P.stateIdx.node.UP, nm = S.tr.states.node[si] || 'UP';
  var x = wx(n.x), y = wy(n.y), big = P.bigNodes, r = big ? 13 * Math.max(fs, .6) : 14 * f, down = nm === 'DOWN', alert = nm === 'ALERT';
  var fill = down ? C.lo : alert ? C.brick : (n.kind === 'coordinator' ? C.maroon : C.maroon);
  ctx.save();
  if (alert) { var p = (now / 700) % 1; ctx.strokeStyle = C.brick; ctx.globalAlpha = 1 - p; ctx.lineWidth = big ? 2.5 : 4; ctx.beginPath(); ctx.arc(x, y, r + 4 + p * (big ? 12 : 22), 0, 7); ctx.stroke(); ctx.globalAlpha = 1; }
  if (n.kind === 'anchor') {
    var w = 34 * f, h = 42 * f, im = tinted('sim-anchor', down ? C.lo : alert ? C.brick : null, Math.round(w), Math.round(h));
    ctx.shadowColor = C.ink; ctx.shadowOffsetX = ctx.shadowOffsetY = 2; ctx.shadowBlur = 0; if (down) ctx.globalAlpha = .55;
    if (im) ctx.drawImage(im, x - w / 2, y - h * 0.8, w, h);
    ctx.restore(); text(ctx, n.label || n.id, x, y + 14 * f, 14 * f); if (down) crossOut(ctx, x, y - h * .35, 11 * f); return;
  }
  if (!big) { ctx.shadowColor = C.ink; ctx.shadowOffsetX = ctx.shadowOffsetY = 2; ctx.shadowBlur = 0; }
  ctx.fillStyle = fill; ctx.strokeStyle = C.sticker; ctx.lineWidth = big ? 2 : 3;
  ctx.beginPath();
  if (n.kind === 'coordinator') { var s = r * 1.15; ctx.rect(x - s, y - s, 2 * s, 2 * s); }
  else if (n.kind === 'bridge') { var d = r * 1.3; ctx.moveTo(x, y - d); ctx.lineTo(x + d, y); ctx.lineTo(x, y + d); ctx.lineTo(x - d, y); ctx.closePath(); }
  else if (n.kind === 'gateway') { for (var i = 0; i < 6; i++) { var a = Math.PI / 3 * i + Math.PI / 6; ctx.lineTo(x + Math.cos(a) * r * 1.15, y + Math.sin(a) * r * 1.15); } ctx.closePath(); }
  else if (n.kind === 'sensor') { ctx.arc(x, y, r * .7, 0, 7); }
  else ctx.arc(x, y, r, 0, 7);
  ctx.stroke(); ctx.shadowColor = 'transparent'; ctx.fill();
  if (down) { ctx.strokeStyle = C.maroon; ctx.lineWidth = 2.5; ctx.setLineDash([4, 4]); ctx.stroke(); ctx.setLineDash([]); }
  ctx.restore();
  if (n.kind === 'coordinator') text(ctx, 'C', x, y + 1, 20 * f, { color: down ? C.maroon : C.hi, halo: false });
  else if (n.kind === 'relay') { ctx.save(); ctx.strokeStyle = down ? C.maroon : C.hi; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, y + 3 * f, 3 * f, Math.PI * 1.15, Math.PI * 1.85); ctx.stroke(); ctx.beginPath(); ctx.arc(x, y + 3 * f, 7 * f, Math.PI * 1.2, Math.PI * 1.8); ctx.stroke(); ctx.restore(); }
  else if (n.kind === 'bridge' || n.kind === 'gateway') text(ctx, n.kind === 'bridge' ? 'B' : 'G', x, y + 1, 17 * f, { color: down ? C.maroon : C.hi, halo: false });
  if (down) crossOut(ctx, x, y, r * .9);
  if (!big || down || n.kind === 'coordinator' || n.kind === 'bridge' || n.kind === 'gateway' || !GENERIC.test(n.label || n.id)) text(ctx, n.label || n.id, x, y + r + 13 * f, 14 * f);
}
function crossOut(ctx, x, y, s) { ctx.save(); ctx.strokeStyle = C.ink; ctx.lineWidth = 4; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(x - s, y - s); ctx.lineTo(x + s, y + s); ctx.moveTo(x + s, y - s); ctx.lineTo(x - s, y + s); ctx.stroke(); ctx.restore(); }

function drawAgent(ctx, a, f, fs, fi) {
  var F = S.tr.frames.agents[a.id]; if (!F) return; var x = sample(F.x, fi), y = sample(F.y, fi); if (x == null || y == null) return;
  var h = sampleAng(F.h, fi), si = F.s ? at(F.s, fi) : 0, nm = S.tr.states.agent[si] || 'MOVING', col = AG_COL[nm] || null, sp = SPR[a.kind] || SPR.car;
  var g = S.P.bigAgents ? fs : f, w = Math.round(sp[1] * g), hh = Math.round(sp[2] * g), px = wx(x), py = wy(y), im = tinted(a.kind in SPR ? a.kind : 'car', col, w, hh);
  ctx.save();
  if (col && nm !== 'DONE') { ctx.strokeStyle = col; ctx.lineWidth = 3.5; ctx.setLineDash(nm === 'FAULT' ? [3, 4] : []); ctx.beginPath(); ctx.arc(px, py, Math.max(w, hh) * .66, 0, 7); ctx.stroke(); ctx.setLineDash([]); }
  ctx.translate(px, py); ctx.rotate(h); if (nm === 'DONE') ctx.globalAlpha = .6;
  ctx.shadowColor = C.ink; ctx.shadowOffsetX = ctx.shadowOffsetY = 2; ctx.shadowBlur = 0;
  if (im) ctx.drawImage(im, -w / 2, -hh / 2, w, hh); else { ctx.fillStyle = C.sticker; ctx.strokeStyle = C.maroon; ctx.lineWidth = 3; ctx.fillRect(-w / 2, -hh / 2, w, hh); ctx.strokeRect(-w / 2, -hh / 2, w, hh); }
  ctx.restore();
  if (nm === 'FAULT') crossOut(ctx, px, py, 8 * f);
  if (!S.P.bigAgents || (col && nm !== 'DONE' && nm !== 'WAITING')) text(ctx, a.label || a.id, px, py - Math.max(w, hh) * .66 - 8 * f, 15 * f, { color: col && nm !== 'DONE' ? col : C.maroon });
}

function bez(p0, c, p1, u) { var a = (1 - u) * (1 - u), b = 2 * (1 - u) * u, d = u * u; return [a * p0[0] + b * c[0] + d * p1[0], a * p0[1] + b * c[1] + d * p1[1]]; }
function drawMessages(ctx, t, f) {
  var P = S.P, ms = P.msgs, lo = 0, hi = ms.length, from = t - P.maxMsgDur;
  while (lo < hi) { var mid = (lo + hi) >> 1; if (ms[mid].t < from) lo = mid + 1; else hi = mid; }
  // at most about MAX_MSG messages are drawn at once on a large scenario: every stride-th one
  var stride = 1, segs = P.big ? 8 : 14;
  if (P.big) { var cnt = 0; for (var j = lo; j < ms.length && ms[j].t <= t; j++) cnt++; stride = Math.max(1, Math.ceil(cnt / MAX_MSG)); }
  for (var i = lo; i < ms.length && ms[i].t <= t; i++) {
    if (stride > 1 && i % stride) continue;
    var m = ms[i], H = m.path.length - 1; if (H < 1) continue;
    var el_ = t - m.t, done = H * HOP, alpha = el_ <= done ? 1 : clamp(1 - (el_ - done) / FADE, 0, 1); if (alpha <= 0) continue;
    var col = MSG_COL[m.kind] || C.maroon, side = (i & 1) ? 1 : -1;
    ctx.save(); ctx.globalAlpha = alpha; ctx.strokeStyle = col; ctx.lineWidth = 2.6; ctx.setLineDash([7, 6]); ctx.lineCap = 'round';
    for (var h = 0; h < H; h++) {
      var u = clamp(el_ / HOP - h, 0, 1); if (u <= 0) break;
      var ta = m.t + h * HOP, tb = m.t + (h + 1) * HOP, A = pointOf(m.path[h], Math.min(ta, t)), B = pointOf(m.path[h + 1], Math.min(tb, t)); if (!A || !B) continue;
      var a = [wx(A[0]), wy(A[1])], b = [wx(B[0]), wy(B[1])], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1, bulge = side * L * .2, c = [(a[0] + b[0]) / 2 - dy / L * bulge, (a[1] + b[1]) / 2 + dx / L * bulge];
      var lost = !m.ok && h === H - 1, end = lost ? Math.min(u, .8) : u;
      ctx.beginPath(); for (var k = 0; k <= segs; k++) { var q = bez(a, c, b, end * k / segs); k ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]); } ctx.stroke();
      if (u < 1 && !lost || (lost && u < 1)) { var hd = bez(a, c, b, end); ctx.setLineDash([]); ctx.fillStyle = col; ctx.strokeStyle = C.hi; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(hd[0], hd[1], 5 * f, 0, 7); ctx.fill(); ctx.stroke(); ctx.strokeStyle = col; ctx.lineWidth = 2.6; ctx.setLineDash([7, 6]); }
      if (lost && u >= 1) { var xe = bez(a, c, b, .8), s = 6 * f; ctx.setLineDash([]); ctx.strokeStyle = C.hi; ctx.lineWidth = 6; ctxX(ctx, xe, s); ctx.strokeStyle = col; ctx.lineWidth = 3; ctxX(ctx, xe, s); }
    }
    ctx.restore();
  }
}
function ctxX(ctx, p, s) { ctx.beginPath(); ctx.moveTo(p[0] - s, p[1] - s); ctx.lineTo(p[0] + s, p[1] + s); ctx.moveTo(p[0] + s, p[1] - s); ctx.lineTo(p[0] - s, p[1] + s); ctx.stroke(); }

/* ---------- scrub bar ---------- */
// The sparkline, axis and event markers are drawn once per scenario and size; each frame copies them and draws the playhead.
var scrubC = { c: null, key: '' };
function drawScrub() {
  var ctx = sctx, W = sc._w, H = sc._h, P = S.P, dur = P.dur, key = S.id + '|' + sc.width + 'x' + sc.height;
  if (!scrubC.c) scrubC.c = document.createElement('canvas');
  if (scrubC.key !== key) { scrubC.c.width = sc.width; scrubC.c.height = sc.height; var bx = scrubC.c.getContext('2d'); bx.setTransform(sc._r, 0, 0, sc._r, 0, 0); drawScrubBase(bx, W, H); scrubC.key = key; }
  ctx.clearRect(0, 0, W, H); ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(scrubC.c, 0, 0); ctx.restore();
  var x0 = 10, x1 = W - 10, px = x0 + (x1 - x0) * clamp(S.t / dur, 0, 1);
  ctx.fillStyle = C.ink; ctx.fillRect(px - 2, 4, 4, H - 20); ctx.beginPath(); ctx.moveTo(px - 9, 2); ctx.lineTo(px + 9, 2); ctx.lineTo(px, 16); ctx.closePath(); ctx.fillStyle = C.maroon; ctx.fill(); ctx.strokeStyle = C.ink; ctx.lineWidth = 2; ctx.stroke();
}
function drawScrubBase(ctx, W, H) {
  var P = S.P, dur = P.dur;
  var x0 = 10, x1 = W - 10, X = function (t) { return x0 + (x1 - x0) * clamp(t / dur, 0, 1); }, base = H - 22;
  // series sparkline (first series), drawn as a flat filled shape
  var ser = S.tr.metrics && S.tr.metrics.series && S.tr.metrics.series[0];
  if (ser && ser.v.length) {
    var mx = Math.max.apply(null, ser.v.map(function (v) { return v || 0; })) || 1, n = ser.v.length;
    ctx.beginPath(); ctx.moveTo(x0, base); for (var i = 0; i < n; i += Math.max(1, Math.floor(n / 600))) ctx.lineTo(X(S.tr.frames.t[i]), base - (ser.v[i] || 0) / mx * (H - 34)); ctx.lineTo(x1, base); ctx.closePath();
    ctx.fillStyle = 'rgba(102,33,33,.22)'; ctx.fill(); ctx.strokeStyle = C.maroon; ctx.lineWidth = 2; ctx.stroke();
    ctx.font = "400 13px 'Londrina Solid',sans-serif"; ctx.fillStyle = C.maroon; ctx.textAlign = 'left'; ctx.textBaseline = 'top'; ctx.fillText(ser.label.toUpperCase() + ' (max ' + mx + ')', x0 + 4, 1);
  }
  // axis and ticks
  ctx.strokeStyle = C.maroon; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(x0, base); ctx.lineTo(x1, base); ctx.stroke();
  var step = dur > 200 ? 50 : dur > 80 ? 20 : dur > 30 ? 10 : 5; ctx.font = "400 15px 'Londrina Solid',sans-serif"; ctx.textAlign = 'center'; ctx.textBaseline = 'top'; ctx.fillStyle = C.maroon;
  for (var t = 0; t <= dur + 1e-6; t += step) { ctx.beginPath(); ctx.moveTo(X(t), base); ctx.lineTo(X(t), base + 5); ctx.stroke(); ctx.fillText(t + 's', X(t), base + 6); }
  // event markers
  // with many events (large scenarios) the routine kinds are thinned to one marker per 8 px
  var many = P.events.length > 120, lastX = -99;
  P.events.forEach(function (e) {
    var x = X(e.t), y = base - 9, s = 7;
    if (many && (e.kind === 'grant' || e.kind === 'info' || e.kind === 'release' || e.kind === 'wait')) { if (x - lastX < 8) return; lastX = x; }
    ctx.beginPath(); ctx.moveTo(x, y - s); ctx.lineTo(x + s, y); ctx.lineTo(x, y + s); ctx.lineTo(x - s, y); ctx.closePath();
    ctx.fillStyle = EV_COL[e.kind] || C.slate; ctx.fill(); ctx.strokeStyle = C.hi; ctx.lineWidth = 2; ctx.stroke();
  });
}

/* ---------- DOM: HUD, log ---------- */
var hud = {}, logN = -1;
function setTile(box, key, label, val, dark) {
  var t = hud[key]; if (!t) { var d = el('div', 'tile'); d.style.setProperty('--rot', ((hash(key) % 20) / 10 - 1).toFixed(1) + 'deg'); d.appendChild(el('div', 't-label', label)); var v = el('div', 't-val'); d.appendChild(v); box.appendChild(d); t = hud[key] = { d: d, v: v, s: null, k: null }; }
  if (t.s !== val) { t.v.textContent = val; t.s = val; } if (t.k !== !!dark) { t.d.classList.toggle('dark', !!dark); t.k = !!dark; }
}
function liveHud() {
  var P = S.P, tr = S.tr, fi = S.t / P.dt, box = $('#live'), wait = 0, nup = 0, ndown = 0;
  P.agentList.forEach(function (a) { var F = tr.frames.agents[a.id]; if (!F || !F.s) return; var nm = tr.states.agent[at(F.s, fi)]; if (nm === 'WAITING' || nm === 'STOPPED') wait++; });
  P.nodeList.forEach(function (n) { var F = tr.frames.nodes && tr.frames.nodes[n.id]; var nm = F ? tr.states.node[at(F.s, fi)] : 'UP'; if (nm === 'DOWN') ndown++; else nup++; });
  var parts = [], nocoord = false, held = 0;
  P.zones.forEach(function (z) {
    var F = tr.frames.zones && tr.frames.zones[z.id]; if (!F) return; var nm = tr.states.zone[at(F.s, fi)];
    if (nm === 'NO_COORDINATOR') nocoord = true; if (nm !== 'FREE') held++;
    var h = F.holder ? F.holder[clamp(Math.floor(fi + 1e-6), 0, F.holder.length - 1)] : null; var hl = h ? ((P.agents[h] && P.agents[h].label) || h) : null;
    parts.push(hl || (nm === 'NO_COORDINATOR' ? 'no coord' : 'free'));
  });
  setTile(box, 'wait', 'Waiting', String(wait), false);
  // one zone: who holds it; several: how many are taken (the map labels each holder)
  if (parts.length > 1) setTile(box, 'zone', 'Zones taken', held + '/' + parts.length, nocoord);
  else setTile(box, 'zone', 'Zone holder', parts.length ? parts[0] : 'n/a', nocoord);
  setTile(box, 'nodes', 'Nodes up', nup + '/' + (nup + ndown), ndown > 0);
}
function renderLog(force) {
  var ev = S.P.events, n = 0; while (n < ev.length && ev[n].t <= S.t + 1e-6) n++;
  if (!force && n === logN) return; logN = n;
  var ol = $('#log'); ol.innerHTML = '';
  ev.slice(Math.max(0, n - 11), n).forEach(function (e, i, arr) {
    var li = el('li', i === arr.length - 1 ? 'new' : ''); li.appendChild(el('span', 'lt', fmt(e.t))); li.appendChild(el('span', 'lk ' + e.kind, e.kind)); li.appendChild(el('span', 'lx', e.text || ''));
    li.onclick = function () { seekTo(e.t); }; ol.appendChild(li);
  });
  if (!n) ol.appendChild(el('li', '', 'No events yet.'));
}

/* ---------- scenario ---------- */
function buildStatic() {
  var tr = S.tr, P = S.P, sim = String(tr.label).toUpperCase() === 'SIMULATED';
  $('#title').getAttribute('data-j') || (jitter($('#title')), $('#title').setAttribute('data-j', '1'));
  var st = $('#stamp'); st.textContent = sim ? 'Simulated' : 'Illustrative'; st.className = 'stamp lg ' + (sim ? 'simulated' : 'illustrative');
  $('#claim').textContent = tr.claim || ''; $('#sub').textContent = tr.subtitle || '';
  $('#core').textContent = sim ? ('Real C code in the loop: ' + (tr.core_in_loop || []).join(', ')) : 'Model only: no C core code runs in this one';
  $('#maptag').textContent = (sim ? 'Simulated' : 'Illustrative') + ' ' + tr.world.w + ' x ' + tr.world.h + ' m';
  $('#maptag').className = 'band' + (sim ? '' : ' ink');
  $('#summary').innerHTML = ''; $('#live').innerHTML = ''; hud = {};
  var sum = (tr.metrics && tr.metrics.summary || []).slice(0, 8);
  sum.forEach(function (s, i) { setTile($('#summary'), 's' + i, s.label, String(s.value), false); });
  document.title = 'ProxiMesh ' + tr.title + ' (' + (sim ? 'simulated' : 'illustrative') + ')';
  // assumptions
  var a = $('#asm'); a.innerHTML = '';
  a.appendChild(el('h2', '', 'Assumptions'));
  a.appendChild(el('p', '', (sim ? 'This is a simulation: the coordination logic is the real C code, everything else (radio, motion, timing) is modelled. ' : 'This is an illustration of a model, no firmware runs in it. ') + 'Nothing shown here is a measurement.'));
  var tb = el('table', 'scrap'), th = el('tr'); th.appendChild(el('th', '', 'Item')); th.appendChild(el('th', '', 'Assumed')); tb.appendChild(th);
  (tr.assumptions || []).forEach(function (r) { var row = el('tr'); row.appendChild(el('td', '', r.k)); row.appendChild(el('td', '', r.v)); tb.appendChild(row); });
  var meta = [['Seed', tr.seed], ['Generated by', tr.generated_by], ['C core revision', tr.core_rev || 'none'], ['Schema', tr.schema]].filter(function (r) { return r[1] != null; });
  meta.forEach(function (r) { var row = el('tr'); row.appendChild(el('td', '', r[0])); row.appendChild(el('td', '', String(r[1]))); tb.appendChild(row); });
  a.appendChild(tb);
  buildLegend(); buildTabs();
  var sp = $('#speeds'); if (!sp.children.length) SPEEDS.forEach(function (v) { var b = el('button', 'btn', v + 'x'); b.onclick = function () { setSpeed(v); }; b.dataset.v = v; sp.appendChild(b); });
  setSpeed(S.speed);
  $('#seek').value = 0; logN = -1;
}
function buildLegend() {
  var lg = $('#legend'); lg.innerHTML = ''; var kinds = {}, ak = {}, nk = {};
  S.P.agentList.forEach(function (a) { ak[a.kind] = 1; }); S.P.nodeList.forEach(function (n) { nk[n.kind] = 1; });
  [['car', 'Car', 'sim-car'], ['ugv', 'UGV', 'sim-ugv'], ['robot', 'Robot', 'sim-robot'], ['person', 'Person', 'sim-person'], ['handheld', 'Handheld', 'sim-handheld']].forEach(function (k) { if (ak[k[0]]) { var s = el('span'); var i = el('img'); i.src = SPRITE_DIR + k[2] + '.svg'; i.alt = ''; s.appendChild(i); s.appendChild(document.createTextNode(k[1])); lg.appendChild(s); } });
  if (nk.anchor) { var s = el('span'); var i = el('img'); i.src = SPRITE_DIR + 'sim-anchor.svg'; i.alt = ''; s.appendChild(i); s.appendChild(document.createTextNode('Anchor')); lg.appendChild(s); }
  var s2 = el('span'); var i2 = el('img'); i2.src = SPRITE_DIR + 'sim-mesh-node.svg'; i2.alt = ''; s2.appendChild(i2); s2.appendChild(document.createTextNode('Node')); lg.appendChild(s2);
  [['Waiting', C.ochre], ['In zone', C.olive], ['Stopped', C.brick], ['Fault', C.ink]].forEach(function (k) { var s = el('span'); var sw = el('i'); sw.style.cssText = 'display:inline-block;width:14px;height:14px;border:3px solid ' + k[1] + ';border-radius:50%'; s.appendChild(sw); s.appendChild(document.createTextNode(k[0])); lg.appendChild(s); });
  lg.appendChild(el('span', '', 'Dashed arc: message, x: lost'));
}
function buildTabs() {
  var nav = $('#scen'); nav.innerHTML = ''; nav.className = ids.length > 6 ? 'many' : '';
  ids.forEach(function (id, i) { var b = el('button', 'btn' + (id === S.id ? ' on' : ''), titleOf(id)); b.title = 'Scenario ' + (i + 1) + (i < 10 ? ' (key ' + (i + 1) % 10 + ')' : ''); b.onclick = function () { select(id); }; nav.appendChild(b); });
}
var selTok = 0;
function select(id, t0) {
  if (ids.indexOf(id) < 0) return;
  var tok = ++selTok;
  if (PM_SIM.traces[id]) return show(id, t0);
  return ensure(id).then(function (ok) {
    if (tok !== selTok) return;
    if (!ok) { ids = ids.filter(function (x) { return x !== id; }); buildTabs(); var er = $('#err'); er.hidden = false; er.textContent = 'Could not load data/' + id + '.js'; return; }
    show(id, t0);
  });
}
function show(id, t0) {
  S.id = id; S.tr = PM_SIM.traces[id]; S.P = prepare(S.tr); S.t = clamp(t0 || 0, 0, S.P.dur); setPlaying(false);
  buildStatic(); sizeCanvas(map, mctx); sizeCanvas(sc, sctx); seekTo(S.t); dirty = true;
}

/* ---------- controls ---------- */
function setPlaying(on) { S.playing = !!on; $('#play').textContent = S.playing ? 'Pause' : 'Play'; $('#play').classList.toggle('on', S.playing); }
function setSpeed(v) { S.speed = v; var bs = $('#speeds').children; for (var i = 0; i < bs.length; i++) bs[i].classList.toggle('on', +bs[i].dataset.v === v); }
function seekTo(t) { S.t = clamp(t, 0, S.P.dur); $('#seek').value = Math.round(S.t / S.P.dur * 1000); dirty = true; }
function toggleAsm(on) { var a = $('#asm'), open = on == null ? a.hidden : on; a.hidden = !open; $('#asmbtn').setAttribute('aria-expanded', String(open)); }
$('#play').onclick = function () { if (!S.playing && S.t >= S.P.dur - 1e-6) seekTo(0); setPlaying(!S.playing); };
$('#rewind').onclick = function () { seekTo(0); };
$('#asmbtn').onclick = function () { toggleAsm(); };
$('#seek').oninput = function () { seekTo(this.value / 1000 * S.P.dur); };
document.addEventListener('keydown', function (e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (EMBED && KEYS_UP[e.key]) { e.preventDefault(); parent.postMessage({ type: 'proximesh-key', key: e.key }, '*'); return; }
  if (e.code === 'Space') { e.preventDefault(); $('#play').click(); }
  else if (e.key === 'a' || e.key === 'A') toggleAsm();
  else if (/^[0-9]$/.test(e.key)) { var id = ids[(+e.key + 9) % 10]; if (id) select(id); }
  else if (e.key === 'ArrowRight') seekTo(S.t + 2); else if (e.key === 'ArrowLeft') seekTo(S.t - 2);
  else if (e.key === 'Home') seekTo(0); else if (e.key === 'End') seekTo(S.P.dur);
  else if (e.key === 'Escape') toggleAsm(false);
});
window.addEventListener('message', function (e) {
  var m = e.data; if (!m || m.type !== 'proximesh-deck' || !S.P) return;
  if (m.cmd === 'play' || m.cmd === 'live') { if (S.t >= S.P.dur - 1e-6) seekTo(0); setPlaying(true); }
  else if (m.cmd === 'replay') { seekTo(0); setPlaying(true); }
  else if (m.cmd === 'pause') setPlaying(false);
  else if (m.cmd === 'scenario') select(m.value);
  else if (m.cmd === 'speed' && m.value > 0) setSpeed(+m.value);
  else if (m.cmd === 'seek') seekTo(+m.value || 0);
});
window.addEventListener('resize', fit);

/* ---------- main loop ---------- */
function frame(ts) {
  var dt = Math.min(.1, (ts - lastTs) / 1000); lastTs = ts;
  if (S.P) {
    if (S.playing) { S.t += dt * S.speed; if (S.t >= S.P.dur) { S.t = S.P.dur; setPlaying(false); } $('#seek').value = Math.round(S.t / S.P.dur * 1000); dirty = true; }
    // alert pulses need continuous redraw
    // (on a floor with many nodes the pulse is redrawn at about 15 fps while paused)
    var needs = dirty || (S.P.nodeList.length && (!S.P.bigNodes || ts - lastPulse > 66));
    if (needs) {
      lastPulse = ts; drawMap(ts); drawScrub(); liveHud(); renderLog(); $('#clock').textContent = fmt(S.t) + ' / ' + fmt(S.P.dur) + ' s'; dirty = false; document.documentElement.setAttribute('data-ready', '1'); }
  }
  requestAnimationFrame(frame);
}

/* ---------- boot ---------- */
fit(); loadSprites();
loadAll().then(function () {
  if (!ids.length) { var er = $('#err'); er.hidden = false; er.textContent = 'No simulation traces found in data/.'; return; }
  var want = Q.get('scenario'), sp = parseFloat(Q.get('speed'));
  if (sp > 0) S.speed = sp;
  return Promise.resolve(select(ids.indexOf(want) >= 0 ? want : ids[0], parseFloat(Q.get('t')) || 0)).then(function () {
    if (Q.get('autoplay') === '1') setPlaying(true);
    if (Q.get('asm') === '1') toggleAsm(true);
    return (document.fonts && document.fonts.ready || Promise.resolve()).then(function () { fit(); });
  });
});
window.PMViewer = { state: S, seek: seekTo, play: function (v) { setPlaying(v !== false); }, select: select,
  redraw: function () { drawMap(performance.now()); drawScrub(); liveHud(); renderLog(); } };
requestAnimationFrame(frame);
})();
