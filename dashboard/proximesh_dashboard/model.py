"""Pure state model: nodes, positions with validity and age, zone view, alerts.

No I/O and no clock of its own: every call takes the host monotonic time in
milliseconds, so behaviour is deterministic and unit-testable. Input is the
`proximesh.event/1` envelope (see IF-EVENT-EVIDENCE); unknown fields are ignored.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

# Display thresholds (proposals; freeze before demonstration).
POSE_STALE_MS = 1000      # a position older than this is never shown as current
NODE_OFFLINE_MS = 3000    # no status for this long marks a node OFFLINE
LINK_STALE_MS = 3000
COORD_LOST_MS = 2000      # no ZONE_STATUS heartbeat for this long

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


class DashboardState:
    def __init__(self, pose_stale_ms=POSE_STALE_MS, node_offline_ms=NODE_OFFLINE_MS):
        self.pose_stale_ms = pose_stale_ms
        self.node_offline_ms = node_offline_ms
        self.nodes: dict[str, dict] = {}
        self.poses: dict[str, Pose] = {}
        self.links: dict[str, dict] = {}
        self.zone = Zone()
        self.alerts: list[dict] = []
        self.log: deque = deque(maxlen=40)
        self.provenance: dict = {"origin": None, "replay": None}
        self.event_count = 0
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
        handler = getattr(self, "_on_" + typ.replace(".", "_"), None)
        if handler:
            handler(event, p, t)
        self._log(t, typ, p)

    def _log(self, t, typ, p):
        if typ in ("pose.est", "node.status", "zone.state", "link.neighbor"):
            return  # periodic traffic stays out of the event log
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
        oid = self._stale_open.pop(p["mobile"], None)
        if oid is not None:
            self._close(oid, t)

    def _on_link_neighbor(self, e, p, t):
        key = f'{p["a"]}-{p["b"]}'
        self.links[key] = {"a": p["a"], "b": p["b"], "rssi_dbm": p.get("rssi_dbm"),
                           "loss_pct": p.get("loss_pct"), "rx_ms": t}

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
        if z.state == "FREE":
            z.waiting.clear()

    def _on_zone_grant(self, e, p, t):
        self.zone.waiting.pop(p.get("mobile"), None)

    def _on_zone_deny(self, e, p, t):
        self.zone.waiting[p.get("mobile")] = p.get("reason", "WAIT")

    def _on_zone_clearance(self, e, p, t):
        self.zone.last_clearance = {"basis": p.get("basis"), "lease_id": p.get("lease_id"), "rx_ms": t}

    def _on_alert(self, e, p, t):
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

    def snapshot(self, now_ms: float) -> dict:
        self.tick(now_ms)
        poses = {}
        for m, p in self.poses.items():
            poses[m] = {"mobile": m, "mode": p.mode, "x_mm": p.x_mm, "y_mm": p.y_mm,
                        "sigma_mm": p.sigma_mm, "validity": p.validity,
                        "age_ms": round(self.pose_age(p, now_ms)),
                        "status": self.pose_status(p, now_ms)}
        z = self.zone
        hb_age = None if z.last_heartbeat_ms is None else round(now_ms - z.last_heartbeat_ms)
        zone = {"zone_id": z.zone_id, "state": z.state, "epoch": z.epoch, "holder": z.holder,
                "lease_id": z.lease_id, "queue": z.queue, "intrusion": z.intrusion,
                "lease_remaining_ms": None if z.lease_end_ms is None else max(0, round(z.lease_end_ms - now_ms)),
                "heartbeat_age_ms": hb_age,
                "coordinator": "LOST" if hb_age is None or hb_age > COORD_LOST_MS else "OK",
                "waiting": dict(z.waiting), "last_clearance": z.last_clearance}
        nodes = [{**n, "age_ms": round(now_ms - n["rx_ms"]),
                  "status": "OFFLINE" if now_ms - n["rx_ms"] > self.node_offline_ms else "ONLINE"}
                 for n in self.nodes.values()]
        links = [{**l, "age_ms": round(now_ms - l["rx_ms"]),
                  "status": "STALE" if now_ms - l["rx_ms"] > LINK_STALE_MS else "FRESH"}
                 for l in self.links.values()]
        return {"now_ms": now_ms, "provenance": self.provenance, "events": self.event_count,
                "poses": poses, "zone": zone, "nodes": nodes, "links": links,
                "alerts": list(reversed(self.alerts))[:12],
                "log": [{**l, "age_ms": round(now_ms - l["t_ms"])} for l in self.log]}


def _summary(typ, p):
    keys = ("mobile", "zone_id", "lease_id", "reason", "code", "basis", "detail", "queue_pos")
    return " ".join(f"{k}={p[k]}" for k in keys if p.get(k) is not None)
