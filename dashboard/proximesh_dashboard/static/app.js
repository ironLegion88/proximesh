"use strict";
let cfg = null, snap = null;
const $ = id => document.getElementById(id);
const cv = $("map"), g = cv.getContext("2d");
const fmtAge = ms => ms == null ? "?" : ms < 10000 ? ms + " ms" : (ms / 1000).toFixed(1) + " s";
const m = mm => (mm / 1000).toFixed(2);

fetch("/api/config").then(r => r.json()).then(c => { cfg = c; draw(); });

function connect() {
  const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  ws.onmessage = e => { snap = JSON.parse(e.data); setConn(true); render(); };
  ws.onclose = () => { setConn(false); render(); setTimeout(connect, 1000); };
}
function setConn(ok) { const c = $("conn"); c.textContent = ok ? "LIVE LINK" : "DISCONNECTED"; c.className = "pill " + (ok ? "ok" : "bad"); }

// Provenance wording follows IF-EVENT-EVIDENCE 4.2.
function provText(p) {
  if (p.replay) return "RECORDED " + (p.replay.run_id || "");
  return {MOCK: "MOCK DATA - interface test only", LIVE_HARDWARE: "", SIMULATED: "SIMULATED", INSTRUMENT: "GROUND TRUTH"}[p.origin] ?? "";
}

function render() {
  if (!snap) return;
  const disc = $("conn").classList.contains("bad");
  $("banner").textContent = disc ? "DISCONNECTED - values below are not live" : (snap.banner || provText(snap.provenance));
  const z = snap.zone;
  let zh = `<div class="big ${z.state}">${z.state}</div>`;
  zh += `<div>Holder: <b>${z.holder ?? "none"}</b>` + (z.lease_remaining_ms != null ? ` &nbsp; Lease: <b>${(z.lease_remaining_ms / 1000).toFixed(1)} s</b>` : "") + `</div>`;
  zh += `<div>Coordinator: <span class="${z.coordinator}">${z.coordinator}</span> <span class="dim">(heartbeat ${fmtAge(z.heartbeat_age_ms)} ago, epoch ${z.epoch ?? "?"})</span></div>`;
  for (const [mob, why] of Object.entries(z.waiting)) zh += `<div class="WARN"><span class="tag">${mob.toUpperCase()} WAIT</span> ${why}</div>`;
  if (z.queue.length) zh += `<div>Queue: ${z.queue.join(", ")}</div>`;
  if (z.intrusion) zh += `<div class="CRIT"><span class="tag">INTRUSION</span></div>`;
  if (z.last_clearance) zh += `<div class="dim">Last CLEARANCE: ${z.last_clearance.basis} (${fmtAge(snap.now_ms - z.last_clearance.rx_ms)} ago)</div>`;
  $("zonebody").innerHTML = zh;

  let t = "<tr><th>Mobile</th><th>Position (m)</th><th>Age</th><th>Status</th></tr>";
  for (const p of Object.values(snap.poses)) {
    const pos = p.y_mm == null ? `s = ${m(p.x_mm)} (1-D)` : `${m(p.x_mm)}, ${m(p.y_mm)}`;
    const stale = p.status !== "CURRENT";
    t += `<tr><td><b>${p.mobile}</b></td><td class="${stale ? "stale-row" : ""}">${pos}</td><td>${fmtAge(p.age_ms)}</td><td class="${p.status}"><b>${p.status}</b></td></tr>`;
  }
  $("poses").innerHTML = t;

  $("alerts").innerHTML = snap.alerts.length ? snap.alerts.map(a =>
    `<li class="${a.active ? a.severity : "cleared"}"><b>${a.active ? "ACTIVE" : "cleared"}</b> ${a.code} ${a.text}</li>`).join("") : `<li class="dim">none</li>`;

  const bad = snap.nodes.filter(n => n.status !== "ONLINE").map(n => n.name);
  $("nodes").innerHTML = snap.nodes.map(n => `<span class="${n.status}">${n.name}${n.status === "ONLINE" ? "" : " (OFFLINE " + fmtAge(n.age_ms) + ")"}</span>`).join(" &middot; ")
    + `<div class="dim">Links: ` + (snap.links.length ? snap.links.map(l => `<span class="${l.status}">${l.a}-${l.b} ${l.rssi_dbm ?? "?"} dBm</span>`).join(", ") : "none") + `</div>`;

  $("log").innerHTML = snap.log.slice(0, 8).map(l => `<li><span class="dim">${fmtAge(l.age_ms)} ago</span> ${l.type} ${l.text}</li>`).join("");
  $("foot").textContent = `session ${snap.session_id} | events ${snap.events} | recording ${snap.recording ?? "off"} | observer-only: nothing is sent into the mesh`;
  draw();
}

function draw() {
  const r = cv.getBoundingClientRect(), d = window.devicePixelRatio || 1;
  cv.width = r.width * d; cv.height = r.height * d; g.setTransform(d, 0, 0, d, 0, 0);
  g.clearRect(0, 0, r.width, r.height);
  if (!cfg) return;
  const pad = 40, sc = Math.min((r.width - 2 * pad) / cfg.width_mm, (r.height - 2 * pad) / cfg.height_mm);
  const ox = (r.width - cfg.width_mm * sc) / 2, oy = (r.height + cfg.height_mm * sc) / 2;
  const X = x => ox + x * sc, Y = y => oy - y * sc;
  g.strokeStyle = "#777"; g.lineWidth = 2; g.strokeRect(X(0), Y(cfg.height_mm), cfg.width_mm * sc, cfg.height_mm * sc);

  const z = cfg.zone, zs = snap ? snap.zone.state : "UNKNOWN";
  const zc = {FREE: "#4cff7a", GRANTED: "#5ac8ff", CLEARING: "#ffd000", UNCERTAIN: "#ff5a5a"}[zs] || "#888";
  g.fillStyle = zc + "33"; g.strokeStyle = zc; g.lineWidth = 3; g.setLineDash([10, 6]);
  g.fillRect(X(z.x_min_mm), Y(z.y_max_mm), (z.x_max_mm - z.x_min_mm) * sc, (z.y_max_mm - z.y_min_mm) * sc);
  g.strokeRect(X(z.x_min_mm), Y(z.y_max_mm), (z.x_max_mm - z.x_min_mm) * sc, (z.y_max_mm - z.y_min_mm) * sc);
  g.setLineDash([]); g.fillStyle = zc; g.font = "bold 22px system-ui";
  g.fillText(`${z.id} ${zs}${snap && snap.zone.holder ? " - " + snap.zone.holder : ""}`, X(z.x_min_mm) + 6, Y(z.y_max_mm) + 26);

  const pts = cfg.route.points; g.strokeStyle = "#aaa"; g.lineWidth = 4; g.beginPath();
  pts.forEach((p, i) => i ? g.lineTo(X(p[0]), Y(p[1])) : g.moveTo(X(p[0]), Y(p[1]))); g.stroke();
  const rp = s => [pts[0][0] + s, pts[0][1]];            // single straight segment along +x
  const line = (s, col) => { const [x, y] = rp(s); g.strokeStyle = col; g.lineWidth = 4; g.beginPath(); g.moveTo(X(x), Y(y) - 26); g.lineTo(X(x), Y(y) + 26); g.stroke(); };
  line(z.s_stop_line_mm, "#ff5a5a");

  g.font = "bold 22px system-ui";
  for (const a of cfg.anchors) {
    g.fillStyle = "#fff"; g.beginPath(); g.moveTo(X(a.x_mm), Y(a.y_mm) - 14); g.lineTo(X(a.x_mm) + 13, Y(a.y_mm) + 10); g.lineTo(X(a.x_mm) - 13, Y(a.y_mm) + 10); g.closePath(); g.fill();
    g.fillText(a.id, X(a.x_mm) + 18, Y(a.y_mm) - 6);
  }
  if (!snap) return;
  for (const p of Object.values(snap.poses)) {
    const [x, y] = p.y_mm == null ? rp(p.x_mm) : [p.x_mm, p.y_mm];
    const cur = p.status === "CURRENT", col = p.mobile === "car" ? "#ff9f40" : "#5ac8ff";
    g.lineWidth = 4; g.strokeStyle = cur ? col : "#ffd000"; g.fillStyle = cur ? col : "#000";
    g.setLineDash(cur ? [] : [6, 5]);
    g.beginPath();
    if (p.mobile === "car") g.rect(X(x) - 18, Y(y) - 12, 36, 24); else g.arc(X(x), Y(y), 16, 0, 7);
    g.fill(); g.stroke(); g.setLineDash([]);
    g.fillStyle = cur ? "#fff" : "#ffd000";
    g.fillText(`${p.mobile.toUpperCase()}${cur ? "" : " " + p.status} ${fmtAge(p.age_ms)}`, X(x) + 24, Y(y) - 18);
  }
}
window.addEventListener("resize", draw);
connect();
