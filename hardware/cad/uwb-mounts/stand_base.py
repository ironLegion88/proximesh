"""Stand base: four legs on the build-plate diagonals, a ballast cup and a pedestal with the bottom socket.

Printed upright, no supports. The legs run through the cup into the pedestal, so the mast's bending load goes
straight into them rather than through the thin cup floor. Ballast (a bag of coins, nuts or sand) goes into
the cup around the pedestal after the mast is screwed in (the two joint screws sit inside the cup).
"""

from __future__ import annotations

import math

from build123d import Part, Plane, Polyline, Pos, Rot, extrude, make_face

import params as P
from geom import box, cut, zcyl
from joint import BORE, socket_holes


def leg(angle_deg: float) -> Part:
    r_cup = P.BASE_CUP_D / 2
    pts = [
        (0.0, 0.0),
        (P.BASE_LEG_R, 0.0),
        (P.BASE_LEG_R, P.BASE_LEG_H_TIP),
        (r_cup, P.BASE_LEG_H_ROOT),
        (0.0, P.BASE_LEG_H_ROOT),
        (0.0, 0.0),
    ]
    profile = make_face(Plane.XZ * Polyline(*pts))
    solid = extrude(profile, amount=P.BASE_LEG_W / 2, both=True)
    return Rot(Z=angle_deg) * solid


def build_base() -> Part:
    r = P.BASE_CUP_D / 2
    cup = zcyl(0.0, 0.0, r, 0.0, P.BASE_CUP_H) - zcyl(0.0, 0.0, r - P.BASE_CUP_WALL, P.BASE_FLOOR, P.BASE_CUP_H + 1.0)
    a = P.MAST_A / 2
    top = P.BASE_SHOULDER_Z
    base = cup + box(-a, a, -a, a, 0.0, top)
    for k in range(4):
        base += leg(45.0 + 90.0 * k)
    tools = [box(-BORE / 2, BORE / 2, -BORE / 2, BORE / 2, top - (P.SPIGOT_LEN + 1.0), top + 1.0)]
    return cut(base, tools + socket_holes(top))


def support_inradius() -> float:
    """Distance from the mast axis to the nearest tipping edge (the square through the four leg tips)."""
    return P.BASE_LEG_R * math.cos(math.radians(45.0))


def print_pose(part: Part) -> Part:
    bb = part.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * part


if __name__ == "__main__":
    b = build_base()
    print(b.bounding_box(), round(b.volume / 1000, 1), "cm3", support_inradius())
