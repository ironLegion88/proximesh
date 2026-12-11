"""Pure state model: nodes, positions with validity and age, zone view, alerts.

No I/O and no clock of its own: every call takes the host monotonic time in
milliseconds, so behaviour is deterministic and unit-testable. Input is the
`proximesh.event/1` envelope (see IF-EVENT-EVIDENCE); unknown fields are ignored.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .config import ARENA, node_by_id
from .geometry import route_at
from .linkgraph import build_graph

# Display thresholds (proposals; freeze before demonstration).
POSE_STALE_MS = 1000      # a position older than this is never shown as current
NODE_OFFLINE_MS = 3000    # no status for this long marks a node OFFLINE
LINK_STALE_MS = 3000
COORD_LOST_MS = 2000      # no ZONE_STATUS heartbeat for this long
NODE_STALE_MS = 5000      # a venue node not heard for this long is drawn grey
TRAIL_MS = 10000          # length of a 2-D vehicle's trail
VEHICLE_LINK_MS = 5000    # a vehicle older than this is not used as a link endpoint
STOP_PRESS_MS = 5000      # a STOP command not followed by run_enable = 0 is shown as pressed for this long
HOPS_WINDOW_MS = 1500     # a node's hop count is the fewest hops over the frames it originated in this window
STOP_LINK_MS = 10000      # run_enable = 0 this soon after a STOP command is attributed to its sender
DEFAULT_IDS = {"car": "6", "ugv": "30"}     # apps/common/demo_registration.h, used when the venue lists none
HEALTH_NAMES = {0: "LOST", 1: "DEGRADED", 2: "VALID"}

ZONE_STATES = ("BOOT_GRACE", "FREE", "GRANTED", "CLEARING", "UNCERTAIN")


def rx_ms(event: dict) -> float:
    return event["time"]["host_rx_mono_ns"] / 1e6


@dataclass
class Pose:
    mobile: str
    mode: str
    x_mm: float | None
    y_mm: float | None          # None for ROUTE_1D (x_mm is then the along-route s)
    sigma_mm: float | None
    validity: str               # VALID | DEGRADED | LOST | INVALID
    age_reported_ms: float
    rx_ms: float


@dataclass
class Zone:
    zone_id: str = "Z1"
    state: str = "UNKNOWN"
    epoch: int | None = None
    holder: str | None = None
    lease_id: str | None = None
    lease_end_ms: float | None = None
    queue: list = field(default_factory=list)
    intrusion: bool = False
    last_heartbeat_ms: float | None = None
    last_clearance: dict | None = None
    waiting: dict = field(default_factory=dict)   # mobile -> reason of last WAIT
    run_enable: bool | None = None                # None until a ZONE_STATUS carries it
    health: dict = field(default_factory=dict)    # mobile -> coordinator's view of its estimate


class DashboardState:
    def __init__(self, pose_stale_ms=POSE_STALE_MS, node_offline_ms=NODE_OFFLINE_MS, arena: dict | None = None):
        self.pose_stale_ms = pose_stale_ms
        self.node_offline_ms = node_offline_ms
        self.arena = ARENA if arena is None else arena    # the live venue dict: survey saves show at once
        self.nodes: dict[str, dict] = {}
        self.poses: dict[str, Pose] = {}
        self.links: dict[str, dict] = {}
        self.zone = Zone()
        self.alerts: list[dict] = []
        self.log: deque = deque(maxlen=40)
        self.bridge_log: deque = deque(maxlen=60)   # the bridge's own LOG text, kept apart from the event log
        self.provenance: dict = {"origin": None, "replay": None}
        self.event_count = 0
        self.heard: dict[str, dict] = {}        # node id -> {rx_ms, copies} from frames it originated
        self.reports: dict[str, dict] = {}      # node id -> latest NEIGHBOR_REPORT {rx_ms, entries}
        self.trails: dict[str, deque] = {}      # mobile -> deque[(rx_ms, x_mm, y_mm)]
        self.last_event_ms: float | None = None
        self._press: dict | None = None         # last STOP command {node, t_ms, command_id}
        self._stop: dict | None = None          # active stop {node, since_ms} while run_enable = 0
        self._stop_alert: int | None = None
        self._stuck_alert: int | None = None    # STUCK_IN_ZONE derived from the zone status, open while it holds
        self._stale_open: dict[str, int] = {}   # mobile -> alert id while stale
        self._offline_open: dict[str, int] = {}
        self._alert_seq = 0

    # ---- ingest -------------------------------------------------------
    def ingest(self, event: dict) -> None:
        self.event_count += 1
        t = rx_ms(event)
        typ = event["type"]
        p = event.get("payload") or {}
        prov = event.get("provenance") or {}
        self.provenance = {"origin": prov.get("origin"), "replay": prov.get("replay")}
        self.last_event_ms = t
        self._note_heard(event, typ, t)
        handler = getattr(self, "_on_" + typ.replace(".", "_"), None)
        if handler:
            handler(event, p, t)
        self._log(t, typ, p)

    def _note_heard(self, event, typ, t):
        src = event.get("source") or {}
        nid = src.get("node_id")
        if nid is None or typ.startswith("ingest."):
            return
        hops = (src.get("via") or {}).get("hops")
        h = self.heard.setdefault(str(nid), {"rx_ms": t, "copies": deque()})
        h["rx_ms"] = t
        if hops is None:
            return          # no header hop count (a synthetic event): the last known value stands
        copies = h["copies"]
        copies.append((t, hops))
        while t - copies[0][0] > HOPS_WINDOW_MS:
            copies.popleft()

    @staticmethod
    def _hops(h: dict) -> int | None:
        """Hops to the bridge for a heard node: the fewest over the flood copies in the recent window.

        The bridge passes every copy of a flooded frame, so the latest copy alone jumps between routes.
        Copies of one frame arrive within milliseconds, far inside the window, so the minimum over the
        window is the shortest route of the frames in it. When a relay fails the short copies stop and
        the value rises once the window has passed them; when it returns the next short copy lowers it
        at once. `hop_count` is incremented by each forwarder, so 0 means heard straight from the origin.
        """
        return min((n for _, n in h["copies"]), default=None)

    def _log(self, t, typ, p):
        if typ in ("pose.est", "node.status", "zone.state", "link.neighbor", "node.neighbors"):
            return  # periodic traffic stays out of the event log
        if typ == "ingest.unknown" and p.get("link") == "LOG":
            # The bridge logs every frame it hears; shown only behind the page's bridge-debug toggle.
            self.bridge_log.appendleft({"t_ms": t, "text": str(p.get("text") or "").strip()})
            return
        if typ == "ingest.unknown" and p.get("link") == "HOST_TELEMETRY":
            # The bridge's own periodic telemetry: kept with its LOG text, out of the event log.
            self.bridge_log.appendleft({"t_ms": t, "text": _summary(typ, p)})
            return
        self.log.appendleft({"t_ms": t, "type": typ, "text": _summary(typ, p)})

    def _on_node_status(self, e, p, t):
        name = p.get("name") or str(p.get("node_id", (e.get("source") or {}).get("node_id")))
        self.nodes[name] = {"name": name, "role": p.get("role"), "rx_ms": t,
                            "battery_mv": p.get("battery_mv"), "fw_build": p.get("fw_build")}
        oid = self._offline_open.pop(name, None)
        if oid is not None:
            self._close(oid, t)

    def _on_pose_est(self, e, p, t):
        q = (e.get("quality") or {}).get("status", "INVALID")
        self.poses[p["mobile"]] = Pose(
            mobile=p["mobile"], mode=p.get("mode", "UNKNOWN"),
            x_mm=p.get("x_mm"), y_mm=p.get("y_mm"), sigma_mm=p.get("sigma_mm"),
            validity=q, age_reported_ms=(e.get("time") or {}).get("age_reported_ms") or 0,
            rx_ms=t)
        x, y = p.get("x_mm"), p.get("y_mm")
        if y is not None and x is not None and q not in ("LOST", "INVALID"):
            trail = self.trails.setdefault(p["mobile"], deque())
            trail.append((t, x, y))
            while trail and t - trail[0][0] > TRAIL_MS:
                trail.popleft()
        oid = self._stale_open.pop(p["mobile"], None)
        if oid is not None:
            self._close(oid, t)

    def _on_link_neighbor(self, e, p, t):
        key = f'{p["a"]}-{p["b"]}'
        self.links[key] = {"a": p["a"], "b": p["b"], "rssi_dbm": p.get("rssi_dbm"),
                           "loss_pct": p.get("loss_pct"), "rx_ms": t}

    def _on_node_neighbors(self, e, p, t):
        self.reports[str(p["node"])] = {"rx_ms": t, "entries": list(p.get("entries") or [])}

    def _on_node_command(self, e, p, t):
        if not p.get("stop"):
            return
        node = str(p.get("origin") or (e.get("source") or {}).get("node_id"))
        self._press = {"node": node, "t_ms": t, "command_id": p.get("command_id")}
        if self._stop is not None and self._stop["node"] is None:    # run_enable = 0 arrived first
            self._stop["node"] = node

    def _set_run_enable(self, run_enable: bool | None, t):
        """STOP banner state: starts at run_enable = 0, ends when it returns."""
        if run_enable is None:
            return
        if run_enable is False and self._stop is None:
            fresh = self._press and t - self._press["t_ms"] <= STOP_LINK_MS
            self._stop = {"node": self._press["node"] if fresh else None, "since_ms": t}
            self._stop_alert = self._open("STOP", "CRIT", "run_enable withdrawn" + (
                f" (STOP from node {self._stop['node']})" if self._stop["node"] else ""), t)
        elif run_enable is True and self._stop is not None:
            self._stop, self._press = None, None
            if self._stop_alert is not None:
                self._close(self._stop_alert, t)
                self._stop_alert = None

    def _on_zone_state(self, e, p, t):
        z = self.zone
        z.zone_id = p.get("zone_id", z.zone_id)
        z.state, z.epoch = p["state"], p.get("epoch")
        z.holder, z.lease_id = p.get("holder"), p.get("lease_id")
        rem = p.get("lease_remaining_ms")
        z.lease_end_ms = t + rem if (rem is not None and z.holder) else None
        z.queue = list(p.get("queue") or [])
        z.intrusion = bool(p.get("intrusion", False))
        z.last_heartbeat_ms = t
        z.run_enable = p["run_enable"] if "run_enable" in p else z.run_enable
        z.health = {str(h["node"]): HEALTH_NAMES.get(h["health"], str(h["health"])) for h in p.get("health") or []}
        self._set_run_enable(p.get("run_enable"), t)
        self._derive_stuck(rem, t)
        if z.state == "FREE":
            z.waiting.clear()

    def _on_zone_grant(self, e, p, t):
        self.zone.waiting.pop(p.get("mobile"), None)

    def _on_zone_deny(self, e, p, t):
        self.zone.waiting[p.get("mobile")] = p.get("reason", "WAIT")

    def _on_zone_clearance(self, e, p, t):
        self.zone.last_clearance = {"basis": p.get("basis"), "lease_id": p.get("lease_id"), "rx_ms": t}

    def _derive_stuck(self, rem, t):
        """STUCK_IN_ZONE, from the zone status: the coordinator does not send its alert over the mesh.

        Its lease ran out while the holder was inside, so the zone is UNCERTAIN with the holder kept and
        no lease time left. It stays open until the status leaves that state (an evacuation GRANT, an
        operator clear, or the holder leaving and the zone freeing).
        """
        z = self.zone
        stuck = z.state == "UNCERTAIN" and bool(z.holder) and rem == 0
        if stuck and self._stuck_alert is None:
            self._stuck_alert = self._open_logged(
                "STUCK_IN_ZONE", "CRIT",
                f"node {z.holder} lost inside the zone; zone stays reserved", t, z.holder)
        elif not stuck and self._stuck_alert is not None:
            self._close(self._stuck_alert, t)
            self._stuck_alert = None

    def _open_logged(self, code, severity, text, t, subject):
        """A derived alert: raised like any other and also written to the event log."""
        self.log.appendleft({"t_ms": t, "type": "alert", "text": f"mobile={subject} code={code} detail={text}"})
        return self._open(code, severity, text, t, subject)

    def _on_alert(self, e, p, t):
        if p.get("code") == "STUCK_IN_ZONE" and self._stuck_alert is not None:
            return    # already raised from the zone status
        self._open(p.get("code", "ALERT"), p.get("severity", "WARN"), p.get("detail", ""), t,
                   p.get("mobile"))

    # ---- alerts -------------------------------------------------------
    def _open(self, code, severity, text, t, subject=None):
        self._alert_seq += 1
        a = {"id": self._alert_seq, "code": code, "severity": severity, "text": text,
             "subject": subject, "t_ms": t, "active": True}
        self.alerts.append(a)
        del self.alerts[:-50]
        return self._alert_seq

    def _close(self, alert_id, t):
        for a in self.alerts:
            if a["id"] == alert_id:
                a["active"], a["cleared_ms"] = False, t

    def tick(self, now_ms: float) -> None:
        """Raise alerts that come from the passage of time (stale position, offline node)."""
        for m, pose in self.poses.items():
            if self.pose_age(pose, now_ms) > self.pose_stale_ms and m not in self._stale_open:
                self._stale_open[m] = self._open(
                    "STALE_POSE", "WARN", f"{m} position older than {self.pose_stale_ms} ms", now_ms, m)
        for name, n in self.nodes.items():
            if now_ms - n["rx_ms"] > self.node_offline_ms and name not in self._offline_open:
                self._offline_open[name] = self._open("NODE_OFFLINE", "WARN", f"{name} silent", now_ms, name)

    # ---- views --------------------------------------------------------
    @staticmethod
    def pose_age(pose: Pose, now_ms: float) -> float:
        return pose.age_reported_ms + max(0.0, now_ms - pose.rx_ms)

    def pose_status(self, pose: Pose, now_ms: float) -> str:
        """CURRENT only when fresh and VALID; otherwise the reason it is not."""
        if pose.validity in ("LOST", "INVALID"):
            return pose.validity
        if self.pose_age(pose, now_ms) > self.pose_stale_ms:
            return "STALE"
        return "CURRENT" if pose.validity == "VALID" else pose.validity

    # ---- venue and vehicle views ---------------------------------------
    def vehicle_id(self, kind: str) -> str:
        """Node ID of the car or UGV: the venue's node with that role, else the demonstration registration."""
        n = next((n for n in self.arena.get("nodes") or [] if n["role"] == kind), None)
        return str(n["id"]) if n else DEFAULT_IDS[kind]

    def vehicle_kind(self, mobile) -> str | None:
        """'car' or 'ugv' for a pose or zone subject given as a node ID or as the name the mock feed uses."""
        m = str(mobile)
        return next((k for k in ("car", "ugv") if m in (k, self.vehicle_id(k))), None)

    def node_label(self, node_id) -> str:
        n = node_by_id(self.arena, node_id)
        return n["label"] if n else f"node {node_id}"

    def _map_position(self, pose: Pose) -> dict | None:
        """Where the pose is drawn: the point itself for a 2-D estimate, `s` mapped onto the route for ROUTE_1D."""
        if pose.x_mm is None:
            return None
        if pose.y_mm is None:
            return route_at((self.arena.get("route") or {}).get("points"), pose.x_mm)
        return {"x_mm": pose.x_mm, "y_mm": pose.y_mm, "ang_rad": None, "clamped": False}

    def _vehicle_zone(self, pose: Pose, kind: str | None) -> dict:
        z = self.zone

        def same(other) -> bool:
            return other is not None and (str(other) == pose.mobile or (kind and self.vehicle_kind(other) == kind))
        role = ("HOLDER" if same(z.holder) else "QUEUED" if any(same(q) for q in z.queue)
                else "WAITING" if any(same(w) for w in z.waiting) else "IDLE")
        health = next((h for node, h in z.health.items() if same(node)), None)
        wait = next((r for w, r in z.waiting.items() if same(w)), None)
        return {"state": z.state, "role": role, "wait": wait, "health": health}

    def _trail(self, mobile: str, now_ms: float) -> list:
        return [[x, y, round(now_ms - t)] for t, x, y in self.trails.get(mobile, ())
                if 0 <= now_ms - t <= TRAIL_MS]

    def _venue_view(self, now_ms: float, poses: dict) -> tuple[list, dict, list]:
        """(venue_nodes, node id -> map position for links, heard nodes the venue file does not list)."""
        positions, rows, listed = {}, [], set()
        live = {}
        for p in poses.values():
            if p["kind"] and p["map"] and p["status"] not in ("LOST", "INVALID") and p["age_ms"] <= VEHICLE_LINK_MS:
                live[p["kind"]] = (p["map"]["x_mm"], p["map"]["y_mm"])
        for kind, xy in live.items():
            positions[self.vehicle_id(kind)] = xy
        for n in self.arena.get("nodes") or []:
            nid, vehicle = str(n["id"]), n["role"] in ("car", "ugv")
            listed.add(nid)
            xy = live.get(n["role"]) if vehicle else (
                (n["x_mm"], n["y_mm"]) if n["x_mm"] is not None and n["y_mm"] is not None else None)
            if xy and not vehicle:
                positions[nid] = xy
            rx, hops = None, None
            h = self.heard.get(nid)
            if h:
                hc = self._hops(h)
                rx, hops = h["rx_ms"], None if hc is None else hc + 1
            if n["role"] == "bridge" and self.last_event_ms is not None:
                rx, hops = self.last_event_ms, 0     # everything on this page arrived through the bridge
            age = None if rx is None else round(now_ms - rx)
            rows.append({"id": n["id"], "label": n["label"], "role": n["role"], "vehicle": vehicle,
                         "x_mm": xy[0] if xy else None, "y_mm": xy[1] if xy else None, "placed": xy is not None,
                         "age_ms": age, "stale": age is None or age > NODE_STALE_MS, "hops": hops})
        unlisted = [{"id": nid, "age_ms": round(now_ms - h["rx_ms"]),
                     "hops": None if self._hops(h) is None else self._hops(h) + 1}
                    for nid, h in sorted(self.heard.items(), key=lambda kv: (len(kv[0]), kv[0]))
                    if nid not in listed and nid not in (self.vehicle_id("car"), self.vehicle_id("ugv"))]
        return rows, positions, unlisted

    def stop_view(self, now_ms: float) -> dict:
        """STOPPED while run_enable = 0 (and who sent the STOP), PRESSED for a STOP command not yet acted on."""
        if self._stop is not None:
            node = self._stop["node"]
            return {"active": True, "phase": "STOPPED", "node": node,
                    "label": None if node is None else self.node_label(node),
                    "since_ms": round(now_ms - self._stop["since_ms"])}
        if self._press and now_ms - self._press["t_ms"] <= STOP_PRESS_MS:
            return {"active": True, "phase": "PRESSED", "node": self._press["node"],
                    "label": self.node_label(self._press["node"]), "since_ms": round(now_ms - self._press["t_ms"])}
        return {"active": False, "phase": None, "node": None, "label": None, "since_ms": None}

    def snapshot(self, now_ms: float) -> dict:
        self.tick(now_ms)
        poses = {}
        for m, p in self.poses.items():
            kind = self.vehicle_kind(m)
            vid = self.vehicle_id(kind) if kind else None
            poses[m] = {"mobile": m, "mode": p.mode, "x_mm": p.x_mm, "y_mm": p.y_mm,
                        "sigma_mm": p.sigma_mm, "validity": p.validity,
                        "age_ms": round(self.pose_age(p, now_ms)),
                        "status": self.pose_status(p, now_ms),
                        "kind": kind, "node": vid,
                        "label": self.node_label(vid) if vid and node_by_id(self.arena, vid) else (kind or m).upper(),
                        "map": self._map_position(p), "trail": self._trail(m, now_ms),
                        "zone": self._vehicle_zone(p, kind)}
        venue_nodes, positions, unlisted = self._venue_view(now_ms, poses)
        graph = build_graph(self.reports, positions.get, now_ms)
        z = self.zone
        hb_age = None if z.last_heartbeat_ms is None else round(now_ms - z.last_heartbeat_ms)
        zone = {"zone_id": z.zone_id, "state": z.state, "epoch": z.epoch, "holder": z.holder,
                "lease_id": z.lease_id, "queue": z.queue, "intrusion": z.intrusion,
                "lease_remaining_ms": None if z.lease_end_ms is None else max(0, round(z.lease_end_ms - now_ms)),
                "heartbeat_age_ms": hb_age,
                "coordinator": "LOST" if hb_age is None or hb_age > COORD_LOST_MS else "OK",
                "waiting": dict(z.waiting), "last_clearance": z.last_clearance,
                "run_enable": z.run_enable, "health": dict(z.health)}
        nodes = [{**n, "age_ms": round(now_ms - n["rx_ms"]),
                  "status": "OFFLINE" if now_ms - n["rx_ms"] > self.node_offline_ms else "ONLINE"}
                 for n in self.nodes.values()]
        links = [{**l, "age_ms": round(now_ms - l["rx_ms"]),
                  "status": "STALE" if now_ms - l["rx_ms"] > LINK_STALE_MS else "FRESH"}
                 for l in self.links.values()]
        return {"now_ms": now_ms, "provenance": self.provenance, "events": self.event_count,
                "poses": poses, "zone": zone, "nodes": nodes, "links": links,
                "venue_nodes": venue_nodes, "unlisted_nodes": unlisted, "graph": graph,
                "stop": self.stop_view(now_ms),
                "alerts": list(reversed(self.alerts))[:12],
                "log": [{**l, "age_ms": round(now_ms - l["t_ms"])} for l in self.log],
                "bridge_log": [{**l, "age_ms": round(now_ms - l["t_ms"])} for l in self.bridge_log]}


def _summary(typ, p):
    """One line for the event log; never empty, so an unrecognised frame still says what it was."""
    keys = ("mobile", "zone_id", "lease_id", "reason", "code", "basis", "detail", "queue_pos")
    text = " ".join(f"{k}={p[k]}" for k in keys if p.get(k) is not None)
    if text:
        return text
    if typ == "ingest.unknown":
        what = f"link={p['link']}" if p.get("link") else f"type=0x{p['type']:02x}" if isinstance(p.get("type"), int) else "unknown"
        return f"{what} len={p.get('len', '?')}"
    if typ == "ingest.invalid":
        return f"{p.get('reason', 'invalid')} len={p.get('len', '?')}"
    return ""
