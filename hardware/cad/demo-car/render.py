"""Minimal z-buffer renderer for preview PNGs (numpy + Pillow, no GPU or VTK needed).

Orthographic camera, Lambert shading and outline edges from depth and normal jumps.
"""

import math

import numpy as np
from PIL import Image, ImageDraw


def mesh(shape, tol=0.08):
    verts, tris = shape.tessellate(tol, 0.3)
    v = np.array([(p.X, p.Y, p.Z) for p in verts], dtype=float)
    t = np.array(tris, dtype=int)
    return v, t


def camera(azimuth_deg, elevation_deg):
    """Return (right, up, forward) unit vectors; forward points from the eye into the scene."""
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    eye_dir = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    fwd = -eye_dir
    world_up = np.array([0.0, 0.0, 1.0])
    if abs(np.dot(world_up, fwd)) > 0.999:
        world_up = np.array([1.0, 0.0, 0.0])
    right = np.cross(fwd, world_up)
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    return right, up, fwd


def render(items, path, azimuth=-60, elevation=25, size=(1200, 900), title=None, ss=2,
           margin=0.06, background=(250, 250, 250)):
    """items: list of (shape or (verts, tris), (r, g, b)). Writes a PNG to path."""
    right, up, fwd = camera(azimuth, elevation)
    meshes = []
    for shape, color in items:
        v, t = shape if isinstance(shape, tuple) else mesh(shape)
        if len(t):
            meshes.append((v, t, np.array(color, dtype=float)))
    allv = np.vstack([m[0] for m in meshes])
    px, py = allv @ right, allv @ up
    w, h = size[0] * ss, size[1] * ss
    span = max((px.max() - px.min()) / (w * (1 - 2 * margin)),
               (py.max() - py.min()) / (h * (1 - 2 * margin)))
    cx, cy = (px.max() + px.min()) / 2, (py.max() + py.min()) / 2
    zbuf = np.full((h, w), np.inf)
    img = np.zeros((h, w, 3)) + np.array(background, dtype=float)
    nbuf = np.zeros((h, w, 3))
    light = -fwd * 0.55 + up * 0.6 + right * 0.35
    light /= np.linalg.norm(light)
    for v, t, color in meshes:
        sx = (v @ right - cx) / span + w / 2
        sy = h / 2 - (v @ up - cy) / span
        sz = v @ fwd
        tri = v[t]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        nl = np.linalg.norm(n, axis=1)
        ok = nl > 1e-12
        n[ok] /= nl[ok][:, None]
        facing = (n @ fwd) > 0
        n[facing] *= -1
        shade = 0.38 + 0.62 * np.clip(n @ light, 0, 1)
        X, Y, Z = sx[t], sy[t], sz[t]
        for i in np.nonzero(ok)[0]:
            x0, x1 = int(max(0, math.floor(X[i].min()))), int(min(w - 1, math.ceil(X[i].max())))
            y0, y1 = int(max(0, math.floor(Y[i].min()))), int(min(h - 1, math.ceil(Y[i].max())))
            if x1 < x0 or y1 < y0:
                continue
            ax, bx, cx_ = X[i]
            ay, by, cy_ = Y[i]
            den = (by - cy_) * (ax - cx_) + (cx_ - bx) * (ay - cy_)
            if abs(den) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l1 = ((by - cy_) * (gx - cx_) + (cx_ - bx) * (gy - cy_)) / den
            l2 = ((cy_ - ay) * (gx - cx_) + (ax - cx_) * (gy - cy_)) / den
            l3 = 1 - l1 - l2
            inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            if not inside.any():
                continue
            depth = l1 * Z[i, 0] + l2 * Z[i, 1] + l3 * Z[i, 2]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (depth < sub)
            if not upd.any():
                continue
            sub[upd] = depth[upd]
            img[y0:y1 + 1, x0:x1 + 1][upd] = color * shade[i]
            nbuf[y0:y1 + 1, x0:x1 + 1][upd] = n[i]
    # outline edges: depth discontinuities and creases
    finite = np.isfinite(zbuf)
    zf = np.where(finite, zbuf, zbuf[finite].max() + 50 if finite.any() else 0)
    edge = np.zeros((h, w), dtype=bool)
    for dy, dx in ((0, 1), (1, 0)):
        dz = np.abs(zf - np.roll(np.roll(zf, dy, 0), dx, 1))
        dn = 1 - np.sum(nbuf * np.roll(np.roll(nbuf, dy, 0), dx, 1), axis=2)
        edge |= (dz > 1.2 * span * ss) | ((dn > 0.25) & finite)
        edge |= finite != np.roll(np.roll(finite, dy, 0), dx, 1)
    img[edge] = img[edge] * 0.25
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    out = out.resize(size, Image.LANCZOS)
    if title:
        d = ImageDraw.Draw(out)
        d.text((12, 10), title, fill=(30, 30, 30))
    out.save(path)
    return path
