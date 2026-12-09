"""Shaded preview images (PNG) of parts and assemblies with matplotlib. Previews only: the STEP and STL
files are the reference geometry."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

COLORS = {
    "print": (0.93, 0.93, 0.90),
    "pcb_green": (0.15, 0.50, 0.25),
    "pcb_blue": (0.15, 0.30, 0.65),
    "ups": (0.20, 0.35, 0.70),
    "cell": (0.85, 0.35, 0.15),
    "metal": (0.70, 0.70, 0.72),
    "keepout": (1.0, 0.2, 0.2),
    "plug": (0.25, 0.25, 0.25),
    "stand": (0.80, 0.82, 0.86),
}


def _mesh(shape, tol: float):
    verts, tris = shape.tessellate(tol, 0.3)
    v = np.array([[p.X, p.Y, p.Z] for p in verts])
    t = np.array(tris, dtype=int)
    return v, t


def _subdivide(tri: np.ndarray, max_edge: float) -> np.ndarray:
    """Split big triangles so the painter's sort of matplotlib works on similar-sized pieces."""
    for _ in range(8):
        e = np.max(np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2), axis=1)
        big = e > max_edge
        if not big.any():
            break
        b = tri[big]
        m01, m12, m20 = (b[:, 0] + b[:, 1]) / 2, (b[:, 1] + b[:, 2]) / 2, (b[:, 2] + b[:, 0]) / 2
        parts = [np.stack(x, axis=1) for x in ((b[:, 0], m01, m20), (m01, b[:, 1], m12), (m20, m12, b[:, 2]), (m01, m12, m20))]
        tri = np.concatenate([tri[~big]] + parts)
    return tri


def render(items, path: Path, view=(25, -60), title: str = "", size=(8, 8), tol: float = 0.3, max_edge: float = 6.0):
    """items: list of (shape, rgb tuple or COLORS key[, alpha])."""
    fig = plt.figure(figsize=size, dpi=110)
    ax = fig.add_subplot(111, projection="3d")
    light = np.array([0.4, -0.7, 0.8])
    light = light / np.linalg.norm(light)
    lo = np.array([np.inf] * 3)
    hi = -lo
    all_tri, all_fc = [], []
    for item in items:
        shape, color = item[0], item[1]
        alpha = item[2] if len(item) > 2 else 1.0
        if isinstance(color, str):
            color = COLORS[color]
        v, t = _mesh(shape, tol)
        if len(t) == 0:
            continue
        tri = _subdivide(v[t], max_edge)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        n = n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)
        shade = 0.35 + 0.65 * np.abs(n @ light)
        fc = np.clip(np.outer(shade, color), 0, 1)
        all_tri.append(tri)
        all_fc.append(np.hstack([fc, np.full((len(fc), 1), alpha)]))
        lo = np.minimum(lo, v.min(axis=0))
        hi = np.maximum(hi, v.max(axis=0))
    # One collection, so matplotlib depth-sorts every triangle against every other one
    coll = Poly3DCollection(np.concatenate(all_tri), facecolors=np.concatenate(all_fc), edgecolors="none", linewidths=0)
    ax.add_collection3d(coll)
    centre = (lo + hi) / 2
    span = (hi - lo).max() / 2 * 1.05
    ax.set_xlim(centre[0] - span, centre[0] + span)
    ax.set_ylim(centre[1] - span, centre[1] + span)
    ax.set_zlim(centre[2] - span, centre[2] + span)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=view[0], azim=view[1])
    ax.set_axis_off()
    if title:
        ax.set_title(title, fontsize=11)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
