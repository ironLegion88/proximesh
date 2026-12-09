"""Base tray of the Glyph node box.

Holds the HW-465A (one 18650 fitted) under the TFT side and the node carrier rev B under the keys side, with a
ribbon bay between them for the TFT jumpers. Printed upright (floor on the bed), no supports.

Run directly to write out/base_<switch>.step and .stl:  python base.py [rocker|toggle]
"""

import sys
from pathlib import Path

from build123d import Axis, export_step, export_stl

import params as P
from common import box, cyl, plan, prism_xz, rrect_x, rrect_y, rrect_z
from components import ups_hole_xy


def _shell():
    outer = plan(P.WALL, 0.0, P.Z_SPLIT)
    outer = outer.chamfer(P.BOTTOM_CHAMFER, None, outer.edges().group_by(Axis.Z)[0])
    shell = outer - plan(0.0, P.FLOOR, P.Z_SPLIT + 1.0)
    tongue = plan(P.TONGUE_T, P.Z_SPLIT, P.Z_SPLIT + P.TONGUE_H) - plan(0.0, P.Z_SPLIT - 1.0, P.Z_SPLIT + P.TONGUE_H + 1.0)
    return shell + tongue


def _lid_screw_pillars(part):
    """Two pillars in the ribbon bay and two posts under the carrier's right holes, screws driven from below."""
    for s in P.LID_SCREWS:
        x, y = s["xy"]
        if s["kind"] == "bay":
            part = part + cyl(x, y, P.FLOOR - 0.5, P.Z_SPLIT, P.BAY_POST_D)
            part = part - cyl(x, y, -1.0, P.Z_SPLIT - P.BAY_POST_WEB, P.M3_POCKET_D)
            part = part - cyl(x, y, -1.0, P.Z_SPLIT + 1.0, P.M3_CLEAR_D)
        else:
            part = part + cyl(x, y, P.FLOOR - 0.5, P.CARRIER_Z, P.RIGHT_POST_D)
            part = part - cyl(x, y, -1.0, P.CARRIER_Z - P.RIGHT_POST_WEB, P.M3_POCKET_D)
            part = part - cyl(x, y, -1.0, P.CARRIER_Z + 1.0, P.M3_CLEAR_D)
    return part


def _carrier_insert_posts(part):
    """Left carrier holes: posts with M3 heat-set inserts, screws from the top."""
    for x, y in P.CARRIER_INSERT_HOLES:
        part = part + cyl(x, y, P.FLOOR - 0.5, P.CARRIER_Z, P.CARRIER_POST_D)
        part = part - cyl(x, y, P.CARRIER_Z - 6.4, P.CARRIER_Z + 1.0, P.INSERT_M3_D)
    return part


def _ups_mount(part):
    """HW-465A: corner support posts, wedge lips over its USB-C end, snap hooks at the other end, side fences.

    No screws: the board's holes are unmeasured and sit within about 1 mm of the cell holder, so it is held by
    its outline instead. Slide the USB-C end under the lips, then press the other end down past the hooks.
    """
    zt = P.UPS_PCB_Z + P.UPS_PCB_T
    for x, y in ups_hole_xy():
        part = part + cyl(x, y, P.FLOOR - 0.5, P.UPS_PCB_Z, 5.0)
    # wedge lips on the left wall: 45 degree underside and top, flat 1.4 mm landing over the PCB
    xe = P.UPS_X0
    xt = P.UPS_X0 + P.UPS_LIP_OVER
    zl = zt + P.FIT
    lip = [(-0.5, zl - xe - 0.5), (xe, zl), (xt, zl), (xt, zl + 1.2), (-0.5, zl + 1.2 + xt + 0.5)]
    for y0 in P.UPS_LIP_Y:
        part = part + prism_xz(lip, y0, y0 + P.UPS_LIP_W)
    # snap hooks beside the output end: finger 1.6 thick, catch 1.1 over the PCB with a 45 degree lead-in
    xh = P.UPS_X0 + P.UPS_L + P.FIT
    xc = xh - P.UPS_HOOK_OVER
    zc = zt + P.FIT
    hook = [(xh, P.FLOOR - 0.5), (xh + P.UPS_HOOK_T, P.FLOOR - 0.5), (xh + P.UPS_HOOK_T, zc + 1.5),
            (xh, zc + 1.5), (xc, zc + 0.4), (xc, zc), (xh, zc)]
    for v0 in P.UPS_HOOK_V:
        y0 = P.UPS_Y0 + v0
        part = part + prism_xz(hook, y0, y0 + P.UPS_HOOK_W)
    # side fences along the long edges (stop the board sliding front to back); top 0.6 below the PCB top
    for u0 in P.UPS_FENCE_U:
        x0 = P.UPS_X0 + u0
        yf = P.UPS_Y0 - P.FIT
        part = part + box(x0, x0 + P.UPS_FENCE_L, yf - 1.2, yf, P.FLOOR - 0.5, zt - 0.6)
        yb = P.UPS_Y0 + P.UPS_W + P.FIT
        part = part + box(x0, x0 + P.UPS_FENCE_L, yb, yb + 1.2, P.FLOOR - 0.5, zt - 0.6)
    return part


def _openings(part, switch):
    w, h = P.USBC_CUT
    # HW-465A USB-C (left wall)
    part = part - rrect_x(P.UPS_Y0 + P.UPS_USBC_V, P.UPS_USBC_ZC, w, h, 1.0, -P.WALL - 1.0, 0.5)
    # Glyph USB-C (front wall)
    gx, _ = P.carrier_xy(P.GLYPH_CX, 0)
    part = part - rrect_y(gx, P.GLYPH_USBC_ZC, w, h, 1.0, -P.WALL - 1.0, 0.5)
    # power switch (left wall)
    if switch == "rocker":
        cw, ch = P.ROCKER_CUT
        part = part - rrect_x(P.PWR_SW_Y, P.PWR_SW_Z, cw, ch, 0.25, -P.WALL - 1.0, 0.5)
    else:
        from common import cyl_x

        part = part - cyl_x(P.PWR_SW_Y, P.PWR_SW_Z, -P.WALL - 1.0, 0.5, P.TOGGLE_HOLE_D)
    # floor vents under the HW-465A boost converter
    yc = P.UPS_Y0 + P.UPS_W / 2
    pitch = 6.0
    xs0 = P.UPS_X0 + P.UPS_L / 2 - pitch * (P.VENT_SLOTS - 1) / 2
    for i in range(P.VENT_SLOTS):
        part = part - rrect_z(xs0 + i * pitch, yc, P.VENT_W, P.VENT_L, P.VENT_W / 2 - 0.01, -1.0, P.FLOOR + 1.0)
    return part


def _snap_recesses(part):
    """45 degree grooves in the left wall that the lid's snap tabs click into."""
    zc = P.Z_SPLIT - P.SNAP_TAB_L + 1.5
    d = P.SNAP_CATCH + 0.2
    groove = [(0.5, zc - d - 0.5), (-d, zc), (0.5, zc + d + 0.5)]
    for yc in P.SNAP_TABS_Y:
        part = part - prism_xz(groove, yc - P.SNAP_TAB_W / 2 - 0.5, yc + P.SNAP_TAB_W / 2 + 0.5)
    return part


def make_base(switch=None):
    switch = switch or P.PWR_SW
    P.check()
    part = _shell()
    part = _lid_screw_pillars(part)
    part = _carrier_insert_posts(part)
    part = _ups_mount(part)
    part = _openings(part, switch)
    part = _snap_recesses(part)
    return part


def export(part, name, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(exist_ok=True)
    export_step(part, str(out_dir / f"{name}.step"))
    export_stl(part, str(out_dir / f"{name}.stl"), tolerance=0.01, angular_tolerance=0.15)


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else P.PWR_SW
    b = make_base(kind)
    print(f"base ({kind}): volume {b.volume / 1000:.1f} cm3, valid {b.is_valid}")
    export(b, f"base_{kind}", Path(__file__).parent / "out")
