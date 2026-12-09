"""Optional Rerun sink: mirrors the event stream into a Rerun recording.

Off by default and dependency-optional: `rerun-sdk` is imported only when the
sink is requested. Logging runs on its own thread behind a bounded queue, so a
slow or failing Rerun never blocks ingest; on the first error the sink logs once
and disables itself.

Everything sits under the `proximesh/` entity root on the wall-clock timeline
"time" (epoch seconds), so a recording opens beside a rover recording that uses
the same timeline name and lines up in time.
"""
from __future__ import annotations

import datetime as dt
import logging
import queue
import threading

from .config import ARENA
from .model import _summary

log = logging.getLogger(__name__)

ROOT = "proximesh"
TIMELINE = "time"
QUEUE_MAX = 10000
_QUIET = ("pose.est", "node.status", "zone.state", "link.neighbor")   # periodic: not text-logged
_VALIDITY_RGB = {"VALID": (60, 200, 90), "DEGRADED": (240, 190, 40),
                 "LOST": (220, 60, 60), "INVALID": (220, 60, 60)}


def load_rerun():
    try:
        import rerun
    except ImportError as exc:
        raise RuntimeError("Rerun recording needs the optional rerun-sdk package: "
                           "pip install -r dashboard/requirements-rerun.txt") from exc
    return rerun


def wall_seconds(event: dict) -> float:
    w = (event.get("time") or {}).get("host_rx_wall")
    if w:
        return dt.datetime.fromisoformat(w.replace("Z", "+00:00")).timestamp()
    return (event["time"]["host_rx_mono_ns"]) / 1e9


class EventMapper:
    """Maps one event envelope to Rerun calls on `rec` (pure apart from `rec`)."""

    def __init__(self, rr, rec):
        self.rr, self.rec = rr, rec
        self._nodes: set[str] = set()
        self._zone_state: str | None = None

    def static_arena(self):
        rr, rec = self.rr, self.rec
        rec.log(f"{ROOT}/world/anchors", rr.Points3D(
            [[a["x_mm"] / 1000, a["y_mm"] / 1000, 0.0] for a in ARENA["anchors"]],
            labels=[a["id"] for a in ARENA["anchors"]]), static=True)
        z = ARENA["zone"]
        rec.log(f"{ROOT}/world/zone", rr.Boxes3D(
            centers=[[(z["x_min_mm"] + z["x_max_mm"]) / 2000, (z["y_min_mm"] + z["y_max_mm"]) / 2000, 0.0]],
            half_sizes=[[(z["x_max_mm"] - z["x_min_mm"]) / 2000, (z["y_max_mm"] - z["y_min_mm"]) / 2000, 0.01]]),
            static=True)

    def log(self, event: dict) -> None:
        rr, rec = self.rr, self.rec
        rec.set_time(TIMELINE, timestamp=wall_seconds(event))
        typ, p = event["type"], event.get("payload") or {}
        handler = getattr(self, "_on_" + typ.replace(".", "_"), None)
        if handler:
            handler(event, p)
        if typ not in _QUIET:
            level = rr.TextLogLevel.WARN if typ == "alert" else rr.TextLogLevel.INFO
            rec.log(f"{ROOT}/log", rr.TextLog(f"{typ} {_summary(typ, p)}".strip(), level=level))

    def _on_node_status(self, e, p):
        rr, rec = self.rr, self.rec
        name = p.get("name") or str(p.get("node_id", (e.get("source") or {}).get("node_id")))
        base = f"{ROOT}/nodes/{name}"
        if name not in self._nodes:
            self._nodes.add(name)
            rec.log(f"{base}/info", rr.TextLog(f"node {name} role={p.get('role')} fw={p.get('fw_build')}"))
        rec.log(f"{base}/online", rr.Scalars(1.0))
        if p.get("battery_mv") is not None:
            rec.log(f"{base}/battery_mv", rr.Scalars(float(p["battery_mv"])))

    def _on_pose_est(self, e, p):
        rr, rec = self.rr, self.rec
        m = p["mobile"]
        base = f"{ROOT}/poses/{m}"
        validity = (e.get("quality") or {}).get("status", "INVALID")
        if p.get("x_mm") is not None and p.get("y_mm") is not None:
            rec.log(f"{ROOT}/world/mobiles/{m}", rr.Points3D(
                [[p["x_mm"] / 1000, p["y_mm"] / 1000, 0.0]], labels=[f"{m} {validity}"],
                colors=[_VALIDITY_RGB.get(validity, (150, 150, 150))], radii=[0.08]))
        elif p.get("x_mm") is not None:   # ROUTE_1D: x_mm is the along-route position
            rec.log(f"{base}/route_s_mm", rr.Scalars(float(p["x_mm"])))
        if p.get("sigma_mm") is not None:
            rec.log(f"{base}/sigma_mm", rr.Scalars(float(p["sigma_mm"])))

    def _on_link_neighbor(self, e, p):
        rr, rec = self.rr, self.rec
        base = f'{ROOT}/links/{p["a"]}-{p["b"]}'
        for k in ("rssi_dbm", "loss_pct"):
            if p.get(k) is not None:
                rec.log(f"{base}/{k}", rr.Scalars(float(p[k])))

    def _on_zone_state(self, e, p):
        rr, rec = self.rr, self.rec
        base = f"{ROOT}/zone"
        rec.log(f"{base}/queue_len", rr.Scalars(float(len(p.get("queue") or []))))
        if p.get("lease_remaining_ms") is not None:
            rec.log(f"{base}/lease_remaining_ms", rr.Scalars(float(p["lease_remaining_ms"])))
        if p["state"] != self._zone_state:
            self._zone_state = p["state"]
            rec.log(f"{base}/state", rr.TextLog(f"{p['state']} holder={p.get('holder')} epoch={p.get('epoch')}"))


class RerunSink:
    """Non-blocking front for EventMapper: `write(event)` only enqueues."""

    def __init__(self, rr, *, save=None, spawn=False, connect=None, app_id="proximesh"):
        self.rr, self.enabled, self.dropped = rr, True, 0
        self._q: queue.Queue = queue.Queue(QUEUE_MAX)
        self._rec = rr.RecordingStream(app_id)
        if save:
            self._rec.save(str(save))
        elif connect:
            self._rec.connect_grpc(connect)
        elif spawn:
            self._rec.spawn()
        self._mapper = EventMapper(rr, self._rec)
        self._thread = threading.Thread(target=self._run, name="rerun-sink", daemon=True)
        self._thread.start()

    def write(self, event: dict) -> None:
        if not self.enabled:
            return
        try:
            self._q.put_nowait(event)
        except queue.Full:
            self.dropped += 1

    def _run(self):
        try:
            self._mapper.static_arena()
            while True:
                ev = self._q.get()
                if ev is None:
                    return
                self._mapper.log(ev)
        except Exception:   # noqa: BLE001 - any Rerun failure must leave ingest untouched
            log.exception("Rerun logging failed; recording disabled, ingest continues")
            self.enabled = False

    def close(self) -> None:
        self.enabled = False
        try:
            self._q.put(None, timeout=1)
        except queue.Full:
            pass
        self._thread.join(timeout=5)
        try:
            self._rec.flush()
        except Exception:   # noqa: BLE001
            pass
