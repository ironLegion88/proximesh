"""Constant-velocity Kalman filter for the UGV's solved 2-D position, with innovation (Mahalanobis) gating.

State [x, y, vx, vy] in the coordinator's frame (metres, m/s). One measurement per ranging block: the solver's
position and its 2x2 covariance (core/loc: sigma_r^2 (J'J)^-1, so it already reflects the anchor geometry).

Model. Between blocks the vehicle moves with constant velocity; the unmodelled acceleration is white noise with
standard deviation `process_noise` (discrete white-noise acceleration model, Q = sigma_a^2 [[dt^4/4, dt^3/2],
[dt^3/2, dt^2]] per axis). A small ground vehicle at up to about 1 m/s that starts, stops and turns within a second
or two has accelerations of a few tenths of m/s^2 (for example 1 m/s reached in 2 s is 0.5 m/s^2), hence the
0.5 m/s^2 default. A lower value smooths more and lags more in turns; a higher one follows the raw fixes more
closely.

Gating. The innovation y = z - H x is tested against its covariance S = H P H' + R: a fix with y' S^-1 y above
gate^2 is an outlier and is not used (the filter coasts on its prediction). `gate` is a distance in standard
deviations; 3.5 passes 99.8 % of Gaussian fixes (two degrees of freedom).

Reset. The filter restarts from the latest fix when `max_gated` fixes in a row were refused (a single outlier is
isolated, a run of refusals means the track is wrong: the vehicle stopped or turned harder than the model allows,
or was moved by hand) and when no fix has been accepted for `max_gap_s` (ranges lost). It can therefore never stay
locked on a stale track, and a coasted prediction is published for at most `max_gated` blocks.

The solver's covariance assumes 0.1 m per range and is scaled by MEAS_VAR_SCALE here, because the position error of
a real range set has more than the white part (antenna delay residue, multipath, host-stamped timing). A DEGRADED
fix is used like a VALID one: its high residual usually marks a bad range, which the gate is there to catch. A LOST
fix is never used and the output for it is LOST too: smoothing must not hide the loss of the position from the
consumers that wait for fresh VALID fixes.

Pure Python, no numpy.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Tuple

MEAS_VAR_SCALE = 2.0  # factor on the solver's covariance (standard deviation x 1.4)
INIT_SPEED_SIGMA = 1.0  # m/s, prior standard deviation of each velocity component at start

# What happened to the latest fix.
INIT = "init"  # filter (re)started from this fix
OK = "ok"  # fix used
GATED = "gated"  # outlier: refused, output is the prediction
LOST = "lost"  # no usable fix: no output
OFF = "off"  # filter disabled: output is the raw fix


@dataclass(frozen=True)
class FilterConfig:
    enable: bool = True
    process_noise: float = 0.5  # m/s^2, standard deviation of the unmodelled acceleration
    gate: float = 3.5  # Mahalanobis distance of the innovation above which a fix is an outlier
    max_gap_s: float = 2.0  # seconds without an accepted fix after which the filter restarts
    max_gated: int = 3  # consecutive refused fixes after which the filter restarts from the latest fix

    @classmethod
    def from_dict(cls, d: Optional[dict]) -> "FilterConfig":
        """The `filter` object of the configuration. Missing keys take the defaults; the filter is on by default."""
        d = d or {}
        unknown = set(d) - {"enable", "process_noise", "gate", "max_gap_s", "max_gated"}
        if unknown:
            raise ValueError(f"filter: unknown key(s) {sorted(unknown)}")
        c = cls(bool(d.get("enable", cls.enable)), float(d.get("process_noise", cls.process_noise)),
                float(d.get("gate", cls.gate)), float(d.get("max_gap_s", cls.max_gap_s)),
                int(d.get("max_gated", cls.max_gated)))
        if not 0.01 <= c.process_noise <= 10.0:
            raise ValueError(f"filter.process_noise {c.process_noise} m/s^2 is outside 0.01..10")
        if not 1.0 <= c.gate <= 10.0:
            raise ValueError(f"filter.gate {c.gate} is outside 1..10 (standard deviations)")
        if not 0.5 <= c.max_gap_s <= 30.0:
            raise ValueError(f"filter.max_gap_s {c.max_gap_s} s is outside 0.5..30")
        if not 1 <= c.max_gated <= 20:
            raise ValueError(f"filter.max_gated {c.max_gated} is outside 1..20")
        return c


@dataclass(frozen=True)
class FilterOutput:
    state: str  # INIT, OK, GATED, LOST or OFF
    x: float = 0.0  # metres
    y: float = 0.0
    pxx: float = 0.0  # position covariance, m^2
    pxy: float = 0.0
    pyy: float = 0.0
    vx: float = 0.0  # m/s
    vy: float = 0.0
    nis: float = 0.0  # squared Mahalanobis distance of the innovation (0 for INIT)

    @property
    def has_position(self) -> bool:
        return self.state in (INIT, OK, GATED)


def _inv2(a: float, b: float, d: float) -> Tuple[float, float, float]:
    """Inverse of the symmetric matrix [[a, b], [b, d]] as (a', b', d'); None-safe via the caller's check."""
    det = a * d - b * b
    return d / det, -b / det, a / det


class PositionFilter:
    """Feed every fix with update(); it returns the position to publish."""

    def __init__(self, cfg: FilterConfig = FilterConfig(), block_period_ms: int = 200):
        self.cfg = cfg
        self._period_s = block_period_ms / 1000.0
        self.reset()
        self.counts = {"init": 0, "ok": 0, "gated": 0, "lost": 0, "resets": 0}

    def reset(self):
        self._x = None  # [x, y, vx, vy]
        self._P = None  # 4x4, list of lists
        self._t_ms: Optional[int] = None  # time of the state
        self._block: Optional[int] = None
        self._t_accept_ms: Optional[int] = None  # time of the last accepted fix
        self._gated_run = 0  # consecutive refused fixes

    @property
    def active(self) -> bool:
        return self._x is not None

    def _dt(self, t_ms: int, block: Optional[int]) -> float:
        """Seconds since the state. The tag's block counter is exact where host arrival times jitter by tens of
        milliseconds, so it is used when it agrees with the host clock to within half an interval."""
        dt = (t_ms - self._t_ms) / 1000.0
        if block is not None and self._block is not None:
            db = (block - self._block) & 0xFFFFFFFF
            if 0 < db < 0x7FFFFFFF:
                dt_b = db * self._period_s
                if abs(dt_b - dt) <= max(0.5 * dt_b, 0.5 * self._period_s):
                    dt = dt_b
        return max(dt, 0.0)

    def _predict(self, dt: float):
        x, P = self._x, self._P
        if dt <= 0.0:
            return
        q = self.cfg.process_noise ** 2
        # x' = F x with F = I + dt on the (position, velocity) pairs; P' = F P F' + Q
        x[0] += dt * x[2]
        x[1] += dt * x[3]
        F = [[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, 1, 0], [0, 0, 0, 1]]
        FP = [[sum(F[i][k] * P[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
        Pn = [[sum(FP[i][k] * F[j][k] for k in range(4)) for j in range(4)] for i in range(4)]
        qa, qb, qc = q * dt ** 4 / 4.0, q * dt ** 3 / 2.0, q * dt ** 2
        for ax in (0, 1):
            Pn[ax][ax] += qa
            Pn[ax][ax + 2] += qb
            Pn[ax + 2][ax] += qb
            Pn[ax + 2][ax + 2] += qc
        self._P = Pn

    def _output(self, state: str, nis: float = 0.0) -> FilterOutput:
        x, P = self._x, self._P
        return FilterOutput(state, x[0], x[1], P[0][0], P[0][1], P[1][1], x[2], x[3], nis)

    def _start(self, t_ms, block, x, y, r11, r12, r22) -> FilterOutput:
        self._x = [x, y, 0.0, 0.0]
        v0 = INIT_SPEED_SIGMA ** 2
        self._P = [[r11, r12, 0, 0], [r12, r22, 0, 0], [0, 0, v0, 0], [0, 0, 0, v0]]
        self._t_ms, self._block, self._t_accept_ms = t_ms, block, t_ms
        self._gated_run = 0
        self.counts["init"] += 1
        return self._output(INIT)

    def _restart(self, t_ms, block, x, y, r11, r12, r22) -> FilterOutput:
        self.counts["resets"] += 1
        return self._start(t_ms, block, x, y, r11, r12, r22)

    def update(self, t_ms: int, x: float, y: float, pxx: float, pxy: float, pyy: float, validity: int,
               block: Optional[int] = None) -> FilterOutput:
        """One fix. `validity` is 0 lost, 1 degraded, 2 valid (core/loc); `t_ms` the host time of the block and
        `block` the tag's block index. Returns the output for this fix."""
        if not self.cfg.enable:
            return FilterOutput(OFF, x, y, pxx, pxy, pyy)
        usable = validity != 0 and all(math.isfinite(v) for v in (x, y, pxx, pxy, pyy))
        if self.active:
            if t_ms < self._t_ms:  # clock stepped back: start again
                self.reset()
                self.counts["resets"] += 1
            elif t_ms - self._t_accept_ms > self.cfg.max_gap_s * 1000.0:
                self.reset()
                self.counts["resets"] += 1
        if not usable:
            self.counts["lost"] += 1
            if self.active:
                self._predict(self._dt(t_ms, block))
                self._t_ms, self._block = t_ms, block if block is not None else self._block
            return FilterOutput(LOST)
        r11, r12, r22 = pxx * MEAS_VAR_SCALE, pxy * MEAS_VAR_SCALE, pyy * MEAS_VAR_SCALE
        # a covariance that is not positive definite cannot weight a fix: treat the fix as unusable
        if not (r11 > 0.0 and r22 > 0.0 and r11 * r22 - r12 * r12 > 1e-12):
            self.counts["lost"] += 1
            return FilterOutput(LOST)
        if not self.active:
            return self._start(t_ms, block, x, y, r11, r12, r22)
        self._predict(self._dt(t_ms, block))
        self._t_ms, self._block = t_ms, block if block is not None else self._block
        P = self._P
        # innovation and its covariance S = H P H' + R, with H selecting (x, y)
        iy0, iy1 = x - self._x[0], y - self._x[1]
        s11, s12, s22 = P[0][0] + r11, P[0][1] + r12, P[1][1] + r22
        a, b, d = _inv2(s11, s12, s22)
        nis = iy0 * (a * iy0 + b * iy1) + iy1 * (b * iy0 + d * iy1)
        if nis > self.cfg.gate ** 2:
            self._gated_run += 1
            self.counts["gated"] += 1
            if self._gated_run >= self.cfg.max_gated:
                return self._restart(t_ms, block, x, y, r11, r12, r22)
            return self._output(GATED, nis)
        self._gated_run = 0
        # gain K = P H' S^-1 (4x2), update with the Joseph form to keep P symmetric positive definite
        K = [[P[i][0] * a + P[i][1] * b, P[i][0] * b + P[i][1] * d] for i in range(4)]
        for i in range(4):
            self._x[i] += K[i][0] * iy0 + K[i][1] * iy1
        # A = I - K H
        A = [[(1.0 if i == j else 0.0) - (K[i][j] if j < 2 else 0.0) for j in range(4)] for i in range(4)]
        AP = [[sum(A[i][k] * P[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
        Pn = [[sum(AP[i][k] * A[j][k] for k in range(4)) for j in range(4)] for i in range(4)]
        R = ((r11, r12), (r12, r22))
        for i in range(4):
            for j in range(4):
                Pn[i][j] += sum(K[i][k] * R[k][m] * K[j][m] for k in range(2) for m in range(2))
        self._P = [[0.5 * (Pn[i][j] + Pn[j][i]) for j in range(4)] for i in range(4)]
        self._t_accept_ms = t_ms
        self.counts["ok"] += 1
        return self._output(OK, nis)
