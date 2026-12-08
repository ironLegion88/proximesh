"""Kit box lid: flat plate with a locating lip, four M3 screws into the tray's ear inserts, a thin light window
over the UWB board's LEDs and an engraved label.

Printed on its outer face (label and window skin on the build plate), no supports. The lid's inner face sits
UPS_LID_GAP above the 18650 holders, so closing the lid captures the HW-465A.
"""

from __future__ import annotations

from build123d import FontStyle, Part, Pos, Rot, Text, extrude

import params as P
from geom import box, cut, fuse, ycyl
from layout import BoxLayout


def label_solid(text: str, x: float, z: float, max_w: float, y_face: float) -> Part:
    """Text cutter on the outer face (y = y_face, normal -y), reading left to right from the front."""
    size = P.LABEL_HEIGHT / 0.72  # Arial cap height is about 0.72 of the font size
    sketch = Text(text, font_size=size, font=P.LABEL_FONT, font_style=FontStyle.BOLD)
    width = sketch.bounding_box().size.X
    if width > max_w:
        size *= max_w / width
        sketch = Text(text, font_size=size, font=P.LABEL_FONT, font_style=FontStyle.BOLD)
    solid = extrude(sketch, amount=P.LABEL_DEPTH + 0.1)
    bb = solid.bounding_box()
    solid = Pos(-(bb.min.X + bb.max.X) / 2, -(bb.min.Y + bb.max.Y) / 2, 0) * solid
    # Rot(X=90) maps text-up (+y) to +z and the extrusion (+z) to -y
    return Pos(x, y_face + P.LABEL_DEPTH, z) * (Rot(X=90) * solid)


def build_lid(variant: str, label: str) -> Part:
    lay = BoxLayout(variant)
    W, H = lay.W_in, lay.H_in
    plate = fuse([box(-P.WALL, W + P.WALL, -P.LID_T, 0.0, -P.WALL, H + P.TOP_WALL)]
                 + [ycyl(x, z, P.EAR_R, -P.LID_T, 0.0) for x, z in lay.ears])
    f, w = P.FIT, P.LID_LIP_W
    lip = box(f, W - f, 0.0, P.LID_LIP_H, f, H - f) - box(f + w, W - f - w, -1.0, P.LID_LIP_H + 1.0, f + w, H - f - w)
    lid = plate + lip

    holes = [ycyl(x, z, P.M3_CLEAR_D / 2, -P.LID_T - 1.0, 1.0) for x, z in lay.ears]
    u0, v0, wu, wv = lay.b["led_window"]
    x0, z1 = lay.board_xz(u0, v0)
    holes.append(box(x0, x0 + wu, -P.LID_T + P.LIGHT_WINDOW_SKIN, 0.1, z1 - wv, z1))
    lid = lay.place(cut(lid, holes))
    label_x = lay.place_x((lay.ux0 + lay.ux1) / 2)
    label_w = lay.ux1 - lay.ux0 - 6.0
    return lid - label_solid(label, label_x, H * 0.45, label_w, -P.LID_T)


def print_pose(part: Part) -> Part:
    """Outer face on the build plate."""
    rotated = Rot(X=90) * part
    bb = rotated.bounding_box()
    return Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * rotated


if __name__ == "__main__":
    lid = build_lid("dwm", "A1")
    print(lid.bounding_box(), round(lid.volume / 1000, 1), "cm3")
