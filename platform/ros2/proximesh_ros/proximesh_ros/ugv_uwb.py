"""UGV UWB position pipeline, without ROS: Qorvo tag text -> core/loc 2-D fix -> mesh `pos` line.

The ROS node (node.py) and the bench runner (bench.py) both drive UgvUwbBridge.step().
Configuration (JSON):

    {
      "frame_id": 1,                 registration version; must match the coordinator's
      "tag_z_m": 0.30,               tag antenna height above the floor
      "anchors": [                   references in the coordinator's frame, metres; "mac" is the
        {"mac": 1, "x": 0.0, "y": 0.0, "z": 1.0},   responder address the tag prints (0x0001);
        ...                                         optional "bias": range bias in metres, subtracted
      ],                                            from every range (calibrate.py fits it)
      "bounds": [x_min, x_max, y_min, y_max],       optional arena, metres
      "block_period_ms": 200,        the tag's ranging interval (INITF -BLOCK); 100 to 1000, default 200
      "filter": {                    smoothing of the position (smoothing.py); on by default
        "enable": true, "process_noise": 0.5, "gate": 3.5, "max_gap_s": 2.0
      }
    }
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, List, Optional, Tuple

from . import smoothing
from .pmloc import DEGRADED, LOC_MAX_REFS, LOST, Fix, Locator
from .qorvo import QorvoStream

BLOCK_PERIOD_MS_RANGE = (100, 1000)  # accepted `block_period_ms`; only 200 has been run on the stock firmware


def monotonic_ms() -> int:
    return int(time.monotonic() * 1000)


@dataclass(frozen=True)
class UwbConfig:
    frame_id: int
    tag_z_m: float
    anchors: Dict[int, Tuple[float, float, float]]  # responder address -> (x, y, z)
    bounds: Optional[Tuple[float, float, float, float]] = None
    block_period_ms: int = 200
    bias_m: Dict[int, float] = field(default_factory=dict)  # responder address -> range bias
    filter: smoothing.FilterConfig = field(default_factory=smoothing.FilterConfig)

    @classmethod
    def from_dict(cls, d: dict) -> "UwbConfig":
        anchors, bias = {}, {}
        for a in d["anchors"]:
            mac = int(a["mac"], 0) if isinstance(a["mac"], str) else int(a["mac"])
            if mac in anchors:
                raise ValueError(f"anchor {mac:#06x} listed twice")
            anchors[mac] = (float(a["x"]), float(a["y"]), float(a["z"]))
            b = float(a.get("bias", 0.0))
            if not -1.0 <= b <= 1.0:
                raise ValueError(f"anchor {mac:#06x}: bias {b} m is outside +-1 m")
            if b:
                bias[mac] = b
        if not 3 <= len(anchors) <= LOC_MAX_REFS:
            raise ValueError(f"need 3 to {LOC_MAX_REFS} anchors, got {len(anchors)}")
        b = d.get("bounds")
        period = int(d.get("block_period_ms", 200))
        if not BLOCK_PERIOD_MS_RANGE[0] <= period <= BLOCK_PERIOD_MS_RANGE[1]:
            raise ValueError(f"block_period_ms {period} is outside {BLOCK_PERIOD_MS_RANGE[0]}..{BLOCK_PERIOD_MS_RANGE[1]}")
        return cls(int(d.get("frame_id", 1)), float(d.get("tag_z_m", 0.0)), anchors,
                   tuple(float(v) for v in b) if b else None, period, bias,
                   smoothing.FilterConfig.from_dict(d.get("filter")))

    @classmethod
    def load(cls, path: str) -> "UwbConfig":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


@dataclass(frozen=True)
class Estimate:
    fix: Fix  # the position to publish: filtered when the filter is on, else the raw fix
    t_solve_ms: int  # monotonic ms when the fix was computed
    seq: int
    block: int  # the tag's block index
    raw: Optional[Fix] = None  # the solver's fix as it came out, before filtering
    filter_state: str = smoothing.OFF  # smoothing.INIT, OK, GATED, LOST or OFF
    vx: float = 0.0  # filtered velocity, m/s (0 when the filter is off)
    vy: float = 0.0


def filtered_fix(raw: Fix, out: "smoothing.FilterOutput") -> Fix:
    """The fix to publish for a filter output. Position and covariance are the filter's; the quality figures (hdop,
    rms, references used, reasons) stay those of the raw fix. A fix the gate refused is published as the filter's
    prediction and at most DEGRADED, since the ranges behind it disagreed with the track. A fix the filter could
    not use stays LOST."""
    if out.state == smoothing.OFF or not out.has_position:
        return raw
    validity = min(raw.validity, DEGRADED) if out.state == smoothing.GATED else raw.validity
    return replace(raw, validity=validity, x=out.x, y=out.y, pxx=out.pxx, pxy=out.pxy, pyy=out.pyy)


class UwbPipeline:
    """Feed the tag's serial text; each completed ranging block yields one Estimate."""

    def __init__(self, cfg: UwbConfig, clock: Callable[[], int] = monotonic_ms):
        self.cfg = cfg
        self._clock = clock
        self._stream = QorvoStream()
        self._ref_of = {mac: i for i, mac in enumerate(sorted(cfg.anchors))}  # reference id = index
        self._bias_mm = {mac: int(round(b * 1000)) for mac, b in cfg.bias_m.items()}
        self.ref_macs = sorted(cfg.anchors)
        self._loc = Locator({self._ref_of[m]: p for m, p in cfg.anchors.items()}, cfg.tag_z_m, cfg.bounds)
        self.filter = smoothing.PositionFilter(cfg.filter, cfg.block_period_ms)
        self._seq = 0
        self.blocks = 0
        self.backlog_blocks = 0
        self.unknown_peers = 0
        self._last_rx: Optional[int] = None

    def feed(self, text: str) -> List[Estimate]:
        """Returns at most one Estimate. The tag's output carries no acquisition time, so ranges are stamped on
        receipt, and old output must never be stamped as new. Two cases are a backlog and are skipped: blocks
        that complete together (only the newest is used), and blocks that arrive less than half a ranging
        interval after the previous one (the tag sends the output it held while no one was reading). The first
        block after start has no predecessor and is skipped too: it is the one most likely to be held output."""
        recs = self._stream.feed(text)
        if not recs:
            return []
        start = len(recs) - 1
        while start > 0 and recs[start - 1].block == recs[-1].block:
            start -= 1
        older = recs[:start]
        self.backlog_blocks += sum(1 for i, r in enumerate(older) if i == 0 or r.block != older[i - 1].block)
        now = self._clock()
        fast = self._last_rx is None or now - self._last_rx < self.cfg.block_period_ms // 2
        self._last_rx = now
        if fast:
            self.backlog_blocks += 1
            return []
        return [self._solve_block(recs[start:], now)]

    def _solve_block(self, recs, now: int) -> Estimate:
        self.blocks += 1
        for r in recs:
            ref = self._ref_of.get(r.peer)
            if ref is None:
                self.unknown_peers += 1
                continue
            rng = max(0, (r.range_mm or 0) - self._bias_mm.get(r.peer, 0)) if r.ok else 0
            self._loc.ingest(ref, r.ok, rng, now, now)
        raw = self._loc.solve(now)
        block = recs[0].block
        out = self.filter.update(now, raw.x, raw.y, raw.pxx, raw.pxy, raw.pyy, raw.validity, block)
        self._seq = (self._seq + 1) & 0xFF
        return Estimate(filtered_fix(raw, out), now, self._seq, block, raw, out.state, out.vx, out.vy)

    @property
    def parser_counters(self):
        return {"cut_blocks": self._stream.cut_blocks, "count_mismatch": self._stream.count_mismatch,
                "backlog_blocks": self.backlog_blocks, "unknown_peers": self.unknown_peers, "ingest": self._loc.ingest_counts(),
                "filter": dict(self.filter.counts)}


def pos_fields(est: Estimate, now_ms: int, frame_id: int) -> dict:
    """Keyword arguments for GlyphLink.send_pos(): the published (filtered) position. A LOST fix is sent as such,
    with no position."""
    f = est.fix
    age = max(0, now_ms - est.t_solve_ms) + int(f.oldest_age_ms)
    clamp_u = lambda v: max(0, min(int(round(v * 1e6)), 0x7FFFFFFF))  # m^2 -> mm^2; int32 range, as the relay requires
    clamp_i = lambda v: max(-0x80000000, min(int(round(v * 1e6)), 0x7FFFFFFF))
    lost = f.validity == LOST
    return {"x_mm": 0 if lost else int(round(f.x * 1000)), "y_mm": 0 if lost else int(round(f.y * 1000)),
            "state": int(f.validity), "cxx": 0 if lost else clamp_u(f.pxx), "cyy": 0 if lost else clamp_u(f.pyy),
            "cxy": 0 if lost else clamp_i(f.pxy), "n_refs": int(f.n_used), "ref_bitmap": int(f.used_mask),
            "age_ms": min(age, 60000), "seq": est.seq, "frame_id": frame_id}


class UgvUwbBridge:
    """Reads the tag, solves, forwards each estimate to the Glyph and polls the Glyph's mesh status."""

    def __init__(self, cfg: UwbConfig, tag_ser, glyph=None, status_period_s: float = 0.5,
                 on_estimate: Optional[Callable[[Estimate, int], None]] = None,
                 clock: Callable[[], int] = monotonic_ms):
        self.cfg = cfg
        self.pipeline = UwbPipeline(cfg, clock)
        self._tag = tag_ser
        if hasattr(tag_ser, "reset_input_buffer"):
            tag_ser.reset_input_buffer()  # drop output buffered before we started reading
        self._glyph = glyph
        self._clock = clock
        self._status_period_ms = int(status_period_s * 1000)
        self._next_status = 0
        self._on_estimate = on_estimate
        self.last: Optional[Estimate] = None
        self.tag_bytes = 0

    def step(self) -> List[Estimate]:
        """Call often (every 10-50 ms). Returns the estimates completed in this step."""
        n = getattr(self._tag, "in_waiting", 0) or 0
        data = self._tag.read(n if n > 0 else 1)
        ests: List[Estimate] = []
        if data:
            self.tag_bytes += len(data)
            ests = self.pipeline.feed(data.decode("ascii", errors="replace"))
        for e in ests:
            now = self._clock()
            if self._glyph is not None:
                self._glyph.send_pos(**pos_fields(e, now, self.cfg.frame_id))
            self.last = e
            if self._on_estimate:
                self._on_estimate(e, now)
        now = self._clock()
        if self._glyph is not None and self._status_period_ms > 0 and now >= self._next_status:
            self._next_status = now + self._status_period_ms
            self._glyph.request_status()
        return ests
