"use strict";
/* ProxiMesh live dashboard. Observer view of /ws snapshots; the commands drawer is the only thing that writes (POST /api/cmd).
   Extension points for other panels: window.PM.onSnapshot(fn), window.PM.config, window.PM.snapshot(), #drawer-extra. */
(function () {
  const $ = id => document.getElementById(id);
  const qs = new URLSearchParams(location.search);
  const EMBED = qs.get("embed") === "1";
  if (EMBED) document.documentElement.classList.add("embed"), document.body.classList.add("embed");

  let cfg = null, snap = null, ws = null, gen = 0, connected = false, lastMsg = 0;
  let mode = qs.get("mode") === "replay" ? "replay" : "live";
  let rec = qs.get("rec") || "";
  let cmds = null;                       // command list from /api/commands, null = drawer unavailable
  const leaseMax = {};                   // lease id -> largest remaining ms seen (for the countdown bar)
  const listeners = [];

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const fmtAge = ms => ms == null ? "?" : ms < 10000 ? Math.round(ms) + " ms" : (ms / 1000).toFixed(1) + " s";
  const m2 = mm => (mm / 1000).toFixed(2);
  const COL = {ink: "#13110E", maroon: "#662121", brick: "#8E2D1F", ochre: "#7A5410", olive: "#4B5A28", slate: "#3E4A56",
               paper: "#F6E0B4", sticker: "#FBE4C8"};
  const ZCOL = {FREE: COL.olive, GRANTED: COL.ochre, CLEARING: COL.slate, UNCERTAIN: COL.brick, BOOT_GRACE: COL.slate, UNKNOWN: COL.brick};
  const GREY = "#B9B2A3";                // a fixed node that has not been heard for more than 5 s
  const ROLE = {coordinator: {ch: "C", fill: COL.maroon}, bridge: {ch: "B", fill: COL.ink}, relay: {ch: "R", fill: COL.olive},
                far: {ch: "F", fill: COL.ochre}, anchor: {ch: "A", fill: COL.slate}, lane_ref: {ch: "L", fill: COL.slate}};
  const quality = p => p.status === "CURRENT" ? "VALID" : p.status;   // VALID / DEGRADED / STALE (LOST, INVALID shown as is)

  /* ---------- connection ---------- */
  function wsUrl() {
    let u = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws";
    if (mode === "replay") {
      u += "?mode=replay" + (rec ? "&rec=" + encodeURIComponent(rec) : "");
      if (qs.get("speed")) u += "&speed=" + encodeURIComponent(qs.get("speed"));
    }
    return u;
  }
  function connect() {
    const my = ++gen;
    ws = new WebSocket(wsUrl());
    ws.onmessage = e => {
      if (my !== gen) return;
      const msg = JSON.parse(e.data);
      if (msg.replay_error) { toast("Replay unavailable: " + msg.replay_error + ". Showing live."); setMode("live"); return; }
      snap = msg; connected = true; lastMsg = performance.now();
      if (msg.mode === "replay" && !rec) rec = "";              // keep "newest" selection until the user picks
      render();
    };
    ws.onclose = () => { if (my !== gen) return; connected = false; render(); setTimeout(() => { if (my === gen) connect(); }, 1000); };
  }
  function setMode(next, file) {
    mode = next; if (file !== undefined) rec = file;
    gen++; if (ws) ws.close();
    snap = null; connected = false; render(); connect();
  }
  setInterval(() => { if (connected && performance.now() - lastMsg > 2500) { connected = false; render(); } }, 500);

  /* ---------- provenance band (IF-EVENT-EVIDENCE 4.2 wording) ---------- */
  function provenance() {
    const band = $("prov"), note = $("provnote"), conn = $("conn");
    document.body.classList.toggle("disc", !connected && !!snap);
    if (!snap && !connected) {
      band.className = "band wait"; band.textContent = ws && ws.readyState === 3 ? "DISCONNECTED" : "CONNECTING";
      if (ws && ws.readyState === 3) band.className = "band disc";
      conn.className = "wait"; conn.lastElementChild.textContent = "connecting"; note.textContent = ""; return;
    }
    if (!connected) {
      band.className = "band disc"; band.textContent = "DISCONNECTED";
      conn.className = "off"; conn.lastElementChild.textContent = "no data"; note.textContent = "values below are not live"; return;
    }
    conn.className = ""; conn.lastElementChild.textContent = "link ok";
    const p = snap.provenance || {}, origin = p.origin;
    if (snap.mode === "replay" || p.replay) {
      const r = snap.replay || p.replay || {}, mock = origin === "MOCK";
      band.className = "band " + (mock ? "mock" : "replay");
      band.textContent = "RECORDED " + (r.run_id || r.file || "") + (mock ? " - MOCK" : "");
      note.textContent = snap.replay ? `loop ${snap.replay.cycle + 1} - ${(snap.replay.position_ms / 1000).toFixed(1)} / ${(snap.replay.duration_ms / 1000).toFixed(1)} s` : "";
    } else if (origin === "MOCK") {
      band.className = "band mock"; band.textContent = "MOCK - interface test only"; note.textContent = "";
    } else if (origin === "LIVE_HARDWARE") {
      band.className = "band live"; band.textContent = "LIVE"; note.textContent = "";
    } else {
      band.className = "band live";
      band.textContent = {SIMULATED: "SIMULATED", INSTRUMENT: "GROUND TRUTH"}[origin] || (snap.banner || "WAITING FOR DATA");
      note.textContent = "";
    }
  }

  /* ---------- map ---------- */
  const K = .2, M = 64;                  // px per mm, margin
  let mapDyn = null, frame = null;
  function mapFrame() {   // drawn extent (mm): width_mm x height_mm from the frame's origin, grown to take in the venue's room
    let x0 = 0, x1 = cfg.width_mm, y0 = 0, y1 = cfg.height_mm;
    const r = cfg.room;
    if (r) for (const [x, y] of r.walls.concat(...r.items.map(i => i.points))) {
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    return {x0, x1, y0, y1, X: x => M + (x - x0) * K, Y: y => M + (y1 - y) * K};
  }
  function roomLayer(X, Y) {   // the venue's walls and furniture (venue file `room`): context only, under every other layer
    const r = cfg.room; if (!r) return "";
    const poly = pts => pts.map(p => `${X(p[0])},${Y(p[1])}`).join(" ");
    let h = `<g class="room"><polygon class="room-walls" points="${poly(r.walls)}"/>`;
    for (const it of r.items) h += `<polygon class="room-item ${esc(it.kind)}" points="${poly(it.points)}"/>`;
    for (const it of r.items) {
      if (!it.label) continue;
      const xs = it.points.map(p => p[0]), ys = it.points.map(p => p[1]);
      const w = Math.max(...xs) - Math.min(...xs), ht = Math.max(...ys) - Math.min(...ys);
      const cx = X((Math.max(...xs) + Math.min(...xs)) / 2), cy = Y((Math.max(...ys) + Math.min(...ys)) / 2);
      const turn = ht > 1.5 * w ? ` transform="rotate(-90 ${cx} ${cy})"` : "";   // tall, narrow items read along their length
      h += `<text class="room-label" x="${cx}" y="${cy}" text-anchor="middle" dominant-baseline="middle"${turn}>${esc(it.label)}</text>`;
    }
    return h + `</g>`;
  }
  function routeLen(pts) { let l = 0; for (let i = 1; i < pts.length; i++) l += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); return l; }
  function routeAt(s) {
    const pts = cfg.route.points; let rest = Math.max(0, s);
    for (let i = 1; i < pts.length; i++) {
      const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], l = Math.hypot(x1 - x0, y1 - y0);
      if (rest <= l || i === pts.length - 1) { const f = Math.min(rest, l) / (l || 1); return {x: x0 + (x1 - x0) * f, y: y0 + (y1 - y0) * f, ang: Math.atan2(y1 - y0, x1 - x0)}; }
      rest -= l;
    }
  }
  function buildMap() {
    const svg = $("map"), z = cfg.zone;
    frame = mapFrame();
    const {X, Y, x0, x1, y0, y1} = frame, W = x1 - x0, H = y1 - y0;
    svg.setAttribute("viewBox", `0 0 ${W * K + 2 * M} ${H * K + 2 * M}`);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    let h = `<defs>` + Object.entries(ZCOL).map(([k, c]) => `<pattern id="hz-${k}" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="9" stroke="${c}" stroke-width="3.5"/></pattern>`).join("") + `</defs>`;
    h += `<rect x="${X(x0)}" y="${Y(y1)}" width="${W * K}" height="${H * K}" fill="${COL.paper}" stroke="${COL.maroon}" stroke-width="4"/>`;
    h += roomLayer(X, Y);
    const g0 = v => (Math.floor(v / 1000) + 1) * 1000;   // first whole metre inside the extent
    for (let mm = g0(x0); mm < x1; mm += 1000) h += `<line class="chart-grid" x1="${X(mm)}" y1="${Y(y0)}" x2="${X(mm)}" y2="${Y(y1)}"/>`;
    for (let mm = g0(y0); mm < y1; mm += 1000) h += `<line class="chart-grid" x1="${X(x0)}" y1="${Y(mm)}" x2="${X(x1)}" y2="${Y(mm)}"/>`;
    for (let mm = Math.ceil(x0 / 1000) * 1000; mm <= x1; mm += 1000) h += `<text class="axis" x="${X(mm)}" y="${Y(y0) + 20}" text-anchor="middle">${mm / 1000} m</text>`;
    for (let mm = g0(y0); mm <= y1; mm += 1000) h += `<text class="axis" x="${X(x0) - 8}" y="${Y(mm) + 5}" text-anchor="end">${mm / 1000}</text>`;
    // the car's taped route: tape under a dashed maroon line
    const pts = cfg.route.points.map(p => `${X(p[0])},${Y(p[1])}`).join(" ");
    h += `<polyline points="${pts}" fill="none" stroke="#DAD4C8" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>`;
    h += `<polyline points="${pts}" fill="none" stroke="${COL.maroon}" stroke-width="4" stroke-dasharray="12 8" stroke-linecap="round" stroke-linejoin="round"/>`;
    const re = cfg.route.points[cfg.route.points.length - 1];
    h += `<text class="axis" x="${X(re[0])}" y="${Y(re[1]) + 46}" text-anchor="end" style="font-size:22px">car route ${esc(cfg.route.id || "")}</text>`;
    const tick = (s, col, w, label) => {
      if (s == null) return ""; const r = routeAt(s), nx = -Math.sin(r.ang), ny = Math.cos(r.ang), a = 30;
      return `<line x1="${X(r.x) - nx * a}" y1="${Y(r.y) + ny * a}" x2="${X(r.x) + nx * a}" y2="${Y(r.y) - ny * a}" stroke="${col}" stroke-width="${w * 1.4}" stroke-linecap="round"/>` +
        (label ? `<text class="mlab" x="${X(r.x) - nx * a - 4}" y="${Y(r.y) + ny * a + 24}" text-anchor="end" style="fill:${col}">${label}</text>` : "");
    };
    h += tick(z.s_entry_mm, COL.maroon, 2.5, "") + tick(z.s_exit_mm, COL.maroon, 2.5, "") + tick(z.s_stop_line_mm, COL.brick, 6, "STOP");
    for (const a of cfg.anchors) {
      const x = X(a.x_mm), y = Y(a.y_mm);
      h += `<path d="M${x + 3} ${y - 19}L${x + 21} ${y + 15}L${x - 15} ${y + 15}z" fill="${COL.ink}"/><path d="M${x} ${y - 22}L${x + 18} ${y + 12}L${x - 18} ${y + 12}z" fill="${COL.maroon}" stroke="${COL.sticker}" stroke-width="3" stroke-linejoin="round"/>`;
      h += `<text class="mlab" x="${x}" y="${y + (a.y_mm > y0 + H / 2 ? 44 : -32)}" text-anchor="middle">${esc(a.id)}</text>`;
    }
    h += `<g id="mapdyn"></g>`;
    svg.innerHTML = h; mapDyn = $("mapdyn");
  }
  function drawMap() {
    if (!cfg) return;
    if (!mapDyn) buildMap();
    const z = cfg.zone, {X, Y} = frame;
    const zs = snap ? snap.zone.state : "UNKNOWN", zc = ZCOL[zs] || COL.brick, zx = X(z.x_min_mm), zy = Y(z.y_max_mm);
    const zw = (z.x_max_mm - z.x_min_mm) * K, zh = (z.y_max_mm - z.y_min_mm) * K;
    let h = `<rect x="${zx}" y="${zy}" width="${zw}" height="${zh}" fill="url(#hz-${ZCOL[zs] ? zs : "UNKNOWN"})" opacity=".55"/>`;
    h += `<rect x="${zx}" y="${zy}" width="${zw}" height="${zh}" fill="none" stroke="${zc}" stroke-width="4" stroke-dasharray="14 7"/>`;
    const zl = `${z.id} ${zs}${snap && snap.zone.holder ? " - " + snap.zone.holder : ""}`;
    h += `<rect x="${zx + 6}" y="${zy + 6}" width="${zl.length * 14 + 18}" height="36" fill="${zc}" stroke="${COL.ink}" stroke-width="2"/><text x="${zx + 15}" y="${zy + 30}" style="fill:#fff;font-size:24px">${esc(zl)}</text>`;
    if (snap) {
      h += links(X, Y) + trails(X, Y) + fixedNodes(X, Y);
      for (const p of Object.values(snap.poses)) h += pose(p, X, Y);
    }
    mapDyn.innerHTML = h;
  }
  const rssiCol = r => r == null ? COL.slate : r >= -60 ? COL.olive : r >= -75 ? COL.ochre : COL.brick;
  function links(X, Y) {
    const g = snap.graph; if (!g) return "";
    let h = "";
    for (const e of g.edges) {   // direct links (hops = 1) between nodes that have a position; colour = RSSI, grey and dashed = old report
      const col = e.stale ? GREY : rssiCol(e.rssi_dbm), w = e.rssi_dbm == null ? 3 : Math.max(3, Math.min(8, (e.rssi_dbm + 95) / 6));
      const x1 = X(e.a_mm[0]), y1 = Y(e.a_mm[1]), x2 = X(e.b_mm[0]), y2 = Y(e.b_mm[1]);
      h += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${col}" stroke-width="${w.toFixed(1)}" stroke-linecap="round" ${e.stale ? 'stroke-dasharray="3 12" stroke-opacity=".9"' : 'stroke-opacity=".85"'}/>`;
      h += `<text class="mlab sm${e.stale ? " dimlab" : ""}" x="${(x1 + x2) / 2}" y="${(y1 + y2) / 2 - 7}" text-anchor="middle">${e.rssi_dbm == null ? "?" : e.rssi_dbm}${e.stale ? " old" : ""}</text>`;
    }
    return h;
  }
  function trails(X, Y) {      // the last 10 s of each 2-D vehicle, older = fainter
    let h = "";
    for (const p of Object.values(snap.poses)) {
      const t = p.trail || []; if (t.length < 2) continue;
      for (let i = 1; i < t.length; i++) {
        const f = 1 - t[i][2] / 10000;
        h += `<line x1="${X(t[i - 1][0])}" y1="${Y(t[i - 1][1])}" x2="${X(t[i][0])}" y2="${Y(t[i][1])}" stroke="${COL.maroon}" stroke-opacity="${(.12 + .6 * Math.max(0, f)).toFixed(2)}" stroke-width="${(3 + 4 * Math.max(0, f)).toFixed(1)}" stroke-linecap="round"/>`;
      }
    }
    return h;
  }
  const hopTxt = n => n.hops == null ? "" : n.hops === 0 ? "bridge link" : n.hops === 1 ? "direct" : n.hops + " hops";
  function shape(role, x, y, r, fill, line, dash) {
    const pts = a => a.map(q => q.join(",")).join(" "), hex = [], dia = [[0, -r * 1.25], [r * 1.25, 0], [0, r * 1.25], [-r * 1.25, 0]];
    for (let i = 0; i < 6; i++) hex.push([r * 1.1 * Math.cos(i * Math.PI / 3), r * 1.1 * Math.sin(i * Math.PI / 3)]);
    const el = (dx, dy, f, st) => {
      const a = `fill="${f}" ${st}`, g = n => `transform="translate(${x + dx} ${y + dy})"`;
      if (role === "coordinator") return `<polygon ${g()} points="${pts(hex)}" ${a}/>`;
      if (role === "bridge") return `<rect x="${x + dx - r}" y="${y + dy - r}" width="${2 * r}" height="${2 * r}" ${a}/>`;
      if (role === "far" || role === "lane_ref") return `<polygon ${g()} points="${pts(dia)}" ${a}/>`;
      if (role === "anchor") return `<polygon ${g()} points="${pts([[0, -r * 1.2], [r * 1.15, r * .9], [-r * 1.15, r * .9]])}" ${a}/>`;
      return `<circle cx="${x + dx}" cy="${y + dy}" r="${r}" ${a}/>`;
    };
    return el(3, 3, COL.ink, "") + el(0, 0, fill, `stroke="${line}" stroke-width="3.5" ${dash ? 'stroke-dasharray="6 4"' : ""}`);
  }
  function fixedNodes(X, Y) {   // placed by UWB survey: they have no UWB radio, so these never move
    let h = "";
    for (const n of snap.venue_nodes || []) {
      if (n.vehicle || !n.placed) continue;
      const px = X(n.x_mm), py = Y(n.y_mm), st = ROLE[n.role] || ROLE.relay, dead = n.stale, never = n.age_ms == null;
      h += shape(n.role, px, py, 19, dead ? GREY : st.fill, dead ? COL.slate : COL.sticker, dead);
      h += `<text x="${px}" y="${py + 8}" text-anchor="middle" style="font-size:22px;font-weight:700;fill:${dead ? COL.ink : "#ffffff"}">${st.ch}</text>`;
      const anc = "middle";
      const sub = never ? "not heard yet" : fmtAge(n.age_ms) + " ago" + (hopTxt(n) ? ", " + hopTxt(n) : "");
      h += `<text class="mlab${dead ? " dimlab" : ""}" x="${px}" y="${py + 46}" text-anchor="${anc}">${esc(n.label)}</text>` +
           `<text class="mlab sm${dead ? " dimlab" : ""}" x="${px}" y="${py + 68}" text-anchor="${anc}">${esc(sub)}</text>`;
    }
    return h;
  }
  function pose(p, X, Y) {
    const q = quality(p), cur = q === "VALID", car = p.kind ? p.kind === "car" : p.y_mm == null, col = car ? COL.slate : COL.maroon;
    const rt = p.y_mm == null ? routeAt(p.x_mm) : null;
    const m = p.map || (p.y_mm == null ? rt && {x_mm: rt.x, y_mm: rt.y, ang_rad: rt.ang} : {x_mm: p.x_mm, y_mm: p.y_mm});
    if (!m) return "";
    const x = m.x_mm, y = m.y_mm, ang = m.ang_rad || 0;
    let unc = "";
    if (p.y_mm == null) {
      if (p.sigma_mm) { const a = routeAt(p.x_mm - p.sigma_mm), b = routeAt(p.x_mm + p.sigma_mm);
        unc = `<line x1="${X(a.x)}" y1="${Y(a.y)}" x2="${X(b.x)}" y2="${Y(b.y)}" stroke="${col}" stroke-opacity=".3" stroke-width="30" stroke-linecap="butt"/>`; }
    } else if (p.sigma_mm) unc = `<circle cx="${X(x)}" cy="${Y(y)}" r="${p.sigma_mm * K}" fill="${col}" fill-opacity=".18" stroke="${col}" stroke-width="2.5" stroke-dasharray="6 4"/>`;
    const px = X(x), py = Y(y), fill = cur ? col : COL.paper, line = cur ? COL.sticker : (q === "STALE" || q === "DEGRADED" ? COL.ochre : COL.brick);
    const dash = cur ? "" : `stroke-dasharray="6 4"`;
    let body;
    if (car) body = `<g transform="translate(${px} ${py}) rotate(${-ang * 180 / Math.PI})"><rect x="-22" y="-14" width="52" height="34" rx="5" fill="${COL.ink}"/><rect x="-26" y="-18" width="52" height="34" rx="5" fill="${fill}" stroke="${line}" stroke-width="3.5" ${dash}/></g>`;
    else body = `<circle cx="${px + 3}" cy="${py + 3}" r="20" fill="${COL.ink}"/><circle cx="${px}" cy="${py}" r="20" fill="${fill}" stroke="${line}" stroke-width="3.5" ${dash}/>`;
    const cls = cur ? "" : (q === "STALE" || q === "DEGRADED" ? "warn" : "bad");
    const lab = `${(p.label || p.mobile).toUpperCase()} ${q} ${fmtAge(p.age_ms)}`;
    const z = p.zone, zl = z ? `zone ${z.state} - ${z.role}${z.wait ? " (" + z.wait + ")" : ""}${z.health && z.health !== q ? " - coordinator sees " + z.health : ""}` : "";
    const note = [zl, m.clamped ? "s outside the route" : ""].filter(Boolean).join(" - ");
    const right = px < M + (frame.x1 - frame.x0) * K / 2, ty = car || y > frame.y0 + (frame.y1 - frame.y0) * .75 ? py + 46 : py - 30, anc = right ? "start" : "end", tx = px + (right ? 30 : -30);
    return unc + body + `<text class="mlab ${cls}" x="${tx}" y="${ty}" text-anchor="${anc}">${esc(lab)}</text>` +
      (note ? `<text class="mlab sm" x="${tx}" y="${ty + 24}" text-anchor="${anc}">${esc(note)}</text>` : "");
  }

  /* ---------- panels ---------- */
  function renderZone() {
    const z = snap.zone, hb = z.heartbeat_age_ms;
    $("zoneId").textContent = z.zone_id || "Z1";
    let lease = "none";
    if (z.lease_remaining_ms != null) {
      const id = z.lease_id || "-"; leaseMax[id] = Math.max(leaseMax[id] || 0, z.lease_remaining_ms);
      const f = Math.min(1, z.lease_remaining_ms / (leaseMax[id] || 1));
      lease = `<b>${(z.lease_remaining_ms / 1000).toFixed(1)} s</b><div class="lease"><i style="width:${(f * 100).toFixed(0)}%"></i></div>`;
    }
    let rows = `<b>Holder</b><span>${z.holder ? esc(z.holder.toUpperCase()) : "none"}</span><b>Lease</b><span>${lease}</span>` +
      `<b>Coordinator</b><span><span class="st ${z.coordinator === "OK" ? "ok" : "bad"}">${esc(z.coordinator)}</span> heartbeat ${hb == null ? "never" : fmtAge(hb) + " ago"} <span class="dim">epoch ${z.epoch ?? "?"}</span></span>`;
    if (z.queue.length) rows += `<b>Queue</b><span>${esc(z.queue.join(", "))}</span>`;
    for (const [mob, why] of Object.entries(z.waiting)) rows += `<b>${esc(mob.toUpperCase())}</b><span><span class="tag warn">WAIT</span>${esc(why)}</span>`;
    if (z.intrusion) rows += `<b>Alert</b><span><span class="tag crit">INTRUSION</span></span>`;
    if (z.last_clearance) rows += `<b>Clearance</b><span>${esc(z.last_clearance.basis)} <span class="dim">${fmtAge(snap.now_ms - z.last_clearance.rx_ms)} ago</span></span>`;
    const hist = snap.log.filter(l => l.type.startsWith("zone.")).slice(0, 6);
    const HL = {"zone.deny": ["WAIT", "warn"], "zone.grant": ["GRANT", "ok"], "zone.clearance": ["CLEARANCE", "cleared"], "zone.release": ["RELEASE", ""], "zone.request": ["REQUEST", ""]};
    const hh = hist.map(l => { const [n, c] = HL[l.type] || [l.type, ""]; const mob = (/mobile=(\w+)/.exec(l.text) || [])[1];
      return `<span><span class="tag ${c}">${n}</span>${esc(mob || "")} <span class="dim">${fmtAge(l.age_ms)}</span></span>`; }).join("");
    $("zonebody").innerHTML = `<div class="zstate ${esc(z.state)}">${esc(z.state)}</div><div class="zrows">${rows}</div><div id="zhist">${hh || '<span class="dim">no zone events yet</span>'}</div>`;
  }
  function renderPoses() {
    let t = "<tr><th>Mobile</th><th>Position (m)</th><th>Quality</th><th>Age</th><th>Zone</th></tr>";
    const ps = Object.values(snap.poses);
    for (const p of ps) {
      const pos = p.y_mm == null ? `s = ${m2(p.x_mm)} (route)` : `${m2(p.x_mm)}, ${m2(p.y_mm)}`;
      const sg = p.sigma_mm ? ` <span class="dim">&plusmn;${m2(p.sigma_mm)}</span>` : "";
      t += `<tr><td><b>${esc((p.label || p.mobile).toUpperCase())}</b></td><td>${pos}${sg}</td><td><span class="st ${esc(quality(p))}">${esc(quality(p))}</span></td><td>${fmtAge(p.age_ms)}</td><td>${p.zone ? esc(p.zone.role) : ""}</td></tr>`;
    }
    $("poses").innerHTML = t + (ps.length ? "" : `<tr><td colspan="5" class="dim">no positions yet</td></tr>`);
  }
  const nodeState = n => n.status === "OFFLINE" ? "OFFLINE" : n.age_ms > 2000 ? "STALE" : "UP";
  function renderMesh() {
    const vn = snap.venue_nodes || [];
    let t;
    if (vn.length) {   // the venue file's nodes: heard-from age and hops to the bridge (frame header hop_count)
      t = "<table class='scrap'><tr><th>Node</th><th>Role</th><th>State</th><th>Hops</th><th>Last seen</th></tr>";
      for (const n of vn) {
        const s = n.age_ms == null ? "NEVER" : n.stale ? "STALE" : "UP";
        t += `<tr><td><b>${esc(n.label)}</b> <span class="dim">#${n.id}</span></td><td>${esc(n.role)}</td><td><span class="st ${s === "UP" ? "ok" : s === "STALE" ? "warn" : "bad"}">${s}</span></td><td>${n.hops == null ? "-" : n.hops === 0 ? "bridge" : n.hops}</td><td>${n.age_ms == null ? "-" : fmtAge(n.age_ms)}</td></tr>`;
      }
      for (const u of snap.unlisted_nodes || []) t += `<tr><td><b>#${esc(u.id)}</b></td><td class="dim">not in venue file</td><td><span class="st ${u.age_ms > 5000 ? "warn" : "ok"}">${u.age_ms > 5000 ? "STALE" : "UP"}</span></td><td>${u.hops ?? "-"}</td><td>${fmtAge(u.age_ms)}</td></tr>`;
      t += "</table>";
    } else {
      t = "<table class='scrap'><tr><th>Node</th><th>Role</th><th>State</th><th>Last seen</th></tr>";
      for (const n of snap.nodes) { const s = nodeState(n); t += `<tr><td><b>${esc(n.name)}</b></td><td>${esc(n.role || "?")}</td><td><span class="st ${s === "UP" ? "ok" : s === "STALE" ? "warn" : "bad"}">${s}</span></td><td>${fmtAge(n.age_ms)}</td></tr>`; }
      t += (snap.nodes.length ? "" : "<tr><td colspan='4' class='dim'>no node status yet</td></tr>") + "</table>";
    }
    $("nodesWrap").innerHTML = t;
    // topology: nodes on a circle, neighbour links between them (link.neighbor events and NEIGHBOR_REPORT direct links)
    const label = id => { const n = vn.find(q => String(q.id) === String(id)); return n ? n.label : id; };
    const gl = ((snap.graph && snap.graph.edges) || []).map(e => ({a: label(e.a), b: label(e.b), rssi_dbm: e.rssi_dbm, status: e.stale ? "STALE" : "FRESH"}));
    const allLinks = snap.links.concat(gl);
    const names = [...new Set([...snap.nodes.map(n => n.name), ...vn.map(n => n.label), ...allLinks.flatMap(l => [l.a, l.b])])];
    const byName = Object.fromEntries(snap.nodes.map(n => [n.name, n]));
    for (const n of vn) if (!byName[n.label]) byName[n.label] = {age_ms: n.age_ms == null ? 1e9 : n.age_ms, status: n.age_ms == null || n.stale ? "OFFLINE" : "ONLINE"};
    const cx = 150, cy = 120, r = 88, pos = {};
    names.forEach((n, i) => { const a = -Math.PI / 2 + i * 2 * Math.PI / Math.max(1, names.length); pos[n] = [cx + r * Math.cos(a) * 1.25, cy + r * Math.sin(a)]; });
    let h = "";
    for (const l of allLinks) {
      const a = pos[l.a], b = pos[l.b], stale = l.status === "STALE", w = l.rssi_dbm == null ? 2 : Math.max(2, Math.min(7, (l.rssi_dbm + 95) / 8));
      h += `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${stale ? COL.brick : COL.maroon}" stroke-opacity="${stale ? .8 : .7}" stroke-width="${w.toFixed(1)}" ${stale ? 'stroke-dasharray="6 5"' : ""}/>`;
    }
    for (const n of names) {
      const [x, y] = pos[n], nd = byName[n], c = !nd ? COL.slate : ({UP: COL.olive, STALE: COL.ochre, OFFLINE: COL.brick})[nodeState(nd)];
      h += `<circle cx="${x + 2}" cy="${y + 2}" r="13" fill="${COL.ink}"/><circle cx="${x}" cy="${y}" r="13" fill="${c}" stroke="${COL.sticker}" stroke-width="3"/>` +
        `<text class="mlab" x="${x}" y="${y + (y > cy ? 32 : -20)}" text-anchor="middle" style="font-size:15px">${esc(n)}</text>`;
    }
    const lq = allLinks.length ? "" : `<text class="axis" x="150" y="125" text-anchor="middle">no links reported</text>`;
    $("topo").setAttribute("viewBox", "0 0 300 250"); $("topo").innerHTML = h + lq;
  }
  function renderLists() {
    $("alerts").innerHTML = snap.alerts.length ? snap.alerts.map(a =>
      `<li><span class="tag ${a.active ? esc(a.severity) : "cleared"}">${a.active ? "ACTIVE" : "cleared"}</span>${esc(a.code)} ${esc(a.text)}</li>`).join("") : `<li class="dim">none</li>`;
    const dbg = $("dbgToggle").checked;   // bridge debug: the bridge's own LOG text, off by default
    $("log").innerHTML = (dbg ? snap.bridge_log || [] : snap.log).slice(0, 14).map(l => `<li><span class="dim">${fmtAge(l.age_ms)}</span> ${dbg ? "" : `<b>${esc(l.type)}</b> `}${esc(l.text)}</li>`).join("") || `<li class="dim">${dbg ? "no bridge log yet" : "no events yet"}</li>`;
    $("foot").textContent = `${snap.mode === "replay" ? "replay of " + snap.replay.file : "session " + snap.session_id} | events ${snap.events} | ` +
      (snap.mode === "replay" ? "playing at " + snap.replay.speed + "x in a loop" : "recording " + (snap.recording ?? "off")) + " | observer view: nothing is sent into the mesh except PIN-gated commands";
  }
  function renderStop() {   // emergency stop: names the node that sent STOP, stays until run_enable returns
    const b = $("stop"), st = snap && snap.stop;
    b.hidden = !(st && st.active);
    if (b.hidden) return;
    const who = st.node == null ? "" : `${st.label || "node " + st.node} <span class="dim">(node ${esc(st.node)})</span>`;
    b.className = st.phase === "STOPPED" ? "" : "pressed";
    $("stopTitle").textContent = st.phase === "STOPPED" && st.node == null ? "RUN OFF" : "STOP";
    $("stopText").innerHTML = st.phase === "STOPPED"
      ? (st.node == null ? "run_enable withdrawn by the coordinator, no STOP command seen" : `pressed at <b>${who}</b> - run_enable is off`) + ` <span class="dim">${fmtAge(st.since_ms)}</span>`
      : `pressed at <b>${who}</b> - waiting for the coordinator`;
  }
  function render() {
    provenance();
    document.querySelectorAll("#modeSeg .pb").forEach(b => b.classList.toggle("on", b.dataset.mode === mode));
    $("recSel").hidden = mode !== "replay";
    $("cmdBtn").disabled = mode === "replay";
    renderStop();
    if (snap) { renderZone(); renderPoses(); renderMesh(); renderLists(); renderCmdLog(); }
    drawMap();
    if (snap) listeners.forEach(f => { try { f(snap); } catch (e) { console.error(e); } });
  }

  /* ---------- replay selector ---------- */
  async function loadRecordings() {
    try {
      const j = await (await fetch("/api/recordings")).json(), sel = $("recSel");
      const cur = rec;
      sel.innerHTML = `<option value="">Newest (${esc(j.default || "none")})</option>` + j.files.map(f =>
        `<option value="${esc(f.file)}">${esc(f.file)}${f.sample ? " [MOCK sample]" : ""}${f.live ? " [recording now]" : ""}</option>`).join("");
      sel.value = cur;
    } catch (e) { /* offline: keep the old list */ }
  }
  $("recSel").addEventListener("change", e => setMode("replay", e.target.value));
  document.querySelectorAll("#modeSeg .pb").forEach(b => b.addEventListener("click", () => {
    if (b.dataset.mode !== mode) { setMode(b.dataset.mode, ""); if (b.dataset.mode === "replay") loadRecordings(); }
  }));

  /* ---------- commands drawer ---------- */
  async function probeCommands() {
    try {
      const r = await fetch("/api/commands");
      const j = r.ok ? await r.json() : null;
      const next = j && j.enabled ? j.commands : null;
      if (JSON.stringify(next) !== JSON.stringify(cmds)) { cmds = next; buildCmdForm(); }
    } catch (e) { if (cmds) { cmds = null; buildCmdForm(); } }
    $("cmdBtn").hidden = !cmds;
    if (!cmds) $("drawer").hidden = true;
    else if (qs.get("drawer") === "1" && !probeCommands.opened) { probeCommands.opened = true; $("drawer").hidden = false; }
  }
  function buildCmdForm() {
    const sel = $("cmdSel"), keep = sel.value;
    sel.innerHTML = (cmds || []).map(c => `<option value="${esc(c.id)}">${esc(c.label || c.id)} (${esc(c.class || "")})</option>`).join("");
    if (keep) sel.value = keep;
    buildArgs();
  }
  function buildArgs() {
    const c = (cmds || []).find(x => x.id === $("cmdSel").value);
    $("cmdArgs").innerHTML = ((c && c.args) || []).map(a => `<div class="field"><label for="arg-${esc(a.name)}">${esc(a.name)}${a.optional ? " (opt.)" : ""}</label>` +
      `<input id="arg-${esc(a.name)}" data-arg="${esc(a.name)}" data-type="${esc(a.type)}" ${a.type === "int" ? `type="number" inputmode="numeric" ${a.min != null ? `min="${a.min}"` : ""} ${a.max != null ? `max="${a.max}"` : ""}` : 'type="text"'}></div>`).join("");
  }
  async function sendCmd() {
    const msg = $("cmdMsg"), c = $("cmdSel").value, pin = $("pin").value || sessionStorage.getItem("pm-pin") || "";
    if (mode === "replay") { msg.textContent = "Commands are off while replaying."; return; }
    if (!pin) { msg.textContent = "Enter the PIN."; $("pin").focus(); return; }
    const args = {};
    document.querySelectorAll("#cmdArgs [data-arg]").forEach(i => { if (i.value !== "") args[i.dataset.arg] = i.dataset.type === "int" ? parseInt(i.value, 10) : i.value; });
    try {
      const r = await fetch("/api/cmd", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({cmd: c, args, pin})});
      let j = {}; try { j = await r.json(); } catch (e) { /* no body */ }
      if (r.ok) { sessionStorage.setItem("pm-pin", pin); $("pin").value = ""; $("pin").placeholder = "stored for this session"; msg.textContent = `Sent ${j.sent || c} (${j.id || ""})`; }
      else {
        if (r.status === 403) sessionStorage.removeItem("pm-pin");
        msg.textContent = (typeof j.detail === "string" ? j.detail : "") || ({403: "Wrong PIN.", 400: "Not allowed.", 503: "No bridge connected."})[r.status] || "Error " + r.status;
      }
    } catch (e) { msg.textContent = "Server unreachable."; }
  }
  function renderCmdLog() {
    const list = (snap && snap.commands) || [];
    const cls = {replied: "ok", no_reply: "bad", sent: "warn"};   // newest first
    $("cmdLog").innerHTML = list.slice(0, 12).map(c =>
      `<li><span class="tag ${cls[c.status] || "warn"}">${esc((c.status || "?").replace("_", " "))}</span><b>${esc(c.cmd)}</b> ${esc(c.reply || "")} <span class="dim">${esc(c.id || "")} ${esc((c.t || "").slice(11, 19))}</span></li>`).join("") || `<li class="dim">no commands yet</li>`;
  }
  $("dbgToggle").addEventListener("change", () => { $("logTitle").textContent = $("dbgToggle").checked ? "Bridge log" : "Events"; if (snap) renderLists(); });
  $("cmdBtn").addEventListener("click", () => { $("drawer").hidden = !$("drawer").hidden; });
  $("drawerClose").addEventListener("click", () => { $("drawer").hidden = true; });
  $("cmdSel").addEventListener("change", buildArgs);
  $("cmdSend").addEventListener("click", sendCmd);
  $("pinForget").addEventListener("click", () => { sessionStorage.removeItem("pm-pin"); $("pin").value = ""; $("pin").placeholder = ""; $("cmdMsg").textContent = "PIN forgotten."; });
  document.querySelectorAll("a.calLink").forEach(a => { a.href = "/calibrate" + (EMBED ? "?embed=1" : ""); });
  if (sessionStorage.getItem("pm-pin")) $("pin").placeholder = "stored for this session";

  /* ---------- toast ---------- */
  function toast(m) { const t = $("toast"); t.textContent = m; t.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), 4000); }

  /* ---------- deck integration: live/replay switching and clicker keys ---------- */
  addEventListener("message", e => {
    const d = e.data;
    if (!d || d.type !== "proximesh-deck") return;
    if (d.cmd === "replay" && mode !== "replay") setMode("replay", qs.get("rec") || "");
    else if (d.cmd === "live" && mode !== "live") setMode("live", "");
  });
  if (EMBED && parent !== window) {
    const FWD = ["ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End", "Escape", "o", "f"];
    addEventListener("keydown", e => {
      if (e.ctrlKey || e.metaKey || e.altKey || FWD.indexOf(e.key) < 0) return;
      const t = e.target; if (t && /^(INPUT|SELECT|TEXTAREA)$/.test(t.tagName)) return;
      if (e.key === "Escape" && !$("drawer").hidden) { $("drawer").hidden = true; return; }
      e.preventDefault(); parent.postMessage({type: "proximesh-key", key: e.key}, "*");
    });
  }
  addEventListener("keydown", e => { if (e.key === "Escape" && !EMBED) $("drawer").hidden = true; });

  /* ---------- start ---------- */
  window.PM = {onSnapshot: f => listeners.push(f), snapshot: () => snap, get config() { return cfg; }, get mode() { return mode; }, toast};
  const cat = new Image(); cat.onload = () => { $("cat").hidden = false; }; cat.src = "/assets/stickers/cat-3.webp";
  fetch("/api/config").then(r => r.json()).then(c => { cfg = c; mapDyn = null; drawMap(); });
  addEventListener("resize", () => {});
  if (mode === "replay") loadRecordings();
  probeCommands(); setInterval(probeCommands, 15000);
  render(); connect();
})();
