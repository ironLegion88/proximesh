"""Shaded preview images (PNG) of build123d shapes with matplotlib, orthographic projection."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

COLORS = {
    "base": (0.93, 0.93, 0.90),
    "lid": (0.97, 0.97, 0.95),
    "caps": (0.55, 0.75, 0.95),
    "tft": (0.15, 0.18, 0.25),
    "keys": (0.20, 0.55, 0.30),
    "ups": (0.25, 0.45, 0.25),
    "carrier": (0.30, 0.50, 0.35),
    "jumpers_tft": (0.90, 0.45, 0.20),
    "jumpers_touch": (0.95, 0.75, 0.15),
    "jumpers_keys": (0.60, 0.35, 0.80),
    "switch": (0.20, 0.20, 0.20),
    "plug_ups": (0.35, 0.35, 0.40),
    "plug_glyph": (0.35, 0.35, 0.40),
    "screws": (0.65, 0.65, 0.70),
    "antenna": (0.95, 0.20, 0.20),
}


def _mesh(shape, tol=0.05, max_edge=4.0):
    verts, tris = shape.tessellate(tol, 0.3)
    v = np.array([[p.X, p.Y, p.Z] for p in verts], dtype=float)
    t = np.array(tris, dtype=int)
    if len(t) == 0:
        return np.zeros((0, 3, 3))
    tri = v[t]
    # split long triangles so the painter's sort in matplotlib behaves on large flat faces
    for _ in range(8):
        e = np.max(np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2), axis=1)
        big = e > max_edge
        if not big.any():
            break
        b = tri[big]
        a, bb, c = b[:, 0], b[:, 1], b[:, 2]
        ab, bc, ca = (a + bb) / 2, (bb + c) / 2, (c + a) / 2
        new = np.concatenate([np.stack([a, ab, ca], 1), np.stack([ab, bb, bc], 1), np.stack([ca, bc, c], 1), np.stack([ab, bc, ca], 1)])
        tri = np.concatenate([tri[~big], new])
    return tri


def render(items, path, elev=28, azim=-60, title=None, size=(10, 7), dpi=130, max_edge=4.0, light=(0.4, -0.6, 0.9)):
    """items: list of (shape, rgb, alpha). Writes a PNG."""
    tris, cols = [], []
    ld = np.array(light, float)
    ld /= np.linalg.norm(ld)
    e, a = np.radians(elev), np.radians(azim)
    eye = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    for shape, rgb, alpha in items:
        tri = _mesh(shape, max_edge=max_edge)
        if len(tri) == 0:
            continue
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        nn = np.linalg.norm(n, axis=1)
        ok = nn > 1e-12
        tri, n = tri[ok], n[ok] / nn[ok][:, None]
        if alpha >= 1.0:  # back-face culling (tessellation normals point out of the material)
            front = n @ eye > -1e-6
            tri, n = tri[front], n[front]
        k = 0.38 + 0.62 * np.abs(n @ ld)
        c = np.clip(np.array(rgb)[None, :] * k[:, None], 0, 1)
        c = np.concatenate([c, np.full((len(c), 1), alpha)], axis=1)
        tris.append(tri)
        cols.append(c)
    tri = np.concatenate(tris)
    col = np.concatenate(cols)
    fig = plt.figure(figsize=size, dpi=dpi)
    ax = fig.add_subplot(projection="3d", proj_type="ortho")
    pc = Poly3DCollection(tri, facecolors=col, edgecolors=col, linewidths=0.35, antialiased=False)
    ax.add_collection3d(pc)
    lo, hi = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    span = hi - lo
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(lo[1], hi[1])
    ax.set_zlim(lo[2], hi[2])
    ax.set_box_aspect(np.maximum(span, 1e-3))
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    if title:
        ax.set_title(title, fontsize=11)
    fig.subplots_adjust(0, 0, 1, 0.95)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
