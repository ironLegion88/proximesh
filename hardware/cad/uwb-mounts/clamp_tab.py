"""Clamp tab: holds a UWB PCB edge down on its corner pads. One M2 x 8 screw self-taps into the post beside the
board. Four per DWM3001CDK box (the BU03-Kit box screws its board onto standoffs). Holding the board by its edges means the clamp does not depend on the (unmeasured)
mounting-hole positions.
"""

from __future__ import annotations

from build123d import Part, Pos

import params as P
from geom import box, ycyl, zcyl
from layout import BoxLayout

POST_TO_EDGE = P.PCB_CLEAR + P.CLAMP_POST_D / 2
TAB_OUT = P.CLAMP_POST_D / 2 + 1.0  # tab end beyond the post axis
TAB_LEN = TAB_OUT + POST_TO_EDGE + P.CLAMP_OVERLAP


def build_tab() -> Part:
    """Flat tab in its print pose: x along the tab, hole axis z, the post end at x = 0."""
    tab = box(0.0, TAB_LEN, -P.CLAMP_TAB_W / 2, P.CLAMP_TAB_W / 2, 0.0, P.CLAMP_TAB_T)
    return tab - zcyl(TAB_OUT, 0.0, P.M2_CLEAR_D / 2, -1.0, P.CLAMP_TAB_T + 1.0)


def placed_tabs(lay: BoxLayout) -> list[Part]:
    """Tabs in the box frame, lying on the PCB component face."""
    y1 = lay.y(lay.b_d1)
    y0 = y1 - P.CLAMP_TAB_T
    out = []
    for side, x, z in lay.clamps:
        if side == "left":
            x0, x1 = x - TAB_OUT, lay.bx0 + P.CLAMP_OVERLAP
        else:
            x0, x1 = lay.bx1 - P.CLAMP_OVERLAP, x + TAB_OUT
        tab = box(x0, x1, y0, y1, z - P.CLAMP_TAB_W / 2, z + P.CLAMP_TAB_W / 2)
        out.append(lay.place(tab - ycyl(x, z, P.M2_CLEAR_D / 2, y0 - 1.0, y1 + 1.0)))
    return out


def print_pose(part: Part) -> Part:
    bb = part.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * part


if __name__ == "__main__":
    print(build_tab().bounding_box(), TAB_LEN)
