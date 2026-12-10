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


def _box_down(arr, ss):
    h, w, c = arr.shape
    return arr.reshape(h // ss, ss, w // ss, ss, c).mean(axis=(1, 3))


def anchor_points(idbuf, names, ss, erode=6):
    """Per name, a visible pixel well inside the part and the box of its visible pixels, in output pixels.

    idbuf holds the item index per pixel (-1 where nothing was drawn). The point is the visible pixel nearest
    the centroid of the part's visible pixels, taken from the pixels at least `erode` samples away from the
    part's own outline, so an arrow tip lands on the part and not on its edge.
    """
    out = {}
    for i, name in enumerate(names):
        mask = idbuf == i
        n = int(mask.sum())
        if n == 0:
            out[name] = None
            continue
        core = mask.copy()
        for dy, dx in ((erode, 0), (-erode, 0), (0, erode), (0, -erode)):
            core &= np.roll(np.roll(mask, dy, 0), dx, 1)
        if not core.any():
            core = mask
        ys, xs = np.nonzero(mask)
        cy, cx = ys.mean(), xs.mean()
        cys, cxs = np.nonzero(core)
        k = int(np.argmin((cys - cy) ** 2 + (cxs - cx) ** 2))
        out[name] = {"x": round((cxs[k] + 0.5) / ss, 1), "y": round((cys[k] + 0.5) / ss, 1),
                     "bbox": [int(xs.min() / ss), int(ys.min() / ss), int(xs.max() / ss), int(ys.max() / ss)],
                     "visible_px": round(n / ss ** 2)}
    return out


def render(items, path, azimuth=-60, elevation=25, size=(1200, 900), title=None, ss=2,
           margin=0.06, background=(250, 250, 250), transparent=False, info=None, ambient=0.38, edge_dz=1.2,
           id_edges=False):
    """items: list of (shape or (verts, tris), (r, g, b)) or (shape, (r, g, b), name). Writes a PNG to path.

    transparent: no background, the PNG gets an alpha channel. info: a dict that receives the image size and,
    for every item that has a name, an anchor point on its visible pixels (see anchor_points).
    """
    right, up, fwd = camera(azimuth, elevation)
    meshes = []
    names = []
    for item in items:
        shape, color = item[0], item[1]
        v, t = shape if isinstance(shape, tuple) else mesh(shape)
        if len(t):
            names.append(item[2] if len(item) > 2 else None)
            meshes.append((v, t, np.array(color, dtype=float)))
    allv = np.vstack([m[0] for m in meshes])
    px, py = allv @ right, allv @ up
    w, h = size[0] * ss, size[1] * ss
    span = max((px.max() - px.min()) / (w * (1 - 2 * margin)),
               (py.max() - py.min()) / (h * (1 - 2 * margin)))
    cx, cy = (px.max() + px.min()) / 2, (py.max() + py.min()) / 2
    zbuf = np.full((h, w), np.inf)
    img = np.zeros((h, w, 3), dtype=np.float32) + np.array(background, dtype=np.float32)
    nbuf = np.zeros((h, w, 3), dtype=np.float32)
    idbuf = np.full((h, w), -1, dtype=np.int32)
    light = -fwd * 0.55 + up * 0.6 + right * 0.35
    light /= np.linalg.norm(light)
    for mi, (v, t, color) in enumerate(meshes):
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
        shade = ambient + (1 - ambient) * np.clip(n @ light, 0, 1)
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
            idbuf[y0:y1 + 1, x0:x1 + 1][upd] = mi
    # outline edges: depth discontinuities and creases
    finite = np.isfinite(zbuf)
    zf = np.where(finite, zbuf, zbuf[finite].max() + 50 if finite.any() else 0)
    edge = np.zeros((h, w), dtype=bool)
    for dy, dx in ((0, 1), (1, 0)):
        dz = np.abs(zf - np.roll(zf, (dy, dx), (0, 1)))
        dn = 1 - sum(nbuf[..., c] * np.roll(nbuf[..., c], (dy, dx), (0, 1)) for c in range(3))
        edge |= (dz > edge_dz * span * ss) | ((dn > 0.25) & finite)
        edge |= finite != np.roll(finite, (dy, dx), (0, 1))
        if id_edges:
            edge |= idbuf != np.roll(idbuf, (dy, dx), (0, 1))
    img[edge] = img[edge] * 0.25
    if transparent:
        # average premultiplied colour so the silhouette carries no background halo
        del nbuf, zbuf, zf
        a = finite.astype(np.float32)[..., None]
        pre = _box_down(np.concatenate([img * a, a * 255.0], axis=2), ss)
        alpha = pre[..., 3:4]
        rgb = pre[..., :3] / np.maximum(alpha, 1e-6) * 255.0
        out = Image.fromarray(np.clip(np.concatenate([rgb, alpha], axis=2), 0, 255).astype(np.uint8), "RGBA")
    else:
        out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize(size, Image.LANCZOS)
    if info is not None:
        info["size"] = list(size)
        info["anchors"] = {n: p for n, p in anchor_points(idbuf, [n or "" for n in names], ss).items() if n}
    if title:
        d = ImageDraw.Draw(out)
        d.text((12, 10), title, fill=(30, 30, 30))
    out.save(path)
    return path


def write_anchor_json(path, image, info, descriptions, view):
    """Write the image size and, per named component, its description and arrow-tip pixel (x, y) next to a render."""
    import json
    parts = []
    for name, p in info["anchors"].items():
        entry = {"name": name, "what": descriptions[name]}
        entry.update(p if p else {"x": None, "y": None})
        parts.append(entry)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"image": image, "width": info["size"][0], "height": info["size"][1], "view": view,
                   "components": parts}, fh, indent=1)
