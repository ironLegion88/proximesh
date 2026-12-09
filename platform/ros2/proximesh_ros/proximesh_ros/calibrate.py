"""Anchor calibration in place for the UGV node, with the anchors where they stand for the demo.

The tag is held still for a few seconds at each of several marked points of the zone frame (the
marks that define the frame anyway, such as the zone corners, plus a few around them). For each
anchor, the median range at every point gives one equation

    range = |P - A| + bias,    P = (px, py, tag_z), A = (x, y, z) with the anchor height z given,

and x, y and bias are fitted by Levenberg-Marquardt from a grid start, with a weak prior
bias ~ N(0, 1 m). Needs at least 4 points that are not on one line; 6 to 8 spread over and
around the area work better. Heights come from the config; its x and y are not used.

    python -m proximesh_ros.calibrate --tag /dev/ttyACM0 --config ugv_uwb.json --points points.json \\
        --out ugv_uwb.json [--secs 4] [--capture capture.json]
    python -m proximesh_ros.calibrate --from-capture capture.json --config ugv_uwb.json --out ugv_uwb.json

points.json: {"points": [{"name": "P1", "x": 2.6, "y": 1.1}, ...]}, metres, zone frame.
The output is the input config with each anchor's x, y and bias replaced and a "calibration"
record (points, per-anchor RMS and residuals) added; the node ignores the record.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .qorvo import QorvoStream

SIGMA_R = 0.10
SIGMA_BIAS = 1.0  # weak: points spread in 2-D make the bias observable; it only steadies poor layouts
MAX_RMS_M = 0.15
MAX_SD_M = 0.20
MIN_RANGES_PER_POINT = 5
SETTLE_S = 1.0  # after Enter: hands off the tag
MIN_POINTS = 4
MIN_SPREAD_M = 0.30  # points must spread at least this far off their best-fit line (1 sigma)


@dataclass
class AnchorFit:
    mac: int
    x: float
    y: float
    z: float
    bias: float
    rms: float
    sd: Tuple[float, float, float]
    residuals: Dict[str, float] = field(default_factory=dict)
    ok: bool = False
    reason: str = ""


def _solve3(m: List[List[float]], v: List[float]) -> Optional[List[float]]:
    a = [row[:] + [v[i]] for i, row in enumerate(m)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-15:
            return None
        a[col], a[piv] = a[piv], a[col]
        for r in range(3):
            if r != col:
                f = a[r][col] / a[col][col]
                for j in range(col, 4):
                    a[r][j] -= f * a[col][j]
    return [a[i][3] / a[i][i] for i in range(3)]


def check_points(pts: Sequence[Tuple[float, float]]) -> None:
    """Raises ValueError unless there are enough points and they are not (close to) one line."""
    if len(pts) < MIN_POINTS:
        raise ValueError(f"need at least {MIN_POINTS} points, got {len(pts)}")
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts) / len(pts)
    syy = sum((p[1] - my) ** 2 for p in pts) / len(pts)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts) / len(pts)
    small = (sxx + syy) / 2 - math.sqrt(((sxx - syy) / 2) ** 2 + sxy ** 2)  # smaller eigenvalue
    if small < MIN_SPREAD_M ** 2:
        raise ValueError(f"the points are close to one line (spread {math.sqrt(max(small, 0)):.2f} m off it); "
                         f"add points at least {MIN_SPREAD_M} m to each side")


def fit_anchor(pts: Sequence[Tuple[float, float]], ranges: Sequence[float], z: float, tag_z: float,
               sigma_r: float = SIGMA_R, sigma_bias: float = SIGMA_BIAS) -> Tuple[float, float, float, float, tuple]:
    """(x, y, bias, rms, (sd_x, sd_y, sd_bias)) for one anchor from ranges in metres at points (x, y)."""
    dz2 = (z - tag_z) ** 2
    w, wb = 1.0 / sigma_r ** 2, 1.0 / sigma_bias ** 2

    def model(p):
        rows, e2, cost = [], 0.0, 0.0
        for (px, py), r in zip(pts, ranges):
            dx, dy = p[0] - px, p[1] - py
            h = math.sqrt(dx * dx + dy * dy + dz2)
            e = h + p[2] - r
            rows.append(((dx / h if h > 1e-9 else 0.0), (dy / h if h > 1e-9 else 0.0), 1.0, e))
            e2 += e * e
        cost = w * e2 + wb * p[2] ** 2
        return rows, e2, cost

    def normal(p, rows):
        a = [[0.0] * 3 for _ in range(3)]
        v = [0.0, 0.0, 0.0]
        for g0, g1, g2, e in rows:
            g = (g0, g1, g2)
            for i in range(3):
                v[i] += w * g[i] * e
                for j in range(3):
                    a[i][j] += w * g[i] * g[j]
        a[2][2] += wb
        v[2] += wb * p[2]
        return a, v

    # grid start over the points' box +-6 m; best bias in closed form for each (x, y)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    best, p = math.inf, [0.0, 0.0, 0.0]
    gx = min(xs) - 6.0
    while gx <= max(xs) + 6.0 + 1e-9:
        gy = min(ys) - 6.0
        while gy <= max(ys) + 6.0 + 1e-9:
            d = [r - math.sqrt((gx - px) ** 2 + (gy - py) ** 2 + dz2) for (px, py), r in zip(pts, ranges)]
            b = w * sum(d) / (w * len(d) + wb)
            cost = w * sum((di - b) ** 2 for di in d) + wb * b * b
            if cost < best:
                best, p = cost, [gx, gy, b]
            gy += 0.5
        gx += 0.5

    lam = 1e-3
    rows, e2, cost = model(p)
    a, v = normal(p, rows)
    for _ in range(100):
        m = [[a[i][j] + (lam * a[i][i] + 1e-9 if i == j else 0.0) for j in range(3)] for i in range(3)]
        step = _solve3(m, [-vi for vi in v])
        if step is None:
            break
        q = [p[i] + step[i] for i in range(3)]
        rows2, e22, cost2 = model(q)
        if cost2 <= cost:
            rel = (cost - cost2) / max(cost, 1e-12)
            p, rows, e2, cost = q, rows2, e22, cost2
            a, v = normal(p, rows)
            lam = max(lam * 0.3, 1e-9)
            if sum(abs(s) for s in step) < 1e-7 or rel < 1e-12:
                break
        else:
            lam *= 10.0
            if lam > 1e9:
                break
    n = len(ranges)
    rms = math.sqrt(e2 / max(n - 3, 1))
    sr = max(rms, sigma_r / 5)
    scale = sr * sr / (sigma_r * sigma_r)
    sd = []
    for i in range(3):
        unit = [1.0 if j == i else 0.0 for j in range(3)]
        col = _solve3([row[:] for row in a], unit)
        sd.append(math.sqrt(abs(col[i]) * scale) if col else math.inf)
    return p[0], p[1], p[2], rms, tuple(sd)


class TagReader:
    """Reads the tag and keeps each ranging block with its arrival time. The tag holds output while no one reads
    and then drains it for seconds at many blocks per second; as in UwbPipeline, blocks that complete together or
    arrive less than half a ranging interval after the previous one are held output and are dropped, and so is
    the first block. Run it in a thread (start()) so the tag is drained while the operator moves it."""

    def __init__(self, ser, block_period_s: float = 0.2, clock: Callable[[], float] = time.monotonic):
        self.ser, self.period, self.clock = ser, block_period_s, clock
        self.stream = QorvoStream()
        self.blocks: List[Tuple[float, List]] = []  # (arrival time, records of one block)
        self.backlog_blocks = 0
        self._last: Optional[float] = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def poll(self) -> None:
        data = self.ser.read(max(1, getattr(self.ser, "in_waiting", 0) or 1))
        if not data:
            return
        recs = self.stream.feed(data.decode("utf-8", "replace"))
        if not recs:
            return
        now = self.clock()
        groups: List[List] = []
        for r in recs:
            if groups and groups[-1][0].block == r.block:
                groups[-1].append(r)
            else:
                groups.append([r])
        self.backlog_blocks += len(groups) - 1  # completed together: only the newest can be current
        fast = self._last is None or now - self._last < self.period / 2
        self._last = now
        if fast:
            self.backlog_blocks += 1
            return
        with self._lock:
            self.blocks.append((now, groups[-1]))

    def window(self, t0: float, t1: float) -> Dict[int, List[int]]:
        """Successful ranges (mm) per responder from blocks that arrived in [t0, t1)."""
        out: Dict[int, List[int]] = {}
        with self._lock:
            for t, recs in self.blocks:
                if t0 <= t < t1:
                    for r in recs:
                        if r.ok and r.range_mm:
                            out.setdefault(r.peer, []).append(r.range_mm)
        return out

    def start(self) -> "TagReader":
        def run():
            while not self._stop.is_set():
                self.poll()
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)


def collect(ser, secs: float, settle_s: float = 1.0, clock: Callable[[], float] = time.monotonic,
            block_period_s: float = 0.2) -> Dict[int, List[int]]:
    """One-shot: successful ranges (mm) per responder from current blocks arriving between `settle_s` and
    `settle_s + secs` from now."""
    if hasattr(ser, "reset_input_buffer"):
        ser.reset_input_buffer()
    rd = TagReader(ser, block_period_s, clock)
    t0 = clock()
    while clock() - t0 < settle_s + secs:
        rd.poll()
    return rd.window(t0 + settle_s, t0 + settle_s + secs)


def medians(samples: Dict[int, List[int]]) -> Dict[int, float]:
    """Median range in metres per responder with enough ranges at this point."""
    return {mac: statistics.median(v) / 1000.0 for mac, v in samples.items() if len(v) >= MIN_RANGES_PER_POINT}


def calibrate(cfg: dict, points: List[dict], capture: Dict[str, Dict[int, float]]) -> List[AnchorFit]:
    """Fits every anchor of `cfg` from `capture` (point name -> responder -> median range, m)."""
    tag_z = float(cfg.get("tag_z_m", 0.0))
    fits = []
    for a in cfg["anchors"]:
        mac = int(a["mac"], 0) if isinstance(a["mac"], str) else int(a["mac"])
        z = float(a["z"])
        used = [(pt, capture[pt["name"]][mac]) for pt in points if mac in capture.get(pt["name"], {})]
        fit = AnchorFit(mac, math.nan, math.nan, z, math.nan, math.nan, (math.inf,) * 3)
        try:
            check_points([(pt["x"], pt["y"]) for pt, _ in used])
        except ValueError as e:
            fit.reason = f"{len(used)} usable points: {e}"
            fits.append(fit)
            continue
        x, y, b, rms, sd = fit_anchor([(pt["x"], pt["y"]) for pt, _ in used], [r for _, r in used], z, tag_z)
        fit.x, fit.y, fit.bias, fit.rms, fit.sd = x, y, b, rms, sd
        for pt, r in used:
            fit.residuals[pt["name"]] = math.sqrt((x - pt["x"]) ** 2 + (y - pt["y"]) ** 2 + (z - tag_z) ** 2) + b - r
        if rms > MAX_RMS_M:
            fit.reason = f"residual RMS {rms:.3f} m above {MAX_RMS_M} m: a point or its range is wrong"
        elif max(sd[0], sd[1]) > MAX_SD_M:
            fit.reason = f"position spread {max(sd[0], sd[1]):.2f} m above {MAX_SD_M} m: spread the points around the anchor"
        elif abs(b) > 1.0:
            fit.reason = f"bias {b:.2f} m is implausible"
        else:
            fit.ok = True
        fits.append(fit)
    return fits


def apply(cfg: dict, fits: List[AnchorFit], points: List[dict]) -> dict:
    """The config with every calibrated anchor's x, y and bias replaced and a calibration record."""
    out = json.loads(json.dumps(cfg))
    by_mac = {f.mac: f for f in fits if f.ok}
    for a in out["anchors"]:
        mac = int(a["mac"], 0) if isinstance(a["mac"], str) else int(a["mac"])
        f = by_mac.get(mac)
        if f:
            a["x"], a["y"], a["bias"] = round(f.x, 3), round(f.y, 3), round(f.bias, 3)
    out["calibration"] = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "points": points,
        "anchors": {f"0x{f.mac:04x}": ({"rms_m": round(f.rms, 4), "sd_m": [round(s, 4) for s in f.sd],
                                         "residuals_m": {k: round(v, 4) for k, v in f.residuals.items()}}
                                        if f.ok else {"failed": f.reason}) for f in fits},
    }
    return out


def report(fits: List[AnchorFit], file=sys.stdout) -> None:
    for f in fits:
        if math.isnan(f.x):
            print(f"anchor 0x{f.mac:04x}: not fitted ({f.reason})", file=file)
            continue
        print(f"anchor 0x{f.mac:04x}: x={f.x:.3f} y={f.y:.3f} z={f.z:.3f} m (sd {f.sd[0]:.3f} {f.sd[1]:.3f}) "
              f"bias={f.bias:+.3f} m (sd {f.sd[2]:.3f}) rms={f.rms:.3f} m {'OK' if f.ok else 'REJECTED: ' + f.reason}",
              file=file)
        print("    residuals: " + "  ".join(f"{k} {v:+.3f}" for k, v in f.residuals.items()), file=file)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", required=True, help="node config JSON (anchor addresses and heights)")
    ap.add_argument("--out", required=True, help="config JSON to write (may be the same file)")
    ap.add_argument("--points", help="points JSON: {\"points\": [{\"name\", \"x\", \"y\"}, ...]}")
    ap.add_argument("--tag", help="tag serial port")
    ap.add_argument("--secs", type=float, default=4.0, help="seconds of ranges at each point")
    ap.add_argument("--capture", help="write the per-point medians here (to refit later)")
    ap.add_argument("--from-capture", help="refit from a capture file instead of the tag")
    ap.add_argument("--force", action="store_true", help="write even if some anchors were rejected")
    a = ap.parse_args(argv)
    with open(a.config, encoding="utf-8") as f:
        cfg = json.load(f)
    if a.from_capture:
        with open(a.from_capture, encoding="utf-8") as f:
            cap = json.load(f)
        points = cap["points"]
        capture = {k: {int(m, 0): r for m, r in v.items()} for k, v in cap["medians"].items()}
    else:
        if not (a.points and a.tag):
            ap.error("--points and --tag are needed unless --from-capture is given")
        with open(a.points, encoding="utf-8") as f:
            points = json.load(f)["points"]
        check_points([(p["x"], p["y"]) for p in points])
        import serial  # only needed with a tag

        ser = serial.Serial(a.tag, 115200, timeout=0.05)
        period = float(cfg.get("block_period_ms", 200)) / 1000.0
        rd = TagReader(ser, period).start()  # drains the tag between points: no held output
        capture = {}
        for p in points:
            input(f"place the tag still at {p['name']} ({p['x']:.2f}, {p['y']:.2f}) and press Enter ")
            t0 = time.monotonic()
            time.sleep(SETTLE_S + a.secs)
            med = medians(rd.window(t0 + SETTLE_S, t0 + SETTLE_S + a.secs))
            capture[p["name"]] = med
            print("    " + ("  ".join(f"0x{m:04x} {r:.3f} m" for m, r in sorted(med.items())) or "no ranges"))
        rd.stop()
        ser.close()
        if a.capture:
            with open(a.capture, "w", encoding="utf-8") as f:
                json.dump({"points": points, "tag_z_m": cfg.get("tag_z_m"),
                           "medians": {k: {f"0x{m:04x}": r for m, r in v.items()} for k, v in capture.items()}},
                          f, indent=2)
    fits = calibrate(cfg, points, capture)
    report(fits)
    if not all(f.ok for f in fits) and not a.force:
        print("not written: an anchor was rejected (fix the points and repeat, or --force to keep the others)")
        return 1
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(apply(cfg, fits, points), f, indent=2)
        f.write("\n")
    print(f"written {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
