"""Kit box tray: back wall, four side walls, board seats and the mount under the bottom wall.

Printed on its back wall (open side up), no supports. The only bridges are the tops of the wall cut-outs
(switch, USB slots), all shorter than 30 mm.
"""

from __future__ import annotations

from build123d import Part, Pos, Rot

import params as P
from geom import box, cut, fuse, xcyl, ycyl, zcyl
from layout import BoxLayout


def corner_brackets(lay: BoxLayout, x0, x1, z0, z1, d_back, d_front, skip_edges=(), top_avoid=None,
                    pads=True) -> list[Part]:
    """Support pads under the PCB corners and L-shaped fences just outside them.

    skip_edges: any of "top", "bottom" to leave out the fence strips along that PCB edge (connectors there); the
    side strips at those corners then end level with the edge instead of turning the corner.
    top_avoid: (xa, xb) span of something beyond the top edge (the antenna overhang): the top fence strips stop
    PCB_CLEAR short of it, and a strip with nothing left is left out.
    pads: False leaves out the corner pads (a board held on standoffs).
    """
    y = lay.y
    c, t, ln, cl = P.CORNER_PAD, P.FENCE_T, P.FENCE_LEN, P.PCB_CLEAR
    y_back, y_pad, y_fence = y(0.0), y(d_back), y(d_front + P.FENCE_ABOVE_PCB)
    parts = []
    for corner in ("bl", "br", "tl", "tr"):
        sx = -1 if corner[1] == "l" else 1
        sz = -1 if corner[0] == "b" else 1
        cx = x0 if sx < 0 else x1
        cz = z0 if sz < 0 else z1
        if pads:
            parts.append(box(cx, cx - sx * c, y_pad, y_back, cz, cz - sz * c))
        edge = "bottom" if sz < 0 else "top"
        if edge in skip_edges:
            parts.append(box(cx + sx * cl, cx + sx * (cl + t), y_fence, y_back, cz - sz * ln, cz))
            continue
        parts.append(box(cx + sx * cl, cx + sx * (cl + t), y_fence, y_back, cz - sz * ln, cz + sz * (cl + t)))
        xa, xb = sorted((cx - sx * ln, cx + sx * (cl + t)))
        if edge == "top" and top_avoid is not None and top_avoid[0] - cl < xb and top_avoid[1] + cl > xa:
            if sx > 0:
                xa = max(xa, top_avoid[1] + cl)
            else:
                xb = min(xb, top_avoid[0] - cl)
            if xb - xa < t:
                continue
        parts.append(box(xa, xb, y_fence, y_back, cz + sz * cl, cz + sz * (cl + t)))
    return parts


def build_tray(variant: str, switch: str = "rocker") -> Part:
    lay = BoxLayout(variant)
    W, D, H = lay.W_in, lay.D_in, lay.H_in
    y_back = D + P.BACK_WALL
    y = lay.y

    shell = fuse([box(-P.WALL, W + P.WALL, 0.0, y_back, -P.WALL, H + P.TOP_WALL)]
                 + [ycyl(x, z, P.EAR_R, 0.0, y_back) for x, z in lay.ears])
    tray = shell - box(0.0, W, -1.0, D, 0.0, H)

    features = []
    # HW-465A seat: corner pads clear the capacitors, fences locate the PCB, the lid captures the holders
    features += corner_brackets(lay, lay.ux0, lay.ux1, lay.uz0, lay.uz1, lay.ups_d0, lay.ups_d1)
    # UWB board seat
    skip = ("bottom",) if lay.b["usb_edge"] == "bottom" else ()
    features += corner_brackets(lay, lay.bx0, lay.bx1, lay.bz0, lay.bz1, lay.b_d0, lay.b_d1, skip,
                                top_avoid=(lay.ant["x0"], lay.ant["x1"]), pads=lay.hold == "clamps")
    # Clamp posts beside the UWB PCB; their tops are flush with the component face
    for _, x, z in lay.clamps:
        features.append(ycyl(x, z, P.CLAMP_POST_D / 2, y(lay.b_d1), y(0.0)))
    # Standoffs under the mounting holes and a pad behind the antenna end, all up to the PCB back face
    for x, z in lay.standoffs:
        features.append(ycyl(x, z, P.STANDOFF_D / 2, y(lay.b_d0), y(0.0)))
    if lay.standoffs:
        u0, v0, wu, wv = lay.b["support_pad"]
        x0, z1 = lay.board_xz(u0, v0)
        features.append(box(x0, x0 + wu, y(lay.b_d0), y(0.0), z1 - wv, z1))
    # Mount pads inside the bottom wall hold the M3 inserts; the outside of the bottom stays flat
    for x, _ in lay.mount_inserts:
        features.append(box(x - P.MOUNT_PAD_W / 2, x + P.MOUNT_PAD_W / 2, lay.mount_y - P.MOUNT_PAD_W / 2, D,
                            0.0, P.MOUNT_PAD_H))
    tray = fuse([tray] + features)

    holes = []
    for x, z in lay.ears:
        holes.append(ycyl(x, z, P.M3_INSERT_HOLE_D / 2, -1.0, P.EAR_HOLE_DEPTH))
    for x, yy in lay.mount_inserts:
        holes.append(zcyl(x, yy, P.M3_INSERT_HOLE_D / 2, -P.WALL - 0.1, -P.WALL + P.M3_INSERT_HOLE_DEPTH))
    for _, x, z in lay.clamps:
        holes.append(ycyl(x, z, P.M2_PILOT_D / 2, y(lay.b_d1) - 0.1, y(0.0) + 0.8))
    for x, z in lay.standoffs:
        holes.append(ycyl(x, z, P.M2_PILOT_D / 2, y(lay.b_d0) - 0.1, y(0.0)))

    # Windows in the back wall behind both boards: less material to print and air for the UPS when charging
    m, rib = P.BACK_WINDOW_MARGIN, P.BACK_WINDOW_RIB
    y0, y1 = D - 0.1, y_back + 0.1
    zmid = (lay.uz0 + lay.uz1) / 2
    holes.append(box(lay.ux0 + m, lay.ux1 - m, y0, y1, lay.uz0 + m, zmid - rib / 2))
    holes.append(box(lay.ux0 + m, lay.ux1 - m, y0, y1, zmid + rib / 2, lay.uz1 - m))
    wz0 = lay.bz0 + m
    if lay.standoffs:
        # The standoffs stand on solid wall: the window starts a rib above them
        wz0 = max(wz0, max(z for _, z in lay.standoffs) + P.STANDOFF_D / 2 + rib / 2)
    holes.append(box(lay.bx0 + m, lay.bx1 - m, y0, y1, wz0, lay.bz1 - m))

    for s in lay.uwb_slots():
        if s["wall"] == "right":
            holes.append(box(W - 0.1, W + P.WALL + 0.1, s["y0"], s["y1"], s["z0"], s["z1"]))
        else:
            holes.append(box(s["x0"], s["x1"], s["y0"], s["y1"], -P.WALL - 0.1, 0.1))
    s = lay.ups_slot()
    holes.append(box(s["x0"], s["x1"], s["y0"], s["y1"], H - 0.1, H + P.TOP_WALL + 0.1))

    sw = P.SWITCH
    if switch == "rocker":
        cy, cz = sw["rocker_cut"]
        holes.append(box(W - 0.1, W + P.WALL + 0.1, lay.sw_y - cy / 2, lay.sw_y + cy / 2, lay.sw_z - cz / 2, lay.sw_z + cz / 2))
    else:
        holes.append(xcyl(lay.sw_y, lay.sw_z, sw["toggle_hole_d"] / 2, W - 0.1, W + P.WALL + 0.1))
    return lay.place(cut(tray, holes))


def print_pose(part: Part) -> Part:
    """Back wall on the build plate."""
    rotated = Rot(X=-90) * part
    bb = rotated.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * rotated


if __name__ == "__main__":
    for v in ("dwm", "bu03"):
        t = build_tray(v)
        print(v, t.bounding_box(), round(t.volume / 1000, 1), "cm3")
