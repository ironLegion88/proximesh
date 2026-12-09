"""Stand head (top plate): the plate the kit box sits on, a neck, and the spigot into the top socket.

The box's flat bottom sits on the plate and two M3 x 10 screws come up through the plate into the inserts
in the box's bottom pads; fit them before the head goes onto the mast. The neck trims the stand
height (it is longest on the lane stand, which has no segment). Printed upside down (plate on the build
plate), no supports.
"""

from __future__ import annotations

from build123d import Part, Pos, Rot

import params as P
from geom import box, cut, zcyl
from joint import bore_down_to_roof, spigot_down


def build_head(neck: float) -> Part:
    """Use frame: shoulder at z = 0, neck up to the plate, plate top at z = neck + plate thickness."""
    a = P.MAST_A / 2
    px, py, pt = P.HEAD_PLATE
    top = neck + pt
    head = spigot_down(0.0) + box(-px / 2, px / 2, -py / 2, py / 2, neck, top)
    if neck > 0:
        head += box(-a, a, -a, a, 0.0, neck)
    tools = [
        zcyl(-P.MOUNT_SCREW_DX, 0.0, P.M3_CLEAR_D / 2, neck - 1.0, top + 1.0),
        zcyl(P.MOUNT_SCREW_DX, 0.0, P.M3_CLEAR_D / 2, neck - 1.0, top + 1.0),
    ]
    if neck > 2 * P.MAST_WALL + 15.0:
        # A long neck is a hollow tube like the mast; the roof prints self-supporting in the print pose
        tools.append(bore_down_to_roof(neck - 0.5, 2.0))
    return cut(head, tools)


def head_height(neck: float) -> float:
    return neck + P.HEAD_PLATE[2]


def print_pose(part: Part) -> Part:
    """Plate on the build plate."""
    rotated = Rot(X=180) * part
    bb = rotated.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * rotated


if __name__ == "__main__":
    for n in (0.0, 40.0):
        h = build_head(n)
        print(h.bounding_box(), round(h.volume / 1000, 1), "cm3")
