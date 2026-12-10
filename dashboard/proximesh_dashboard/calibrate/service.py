"""Calibrator service and routes (`/calibrate`, `/api/cal/*`).

Node survey (the "Nodes" tab) places fixed nodes on the map: the tag is held on a node, ranging blocks give fixes
from the calibrated anchors, and the averaged position is saved into the venue file (`--arena`).

Anchor calibration reuses `proximesh_ros.calibrate` (the fit, limits, config output) and `proximesh_ros.qorvo`
unchanged; this module only adds the live tag reader, the capture steps and the HTTP surface. Serial ports are
opened only on an explicit connect request, and every action that writes (connect, load or save files, car
commands) needs the PIN.
"""
from __future__ import annotations

import asyncio
import json
import math
import sys
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from .. import config as venue
from ..commands import PinGate
from . import car as carmod
from . import survey as sv

_ROS = Path(__file__).resolve().parents[3] / "platform" / "ros2" / "proximesh_ros"
if str(_ROS) not in sys.path:
    sys.path.insert(0, str(_ROS))
from proximesh_ros import calibrate as pcal  # noqa: E402
from proximesh_ros.qorvo import QorvoStream  # noqa: E402,F401  (parser used by TagReader)

PAGE = Path(__file__).resolve().parent / "page.html"
EXAMPLE_CFG = _ROS / "config" / "ugv_uwb.example.json"
LIVE_WINDOW_S = 2.0
MIN_SECS, MAX_SECS = 0.2, 30.0
SURVEY_SECS = 5.0
DEFAULT_CFG = {"frame_id": 1, "tag_z_m": 0.3, "anchors": [
    {"mac": "0x0001", "x": 0.0, "y": 0.0, "z": 1.0}, {"mac": "0x0002", "x": 4.0, "y": 0.0, "z": 1.0},
    {"mac": "0x0003", "x": 2.0, "y": 3.0, "z": 1.0}]}
DEFAULT_POINTS = [{"name": "P1", "x": 0.5, "y": 0.5}, {"name": "P2", "x": 3.5, "y": 0.5},
                  {"name": "P3", "x": 3.5, "y": 2.5}, {"name": "P4", "x": 0.5, "y": 2.5},
                  {"name": "P5", "x": 2.0, "y": 1.5}]


def default_opener(port: str, baud: int, timeout: float):
    import serial   # pyserial; imported here so nothing opens at startup
    return serial.Serial(port, baud, timeout=timeout)


def list_ports() -> list[dict]:
    try:
        from serial.tools import list_ports as lp
        return [{"device": p.device, "description": p.description or ""} for p in sorted(lp.comports())]
    except Exception:
        return []


def _mac(v) -> int:
    return int(v, 0) if isinstance(v, str) else int(v)


def _num(v):
    return None if v is None or (isinstance(v, float) and not math.isfinite(v)) else v


def check_config(cfg) -> dict:
    if not isinstance(cfg, dict) or not isinstance(cfg.get("anchors"), list) or not cfg["anchors"]:
        raise ValueError("config needs a non-empty \"anchors\" list")
    for a in cfg["anchors"]:
        if not isinstance(a, dict) or "mac" not in a or "z" not in a:
            raise ValueError("every anchor needs \"mac\" and \"z\"")
        try:
            _mac(a["mac"])
            float(a["z"])
        except (TypeError, ValueError):
            raise ValueError(f"anchor {a.get('mac')!r}: bad mac or z") from None
    float(cfg.get("tag_z_m", 0.0))
    return cfg


def check_points(points) -> list[dict]:
    if not isinstance(points, list) or not points:
        raise ValueError("points must be a non-empty list")
    names, out = set(), []
    for p in points:
        try:
            name, x, y = str(p["name"]).strip(), float(p["x"]), float(p["y"])
        except (TypeError, KeyError, ValueError):
            raise ValueError("every point needs name, x and y") from None
        if not name or name in names or not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"point name {name!r} is empty or repeated, or its position is not finite")
        names.add(name)
        out.append({"name": name, "x": x, "y": y})
    return out


class Body(BaseModel):
    pin: Any = None
    port: Any = None
    config: Any = None
    points: Any = None
    capture: Any = None
    path: Any = None
    capture_path: Any = None
    config_path: Any = None
    points_path: Any = None
    point: Any = None
    secs: Any = None
    cmd: Any = None
    arg: Any = None
    force: Any = None
    node: Any = None


class Calibrator:
    def __init__(self, pin: str | None = None, tag_port: str | None = None, car_port: str | None = None,
                 opener=default_opener, exclude=(), config_path: str | None = None,
                 settle_s: float = pcal.SETTLE_S, enabled: bool = True):
        self.gate = PinGate(pin, fail_delay_s=0.5)
        self.tag_port, self.car_port, self.opener = tag_port, car_port, opener
        self.exclude = {str(p).lower() for p in exclude if p}
        self.settle_s, self.enabled = settle_s, enabled
        self.cfg = None
        self.points = [dict(p) for p in DEFAULT_POINTS]
        self.capture: dict[str, dict[int, float]] = {}
        self.counts: dict[str, dict[int, int]] = {}
        self.fits: list = []
        self.result: dict | None = None     # last solved config, ready to save
        self.solve_info: dict | None = None
        self.capturing: dict | None = None
        self.survey_caps: dict[int, dict] = {}      # node id -> latest survey capture
        self.surveying: dict | None = None
        self.tag = None     # {"port", "ser", "reader", "stop", "thread", "error"}
        self.car: carmod.CarLink | None = None
        self._lock = threading.Lock()
        path = config_path or (EXAMPLE_CFG if EXAMPLE_CFG.exists() else None)
        try:
            self.cfg = check_config(json.loads(Path(path).read_text(encoding="utf-8"))) if path else DEFAULT_CFG
        except (OSError, ValueError):
            self.cfg = json.loads(json.dumps(DEFAULT_CFG))

    # ---- guards ----
    def _pin(self, body: Body):
        if not self.gate.configured:
            raise HTTPException(403, "calibrator writes are off: no PIN configured (--pin or PROXIMESH_PIN)")
        if not self.gate.ok(body.pin):
            raise HTTPException(403, "wrong PIN")

    async def _pin_async(self, body: Body):
        try:
            self._pin(body)
        except HTTPException:
            if self.gate.configured:
                await asyncio.sleep(self.gate.fail_delay_s)
            raise

    def _port(self, body: Body, default: str | None) -> str:
        port = str(body.port or default or "").strip()
        if not port:
            raise HTTPException(400, "choose a serial port")
        if port.lower() in self.exclude:
            raise HTTPException(400, f"{port} is the bridge's port")
        if (self.tag and self.tag["port"].lower() == port.lower()) or \
                (self.car and self.car.port.lower() == port.lower()):
            raise HTTPException(400, f"{port} is already open")
        return port

    # ---- tag ----
    def connect_tag(self, port: str) -> None:
        if self.tag:
            raise HTTPException(400, "the tag is already connected")
        try:
            ser = self.opener(port, 115200, 0.05)
        except Exception as e:
            raise HTTPException(400, f"cannot open {port}: {e}") from None
        period = float(self.cfg.get("block_period_ms", 200)) / 1000.0
        rd = pcal.TagReader(ser, period)
        stop = threading.Event()
        tag = {"port": port, "ser": ser, "reader": rd, "stop": stop, "error": ""}

        def run():
            while not stop.is_set():
                try:
                    rd.poll()
                except Exception as e:   # unplugged
                    tag["error"] = str(e)
                    return

        tag["thread"] = threading.Thread(target=run, daemon=True)
        tag["thread"].start()
        self.tag = tag

    def disconnect_tag(self) -> None:
        t, self.tag = self.tag, None
        if t:
            t["stop"].set()
            t["thread"].join(timeout=1.0)
            try:
                t["ser"].close()
            except Exception:
                pass

    def live(self) -> dict:
        """Latest range per responder in the last two seconds (mm), with how many blocks it appeared in."""
        out = {}
        t = self.tag
        if not t:
            return out
        rd = t["reader"]
        now = rd.clock()
        with rd._lock:
            blocks = [(ts, recs) for ts, recs in rd.blocks if now - ts <= LIVE_WINDOW_S]
        for ts, recs in blocks:
            for r in recs:
                e = out.setdefault(f"0x{r.peer:04x}", {"mm": None, "n": 0, "ok": 0})
                e["n"] += 1
                if r.ok:
                    e["mm"], e["ok"] = r.range_mm, e["ok"] + 1
        return out

    async def do_capture(self, name: str, secs: float) -> dict:
        t = self.tag
        if not t:
            raise HTTPException(400, "connect the tag first")
        if self.capturing:
            raise HTTPException(409, "a capture is already running")
        pt = next((p for p in self.points if p["name"] == name), None)
        if pt is None:
            raise HTTPException(400, f"no point named {name!r}")
        secs = min(max(float(secs), MIN_SECS), MAX_SECS)
        rd = t["reader"]
        t0 = rd.clock()
        self.capturing = {"point": name, "secs": secs, "settle_s": self.settle_s, "t0": time.time()}
        try:
            await asyncio.sleep(self.settle_s + secs + 0.1)
        finally:
            self.capturing = None
        samples = rd.window(t0 + self.settle_s, t0 + self.settle_s + secs)
        med = pcal.medians(samples)
        self.capture[name] = med
        self.counts[name] = {m: len(v) for m, v in samples.items()}
        self.fits, self.result, self.solve_info = [], None, None
        return {"point": name, "medians": {f"0x{m:04x}": r for m, r in sorted(med.items())},
                "counts": {f"0x{m:04x}": n for m, n in sorted(self.counts[name].items())},
                "tag_error": t["error"]}

    # ---- node survey ----
    def survey_anchors(self) -> tuple[list[dict], str, float]:
        """Anchors for the fixes: the solved fit when every anchor passed, else the loaded config (metres)."""
        solved = self.result is not None and self.solve_info is not None and self.solve_info["all_ok"]
        cfg = self.result if solved else self.cfg
        anchors = []
        for a in cfg["anchors"]:
            try:
                anchors.append({"mac": _mac(a["mac"]), "x": float(a.get("x", math.nan)), "y": float(a.get("y", math.nan)),
                                "z": float(a["z"]), "bias": float(a.get("bias", 0.0))})
            except (TypeError, ValueError):
                continue
        return anchors, "solved fit" if solved else "loaded config", float(cfg.get("tag_z_m", 0.0))

    @staticmethod
    def survey_nodes() -> list[dict]:
        return [dict(n) for n in venue.ARENA.get("nodes") or [] if n["role"] not in venue.VEHICLE_ROLES]

    def live_fix(self) -> dict | None:
        """The fix from the newest ranging block of the last two seconds, to help place the tag."""
        t = self.tag
        if not t:
            return None
        rd = t["reader"]
        now = rd.clock()
        with rd._lock:
            last = rd.blocks[-1] if rd.blocks else None
        if not last or now - last[0] > LIVE_WINDOW_S:
            return None
        anchors, _src, tag_z = self.survey_anchors()
        fixes, _ = sv.fixes_from_blocks([last], anchors, tag_z)
        return {"x_mm": round(fixes[0][0] * 1000), "y_mm": round(fixes[0][1] * 1000)} if fixes else None

    def survey_state(self) -> dict:
        anchors, src, _ = self.survey_anchors()
        path = venue.arena_path()
        return {"nodes": self.survey_nodes(), "captures": {str(k): v for k, v in self.survey_caps.items()},
                "venue_file": Path(path).name if path else None, "anchors_source": src,
                "anchors": [{"mac": f"0x{a['mac']:04x}", "x_mm": a["x"] * 1000, "y_mm": a["y"] * 1000}
                            for a in anchors if math.isfinite(a["x"]) and math.isfinite(a["y"])],
                "capturing": self.surveying, "live_fix": self.live_fix(), "default_secs": SURVEY_SECS,
                "limits": {"min_fixes": sv.MIN_FIXES, "max_spread_mm": sv.MAX_SPREAD_M * 1000},
                "venue": {"width_mm": venue.ARENA.get("width_mm"), "height_mm": venue.ARENA.get("height_mm"),
                          "anchors": venue.ARENA.get("anchors"), "route": (venue.ARENA.get("route") or {}).get("points")}}

    def _survey_node(self, node) -> dict:
        try:
            nid = int(node)
        except (TypeError, ValueError):
            raise HTTPException(400, "choose a node") from None
        n = next((n for n in self.survey_nodes() if n["id"] == nid), None)
        if n is None:
            raise HTTPException(400, f"node {nid} is not a fixed node in the venue file")
        return n

    async def do_survey_capture(self, node, secs: float) -> dict:
        t = self.tag
        if not t:
            raise HTTPException(400, "connect the tag first")
        if self.capturing or self.surveying:
            raise HTTPException(409, "a capture is already running")
        n = self._survey_node(node)
        anchors, src, tag_z = self.survey_anchors()
        if sum(1 for a in anchors if math.isfinite(a["x"]) and math.isfinite(a["y"])) < sv.MIN_ANCHORS:
            raise HTTPException(400, f"need at least {sv.MIN_ANCHORS} anchors with x and y: load the calibrated config")
        secs = min(max(float(secs), MIN_SECS), MAX_SECS)
        rd = t["reader"]
        t0 = rd.clock()
        self.surveying = {"node": n["id"], "secs": secs, "settle_s": self.settle_s, "t0": time.time()}
        try:
            await asyncio.sleep(self.settle_s + secs + 0.1)
        finally:
            self.surveying = None
        lo, hi = t0 + self.settle_s, t0 + self.settle_s + secs
        with rd._lock:
            blocks = [(ts, recs) for ts, recs in rd.blocks if lo <= ts < hi]
        fixes, dropped = sv.fixes_from_blocks(blocks, anchors, tag_z)
        cap = sv.summarize(fixes, len(blocks))
        cap.update({"node": n["id"], "label": n["label"], "secs": secs, "dropped": dropped,
                    "anchors_source": src, "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "saved": False,
                    "tag_error": t["error"]})
        self.survey_caps[n["id"]] = cap
        return cap

    def save_survey(self, node, force: bool) -> dict:
        n = self._survey_node(node)
        cap = self.survey_caps.get(n["id"])
        if cap is None or cap["x_mm"] is None:
            raise HTTPException(400, "capture this node first")
        if not cap["ok"] and not force:
            raise HTTPException(409, f"{cap['reason']}; repeat the capture, or save with force")
        try:
            saved = venue.save_node_position(n["id"], cap["x_mm"], cap["y_mm"])
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        except OSError as e:
            raise HTTPException(400, f"cannot write the venue file: {e}") from None
        cap["saved"] = True
        return {"ok": True, "node": saved, "venue_file": Path(venue.arena_path()).name}

    # ---- solve ----
    def solve(self) -> dict:
        pts = [p for p in self.points if p["name"] in self.capture]
        if len(pts) < pcal.MIN_POINTS:
            raise HTTPException(400, f"need at least {pcal.MIN_POINTS} captured points, have {len(pts)}")
        try:
            pcal.check_points([(p["x"], p["y"]) for p in pts])
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        fits = pcal.calibrate(self.cfg, pts, self.capture)
        self.fits = fits
        self.result = pcal.apply(self.cfg, fits, pts)
        anchors = []
        for f in fits:
            fitted = math.isfinite(f.x)
            sd = [_num(s) for s in f.sd]
            anchors.append({
                "mac": f"0x{f.mac:04x}", "x": _num(f.x) if fitted else None, "y": _num(f.y) if fitted else None,
                "z": f.z, "bias": _num(f.bias) if fitted else None, "rms": _num(f.rms) if fitted else None,
                "sd": sd, "residuals": {k: _num(v) for k, v in f.residuals.items()}, "ok": f.ok, "reason": f.reason,
                "rms_ok": fitted and f.rms <= pcal.MAX_RMS_M,
                "sd_ok": fitted and max(f.sd[0], f.sd[1]) <= pcal.MAX_SD_M})
        self.solve_info = {"anchors": anchors, "all_ok": all(f.ok for f in fits),
                           "limits": {"rms_m": pcal.MAX_RMS_M, "sd_m": pcal.MAX_SD_M}, "points": pts}
        return self.solve_info

    def capture_file(self) -> dict:
        return {"points": [p for p in self.points if p["name"] in self.capture],
                "tag_z_m": self.cfg.get("tag_z_m"),
                "medians": {k: {f"0x{m:04x}": r for m, r in v.items()} for k, v in self.capture.items()}}

    def load_capture(self, cap: dict) -> None:
        try:
            points = check_points(cap["points"])
            med = {k: {int(m, 0): float(r) for m, r in v.items()} for k, v in cap["medians"].items()}
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise HTTPException(400, f"not a capture file: {e}") from None
        self.points, self.capture, self.counts = points, med, {}
        self.fits, self.result, self.solve_info = [], None, None

    def state(self) -> dict:
        t = self.tag
        return {
            "enabled": self.enabled, "pin_configured": self.gate.configured,
            "limits": {"rms_m": pcal.MAX_RMS_M, "sd_m": pcal.MAX_SD_M, "min_points": pcal.MIN_POINTS},
            "defaults": {"tag_port": self.tag_port, "car_port": self.car_port, "secs": 4.0},
            "config": self.cfg, "points": self.points,
            "captured": {k: {f"0x{m:04x}": r for m, r in sorted(v.items())} for k, v in self.capture.items()},
            "counts": {k: {f"0x{m:04x}": n for m, n in sorted(v.items())} for k, v in self.counts.items()},
            "capturing": self.capturing, "solve": self.solve_info,
            "tag": {"connected": bool(t), "port": t["port"] if t else None, "error": t["error"] if t else "",
                    "ranges": self.live(), "settle_s": self.settle_s},
            "car": self.car_state(), "survey": self.survey_state()}

    # ---- car ----
    def car_state(self, last: int = 200) -> dict:
        c = self.car
        if not c:
            return {"connected": False, "port": None, "lines": [], "parsed": {}, "error": ""}
        return {"connected": True, "port": c.port, "lines": c.view(last), "parsed": carmod.parse(c.text()),
                "error": c.error}

    def connect_car(self, port: str) -> None:
        if self.car:
            raise HTTPException(400, "the car is already connected")
        try:
            ser = self.opener(port, 115200, 0.1)
        except Exception as e:
            raise HTTPException(400, f"cannot open {port}: {e}") from None
        self.car = carmod.CarLink(ser, port)

    def disconnect_car(self) -> None:
        c, self.car = self.car, None
        if c:
            c.close()

    def close(self) -> None:
        self.disconnect_tag()
        self.disconnect_car()

    # ---- routes ----
    def router(self) -> APIRouter:
        r = APIRouter()
        me = self

        @r.get("/calibrate")
        def page():
            return FileResponse(PAGE)

        # tokens.css, fonts.css and /assets are served by the app (app.py), shared with the main page

        @r.get("/api/cal/state")
        def state():
            return me.state()

        @r.get("/api/cal/ports")
        def ports():
            return {"ports": list_ports(), "exclude": sorted(me.exclude)}

        def guard():
            if not me.enabled:
                raise HTTPException(503, "calibrators are off in mock or replay mode")

        @r.post("/api/cal/tag/connect")
        async def tag_connect(b: Body):
            guard()
            await me._pin_async(b)
            me.connect_tag(me._port(b, me.tag_port))
            return me.state()["tag"]

        @r.post("/api/cal/tag/disconnect")
        def tag_disconnect():
            me.disconnect_tag()
            return {"ok": True}

        @r.post("/api/cal/setup")
        def setup(b: Body):
            try:
                if b.config is not None:
                    me.cfg = check_config(b.config)
                if b.points is not None:
                    me.points = check_points(b.points)
                    me.capture = {k: v for k, v in me.capture.items() if k in {p["name"] for p in me.points}}
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
            me.fits, me.result, me.solve_info = [], None, None
            return me.state()

        @r.post("/api/cal/load")
        async def load(b: Body):
            await me._pin_async(b)
            try:
                if b.config_path:
                    me.cfg = check_config(json.loads(Path(b.config_path).read_text(encoding="utf-8")))
                if b.points_path:
                    me.points = check_points(json.loads(Path(b.points_path).read_text(encoding="utf-8"))["points"])
                if b.path:
                    me.load_capture(json.loads(Path(b.path).read_text(encoding="utf-8")))
            except (OSError, ValueError, KeyError, TypeError) as e:
                raise HTTPException(400, f"cannot load: {e}") from None
            me.fits, me.result, me.solve_info = [], None, None
            return me.state()

        @r.post("/api/cal/refit")
        def refit(b: Body):
            """Loads a capture (the saved `--capture` format) given inline and solves, without the tag."""
            if b.capture is not None:
                me.load_capture(b.capture)
            return me.solve()

        @r.post("/api/cal/capture")
        async def capture(b: Body):
            guard()
            try:
                secs = float(b.secs if b.secs is not None else 4.0)
            except (TypeError, ValueError):
                raise HTTPException(400, "secs must be a number") from None
            return await me.do_capture(str(b.point), secs)

        @r.post("/api/cal/capture/clear")
        def capture_clear(b: Body):
            if b.point:
                me.capture.pop(str(b.point), None)
                me.counts.pop(str(b.point), None)
            else:
                me.capture.clear()
                me.counts.clear()
            me.fits, me.result, me.solve_info = [], None, None
            return {"ok": True}

        @r.post("/api/cal/solve")
        def solve():
            return me.solve()

        @r.post("/api/cal/save")
        async def save(b: Body):
            await me._pin_async(b)
            if me.result is None:
                raise HTTPException(400, "solve first")
            if not me.solve_info["all_ok"] and not b.force:
                raise HTTPException(409, "an anchor was rejected: fix the points and repeat, or save with force")
            path = Path(str(b.path or ""))
            if path.suffix.lower() != ".json" or not path.parent.is_dir():
                raise HTTPException(400, "path must be a .json file in an existing folder")
            try:
                path.write_text(json.dumps(me.result, indent=2) + "\n", encoding="utf-8")
                if b.capture_path:
                    Path(str(b.capture_path)).write_text(json.dumps(me.capture_file(), indent=2) + "\n",
                                                         encoding="utf-8")
            except OSError as e:
                raise HTTPException(400, f"cannot write: {e}") from None
            return {"ok": True, "path": str(path), "config": me.result}

        @r.get("/api/cal/download")
        def download():
            if me.result is None:
                raise HTTPException(404, "nothing solved yet")
            return Response(json.dumps(me.result, indent=2) + "\n", media_type="application/json",
                            headers={"Content-Disposition": 'attachment; filename="ugv_uwb.json"'})

        @r.get("/api/cal/capture.json")
        def capture_download():
            return Response(json.dumps(me.capture_file(), indent=2) + "\n", media_type="application/json",
                            headers={"Content-Disposition": 'attachment; filename="capture.json"'})

        @r.post("/api/cal/survey/capture")
        async def survey_capture(b: Body):
            guard()
            try:
                secs = float(b.secs if b.secs is not None else SURVEY_SECS)
            except (TypeError, ValueError):
                raise HTTPException(400, "secs must be a number") from None
            return await me.do_survey_capture(b.node, secs)

        @r.post("/api/cal/survey/save")
        async def survey_save(b: Body):
            guard()
            await me._pin_async(b)
            return me.save_survey(b.node, bool(b.force))

        @r.post("/api/cal/survey/clear")
        def survey_clear(b: Body):
            if b.node is None:
                me.survey_caps.clear()
            else:
                me.survey_caps.pop(me._survey_node(b.node)["id"], None)
            return {"ok": True}

        @r.post("/api/cal/car/connect")
        async def car_connect(b: Body):
            guard()
            await me._pin_async(b)
            me.connect_car(me._port(b, me.car_port))
            return me.car_state()

        @r.post("/api/cal/car/disconnect")
        def car_disconnect():
            me.disconnect_car()
            return {"ok": True}

        @r.post("/api/cal/car/cmd")
        async def car_cmd(b: Body):
            guard()
            await me._pin_async(b)
            if not me.car:
                raise HTTPException(400, "connect the car first")
            try:
                line = carmod.command_line(b.cmd, b.arg)
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
            try:
                me.car.send(line)
            except Exception as e:
                raise HTTPException(503, f"write failed: {e}") from None
            return {"ok": True, "sent": line}

        return r
