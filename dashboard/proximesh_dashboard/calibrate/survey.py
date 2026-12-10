"""Node survey: the UWB tag is held on a fixed node and its position is averaged over several ranging blocks.

The fixed nodes (relays, bridge, coordinator, ...) carry no UWB radio, so their map positions are placed by
holding the tag on them. Each ranging block gives one 2-D fix from the calibrated anchors (least squares over
the ranges, anchor bias removed, tag and anchor heights known); the survey averages the fixes and reports their
spread. Pure functions, no I/O.
"""
from __future__ import annotations

import math
import statistics

MIN_ANCHORS = 3            # ranges needed for a 2-D fix
MIN_FIXES = 5              # fixes needed before a capture can be saved
MAX_FIX_RMS_M = 0.30       # a fix whose range residual is larger is dropped (a range was wrong)
MAX_SPREAD_M = 0.15        # radial standard deviation above which a capture needs force to be saved
ITERATIONS = 30


def solve_fix(anchors: list[dict], ranges: dict[int, float], tag_z: float):
    """(x_m, y_m, rms_m) of the tag from `ranges` (metres by anchor mac), or None.

    `anchors`: [{mac, x, y, z, bias}] in metres. Gauss-Newton from the anchors' centroid with light damping;
    the 2-D problem with three anchors is determined, with more it is overdetermined and the residual rms is
    a consistency check.
    """
    obs = [(a["x"], a["y"], a["z"], ranges[a["mac"]] - a.get("bias", 0.0)) for a in anchors
           if a["mac"] in ranges and all(math.isfinite(a[k]) for k in ("x", "y", "z"))]
    if len(obs) < MIN_ANCHORS:
        return None
    x = sum(o[0] for o in obs) / len(obs)
    y = sum(o[1] for o in obs) / len(obs)
    for _ in range(ITERATIONS):
        a11 = a12 = a22 = b1 = b2 = 0.0
        for ax, ay, az, r in obs:
            dx, dy, dz = x - ax, y - ay, az - tag_z
            h = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-9
            gx, gy, e = dx / h, dy / h, h - r
            a11 += gx * gx
            a12 += gx * gy
            a22 += gy * gy
            b1 += gx * e
            b2 += gy * e
        a11, a22 = a11 + 1e-6, a22 + 1e-6
        det = a11 * a22 - a12 * a12
        if abs(det) < 1e-9:
            return None
        sx, sy = (a22 * b1 - a12 * b2) / det, (a11 * b2 - a12 * b1) / det
        x, y = x - sx, y - sy
        if abs(sx) + abs(sy) < 1e-6:
            break
    e2 = 0.0
    for ax, ay, az, r in obs:
        e2 += (math.sqrt((x - ax) ** 2 + (y - ay) ** 2 + (az - tag_z) ** 2) - r) ** 2
    rms = math.sqrt(e2 / len(obs))
    return (x, y, rms) if math.isfinite(x) and math.isfinite(y) else None


def fixes_from_blocks(blocks, anchors: list[dict], tag_z: float) -> tuple[list[tuple], int]:
    """(fixes, dropped) from ranging blocks `[(time, [record with peer, ok, range_mm])]`.

    A block gives a fix when at least MIN_ANCHORS anchors ranged successfully and the fit is consistent; the
    rest are counted in `dropped`.
    """
    fixes, dropped = [], 0
    for _t, recs in blocks:
        ranges = {r.peer: r.range_mm / 1000.0 for r in recs if r.ok and r.range_mm}
        fix = solve_fix(anchors, ranges, tag_z)
        if fix is None or fix[2] > MAX_FIX_RMS_M:
            dropped += 1
        else:
            fixes.append(fix)
    return fixes, dropped


def summarize(fixes: list[tuple], blocks: int) -> dict:
    """Mean position (mm) and spread of the fixes; `ok` when there are enough fixes and the spread is small."""
    n = len(fixes)
    if n == 0:
        return {"n_fixes": 0, "n_blocks": blocks, "x_mm": None, "y_mm": None, "spread_mm": None,
                "sd_x_mm": None, "sd_y_mm": None, "rms_mm": None, "ok": False,
                "reason": "no usable fixes: check that three or more anchors range the tag"}
    xs, ys = [f[0] * 1000 for f in fixes], [f[1] * 1000 for f in fixes]
    sx = statistics.stdev(xs) if n > 1 else 0.0
    sy = statistics.stdev(ys) if n > 1 else 0.0
    spread = math.hypot(sx, sy)
    reason = ""
    if n < MIN_FIXES:
        reason = f"only {n} fixes, need {MIN_FIXES}: hold the tag longer"
    elif spread > MAX_SPREAD_M * 1000:
        reason = f"spread {spread:.0f} mm above {MAX_SPREAD_M * 1000:.0f} mm: hold the tag still and repeat"
    return {"n_fixes": n, "n_blocks": blocks, "x_mm": round(statistics.fmean(xs), 1),
            "y_mm": round(statistics.fmean(ys), 1), "spread_mm": round(spread, 1),
            "sd_x_mm": round(sx, 1), "sd_y_mm": round(sy, 1),
            "rms_mm": round(statistics.fmean(f[2] for f in fixes) * 1000, 1), "ok": not reason, "reason": reason}
