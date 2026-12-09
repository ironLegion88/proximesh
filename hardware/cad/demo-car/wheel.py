"""Wheel for the N20 3 mm D shaft: web on the inner face, open outer face, two band grooves.

Local frame: wheel axis = Z, inner face (towards the body) at z = 0, outer face at
z = WHEEL_W. Prints inner face down, no supports. The D bore is a press fit once
printed; an M2 socket screw through a captive M2 nut presses on the shaft flat and is
reached with a 1.5 mm L key through the open outer face. Four identical wheels.
"""

import math

from build123d import Cylinder, Pos, Rot, Align, mirror, Plane

import params as P
from common import box, cyl_z, export_part, on_bed

SET_SCREW_Z = 4.0   # set screw height above the inner face (middle of the engaged shaft)


def d_bore(z0, z1):
    d = P.SHAFT_D + P.SHAFT_FIT
    flat = P.SHAFT_FLAT + P.SHAFT_FIT / 2
    bore = cyl_z(0, 0, z0, z1, d)
    # flat on the +Y side: material stays above y = flat - d/2
    return bore - box(-2, 2, flat - d / 2, 3, z0 - 1, z1 + 1)


def build_local():
    r_out = P.WHEEL_D / 2
    r_rim = r_out - P.RIM_T
    w = cyl_z(0, 0, 0, P.WHEEL_W, P.WHEEL_D) - cyl_z(0, 0, -1, P.WHEEL_W + 1, 2 * r_rim)
    web = cyl_z(0, 0, 0, P.WEB_T, 2 * r_rim + 0.02)
    r_mid = (P.HUB_D / 2 + r_rim) / 2
    for i in range(P.SPOKE_HOLES):
        a = 2 * math.pi * i / P.SPOKE_HOLES + math.pi / 2
        web -= cyl_z(r_mid * math.cos(a), r_mid * math.sin(a), -1, P.WEB_T + 1, P.SPOKE_HOLE_D)
    w += web
    w += cyl_z(0, 0, 0, P.HUB_LEN, P.HUB_D)
    # band grooves and edge chamfers on the tread
    for zc in P.GROOVE_CENTRES:
        ring = cyl_z(0, 0, zc - P.GROOVE_W / 2, zc + P.GROOVE_W / 2, P.WHEEL_D + 2)
        ring -= cyl_z(0, 0, zc - P.GROOVE_W, zc + P.GROOVE_W, P.WHEEL_D - 2 * P.GROOVE_D)
        w -= ring
    for z_edge, sign in ((0.0, 1), (P.WHEEL_W, -1)):
        cone = Pos(0, 0, z_edge) * Cylinder(r_out + 0.01, 0.6, align=(Align.CENTER, Align.CENTER,
                                            Align.MIN if sign > 0 else Align.MAX))
        cone -= Pos(0, 0, z_edge) * Cylinder(r_out - 0.6, 0.6, align=(
            Align.CENTER, Align.CENTER, Align.MIN if sign > 0 else Align.MAX))
        w -= cone
    w -= d_bore(-1, P.HUB_LEN + 1)
    if P.SET_SCREW:
        z = SET_SCREW_Z
        hole = Pos(0, 0, z) * Rot(-90, 0, 0) * Cylinder(P.M2_CLEAR / 2, P.HUB_D,
                                                         align=(Align.CENTER, Align.CENTER, Align.MIN))
        w -= hole
        y_nut = P.SHAFT_FLAT - P.SHAFT_D / 2 + 1.3
        w -= box(-(P.M2_NUT_AF / 2 + 0.15), P.M2_NUT_AF / 2 + 0.15, y_nut, y_nut + P.M2_NUT_T + 0.3,
                 z - P.M2_NUT_AF / 2 - 0.15, P.HUB_LEN + 1)
    return w


def build(x=P.AXLE_X, side=1):
    """Wheel in vehicle coordinates; side = +1 (left) or -1 (right)."""
    w = build_local()
    # local Z -> +Y (outward on the left), local +Y (shaft flat side) -> -Z
    placed = Pos(x, P.WHEEL_Y0, P.AXLE_Z) * Rot(-90, 0, 0) * w
    return placed if side > 0 else mirror(placed, about=Plane.XZ)


def print_pose(part=None):
    return on_bed(build_local())


if __name__ == "__main__":
    w = build_local()
    print("volume cm3", round(w.volume / 1000, 2), w.bounding_box())
    export_part("wheel", build(), print_pose())
