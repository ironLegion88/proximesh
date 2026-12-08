"""Mast joint shared by the base, the segments and the head (use frame, z up).

Every part above the base ends in a square spigot that points down into the square socket of the part below
(FIT per side) until its shoulder sits on the socket's rim. Two M4 screws lock each joint: one through the
+x face 9 mm below the rim, one through the -y face 21 mm below it, each into an M4 x 6 brass insert in the
spigot. Tightening both pulls the spigot into one corner of the socket, so the joint has no play and cannot
turn. Sockets point up, so the base carries no tall thin spigot (thin tall features print slowly).
"""

from __future__ import annotations

from build123d import Axis, Part, Plane, Rectangle, chamfer, extrude

import params as P
from geom import box, xcyl, ycyl

BORE = P.MAST_A - 2 * P.MAST_WALL
SPIGOT = BORE - 2 * P.FIT
SOCKET_DEPTH = P.SPIGOT_LEN + 1.0


def spigot_down(z_shoulder: float) -> Part:
    """Spigot hanging below a shoulder at z_shoulder, with its two insert holes."""
    s = SPIGOT
    body = box(-s / 2, s / 2, -s / 2, s / 2, z_shoulder - P.SPIGOT_LEN, z_shoulder)
    body = chamfer(body.edges().group_by(Axis.Z)[0], P.SPIGOT_CHAMFER)
    za, zb = (z_shoulder - h for h in P.JOINT_INSERT_Z)
    r = P.M4_INSERT_HOLE_D / 2
    body -= xcyl(0.0, za, r, s / 2 - P.M4_INSERT_HOLE_DEPTH, s / 2 + 1.0)
    body -= ycyl(0.0, zb, r, -s / 2 - 1.0, -s / 2 + P.M4_INSERT_HOLE_DEPTH)
    return body


def socket_holes(z_rim: float) -> list[Part]:
    """Clearance holes in the wall of a socket whose rim is at z_rim (the bore goes down from the rim)."""
    za, zb = (z_rim - h for h in P.JOINT_INSERT_Z)
    r = P.M4_CLEAR_D / 2
    a = P.MAST_A / 2
    return [xcyl(0.0, za, r, a - P.MAST_WALL - 1.0, a + 1.0), ycyl(0.0, zb, r, -a - 1.0, -a + P.MAST_WALL + 1.0)]


def bore_down_to_roof(z_top: float, z_apex: float, size: float = BORE) -> Part:
    """Square bore from z_top down to an inverted 45 degree pyramid whose apex is at z_apex.

    The parts that use it print upside down, where the pyramid becomes a self-supporting roof.
    """
    roof_h = size / 2 - 0.3
    straight = box(-size / 2, size / 2, -size / 2, size / 2, z_apex + roof_h, z_top)
    roof = extrude(Plane.XY.offset(z_apex + roof_h) * Rectangle(size, size), amount=roof_h, dir=(0, 0, -1), taper=45)
    return straight + roof
