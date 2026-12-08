"""Mast segment: square tube with a spigot at the bottom and a socket at the top (use frame).

Printed upside down (socket on the build plate, spigot up), no supports: inside, the tube's bore ends in a
45 degree roof under the spigot. Its length comes from the antenna height target (layout.stand_stack).
"""

from __future__ import annotations

from build123d import Part, Pos, Rot

import params as P
from geom import box, cut
from joint import bore_down_to_roof, socket_holes, spigot_down


def build_segment(body: float) -> Part:
    """Use frame: shoulder at z = 0, tube up to z = body, spigot below z = 0."""
    a = P.MAST_A / 2
    tube = box(-a, a, -a, a, 0.0, body) + spigot_down(0.0)
    tube = tube - bore_down_to_roof(body + 1.0, 2.0)
    return cut(tube, socket_holes(body))


def print_pose(part: Part) -> Part:
    rotated = Rot(X=180) * part
    bb = rotated.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * rotated


if __name__ == "__main__":
    seg = build_segment(190.0)
    print(seg.bounding_box(), round(seg.volume / 1000, 1), "cm3")
