"""Small build123d helpers shared by the part scripts."""

from __future__ import annotations

from functools import reduce

from build123d import Box, Cylinder, Part, Pos, Rot


def box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> Part:
    """Axis-aligned box between two corners (any order)."""
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    return Pos((xa + xb) / 2, (ya + yb) / 2, (za + zb) / 2) * Box(xb - xa, yb - ya, zb - za)


def zcyl(x: float, y: float, r: float, z0: float, z1: float) -> Part:
    za, zb = sorted((z0, z1))
    return Pos(x, y, (za + zb) / 2) * Cylinder(r, zb - za)


def ycyl(x: float, z: float, r: float, y0: float, y1: float) -> Part:
    ya, yb = sorted((y0, y1))
    return Pos(x, (ya + yb) / 2, z) * (Rot(X=-90) * Cylinder(r, yb - ya))


def xcyl(y: float, z: float, r: float, x0: float, x1: float) -> Part:
    xa, xb = sorted((x0, x1))
    return Pos((xa + xb) / 2, y, z) * (Rot(Y=90) * Cylinder(r, xb - xa))


def fuse(parts: list[Part]) -> Part:
    parts = [p for p in parts if p is not None]
    if not parts:
        raise ValueError("nothing to fuse")
    return reduce(lambda a, b: a + b, parts)


def cut(base: Part, tools: list[Part]) -> Part:
    for tool in tools:
        if tool is not None:
            base = base - tool
    return base


def overlap_volume(a: Part, b: Part) -> float:
    """Volume shared by two solids (mm3). Touching faces give zero."""
    try:
        common = a & b
    except Exception:  # noqa: BLE001 - OCCT can fail on degenerate input; report as unknown
        return float("nan")
    return float(common.volume) if common is not None else 0.0
