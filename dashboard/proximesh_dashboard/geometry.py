"""Map geometry shared by the model and its tests: the car's along-route position on the venue route polyline."""
from __future__ import annotations

import math


def route_length(points) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))


def route_at(points, s_mm: float) -> dict | None:
    """Arena position and heading of the point `s_mm` along the polyline `points` ([[x, y], ...] in mm).

    `s` is measured from the first point (the car's s = 0). A value before the start or past the end is
    held at that end and reported with `clamped`, so the car is never drawn off its lane. Zero-length segments
    are skipped. Returns None when the route has no segment. Heading `ang_rad` is the segment direction in the
    arena frame (x right, y up).
    """
    segs = [(a, b, math.hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(points or [], (points or [])[1:])]
    segs = [g for g in segs if g[2] > 0]
    if not segs or s_mm is None or not math.isfinite(s_mm):
        return None
    total = sum(g[2] for g in segs)
    rest = min(max(s_mm, 0.0), total)
    for i, (a, b, ln) in enumerate(segs):
        if rest <= ln or i == len(segs) - 1:
            f = min(rest, ln) / ln
            return {"x_mm": a[0] + (b[0] - a[0]) * f, "y_mm": a[1] + (b[1] - a[1]) * f,
                    "ang_rad": math.atan2(b[1] - a[1], b[0] - a[0]), "clamped": not 0 <= s_mm <= total}
        rest -= ln
    return None
