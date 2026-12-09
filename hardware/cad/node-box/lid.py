"""Lid (front) of the Glyph node box.

Carries the 2.8 in TFT (glass in a pocket behind a window, four M2 screws into bosses), the keys board (four M2
screws into bosses, switches toward the lid), four key caps in guide holes, a 0.6 mm light window over the status
LED and the engraved role label. Fastened by four M3 screws from below into heat-set inserts: two bosses over the
base's bay pillars and two columns that clamp the carrier's right corners. Two snap tabs hold the left end.

Modelled in the assembly frame (face up); out/ STL files are turned face down for printing, no supports.

Run directly:  python lid.py ["LABEL"]   writes out/lid_<label>.step and .stl
"""

import sys
from pathlib import Path

from build123d import Align, Axis, Circle, FontStyle, Pos, Rectangle, RectangleRounded, Rot, Text, export_step, export_stl, extrude

import params as P
from common import box, cyl, plan, prism_xz
from components import tft_hole_xy

FLAT_KEYS = ("UP", "DOWN", "BACK")  # caps carrying a symbol get an anti-rotation flat on their -X side


def d_shape(radius, flat_dist):
    """Circle with the part beyond x < -flat_dist removed (a 'D')."""
    return Circle(radius) - Pos(-flat_dist - radius, 0) * Rectangle(2 * radius, 2 * radius + 2)


def cap_hole_face(name):
    r = P.CAP_HOLE_D / 2
    if name in FLAT_KEYS:
        return d_shape(r, P.CAP_D / 2 - P.CAP_FLAT + P.CAP_CLEAR)
    return Circle(r)


def _body():
    outer = plan(P.WALL, P.Z_SPLIT, P.FACE_Z)
    outer = outer.chamfer(P.FACE_CHAMFER, None, outer.edges().group_by(Axis.Z)[-1])
    part = outer - plan(0.0, P.Z_SPLIT - 1.0, P.LID_UNDER_Z)
    part = part - plan(P.TONGUE_T + P.RABBET_GAP, P.Z_SPLIT - 1.0, P.Z_SPLIT + P.TONGUE_H + P.TONGUE_TOP_GAP)
    return part


def _screen(part):
    """Window over the visible area with a 0.8 mm bevel on the face, and the glass pocket behind it."""
    x0, y0 = P.tft_xy(P.TFT_VA_FAR, (P.TFT_W - P.TFT_VA_W) / 2)
    cx, cy = x0 + P.TFT_VA_L / 2, y0 + P.TFT_VA_W / 2
    part = part - Pos(cx, cy, P.LID_UNDER_Z - 1.0) * extrude(RectangleRounded(P.TFT_VA_L, P.TFT_VA_W, 1.0), P.LID_T + 2.0)
    c = 0.8
    bevel = Pos(cx, cy, P.FACE_Z + 0.01) * extrude(
        RectangleRounded(P.TFT_VA_L + 2 * (c + 0.01), P.TFT_VA_W + 2 * (c + 0.01), 1.0 + c), amount=-(c + 0.01), taper=45
    )
    part = part - bevel
    gx0, gy0 = P.tft_xy(P.TFT_GLASS_FAR, 0.0)
    k = P.GLASS_CLEAR
    part = part - box(gx0 - k, gx0 + P.TFT_GLASS_L + k, gy0 - k, gy0 + P.TFT_GLASS_W + k, P.LID_UNDER_Z - 1.0, P.GLASS_FRONT_Z)
    return part


def _tft_bosses(part):
    # bosses stop short of the glass envelope (plus its clearance) so a long glass cannot land on them
    gx0, gy0 = P.tft_xy(P.TFT_GLASS_FAR, 0.0)
    k = P.GLASS_CLEAR
    glass = box(gx0 - k, gx0 + P.TFT_GLASS_L + k, gy0 - k, gy0 + P.TFT_GLASS_W + k, P.TFT_PCB_FRONT_Z - 1.0, P.LID_UNDER_Z + 1.0)
    for x, y in tft_hole_xy():
        part = part + (cyl(x, y, P.TFT_PCB_FRONT_Z, P.LID_UNDER_Z + 0.01, P.TFT_BOSS_D) - glass)
        part = part - cyl(x, y, P.TFT_PCB_FRONT_Z - 1.0, P.FACE_Z - 0.6, P.M2_PILOT_D)
    return part


def _keys_bosses(part):
    zt = P.KEYS_PCB_TOP_Z
    keep = None
    s = P.SW_BODY / 2 + P.MIN_CLEAR
    for kx, ky in P.KEYS.values():
        x, y = P.keys_xy(kx, ky)
        k = box(x - s, x + s, y - s, y + s, zt - 1.0, zt + P.SW_BODY_H + P.MIN_CLEAR)
        k = k + cyl(x, y, zt - 1.0, P.LID_UNDER_Z + 0.02, P.CAP_FLANGE_D + 2 * P.MIN_CLEAR)
        keep = k if keep is None else keep + k
    lx, ly = P.keys_xy(*P.LED_XY)
    keep = keep + cyl(lx, ly, zt - 1.0, P.LID_UNDER_Z + 0.02, P.LED_POCKET_D + 2 * P.MIN_CLEAR)
    for hx, hy in P.KEYS_HOLES:
        x, y = P.keys_xy(hx, hy)
        boss = cyl(x, y, zt, P.LID_UNDER_Z + 0.01, P.KEYS_BOSS_D) - keep
        part = part + boss
        part = part - cyl(x, y, zt - 1.0, P.FACE_Z - 0.6, P.M2_PILOT_D)
    return part


def _lid_screw_bosses(part):
    for s in P.LID_SCREWS:
        x, y = s["xy"]
        if s["kind"] == "bay":
            z0, d = P.Z_SPLIT, P.BAY_BOSS_D
        else:
            z0, d = P.CARRIER_TOP_Z + P.COLUMN_GAP, P.LID_COLUMN_D
        part = part + cyl(x, y, z0, P.LID_UNDER_Z + 0.01, d)
        part = part - cyl(x, y, z0 - 1.0, z0 + P.INSERT_M3_LID_L + 2.0, P.INSERT_M3_D)
    return part


def _keys_and_led(part):
    for name, (kx, ky) in P.KEYS.items():
        x, y = P.keys_xy(kx, ky)
        part = part - Pos(x, y, P.LID_UNDER_Z - 1.0) * extrude(cap_hole_face(name), P.LID_T + 2.0)
    lx, ly = P.keys_xy(*P.LED_XY)
    part = part - cyl(lx, ly, P.LID_UNDER_Z - 1.0, P.FACE_Z - P.LED_SKIN, P.LED_POCKET_D)
    # faint ring on the face around the light window (outside the pocket, 0.2 deep)
    r0 = P.LED_POCKET_D / 2 + 0.6
    ring = cyl(lx, ly, P.FACE_Z - 0.2, P.FACE_Z + 1.0, 2 * (r0 + 0.5)) - cyl(lx, ly, P.FACE_Z - 1.0, P.FACE_Z + 2.0, 2 * r0)
    return part - ring


def label_sketch(label):
    return Text(label, font_size=P.LABEL_SIZE, font=P.LABEL_FONT, font_style=FontStyle.BOLD, align=(Align.CENTER, Align.CENTER))


def _label(part, label):
    x0, _ = P.tft_xy(P.TFT_VA_FAR, 0)
    cx = x0 + P.TFT_VA_L / 2
    cy = ((P.TFT_Y0 - P.GLASS_CLEAR) + (-P.WALL + P.FACE_CHAMFER)) / 2
    txt = label_sketch(label)
    w = txt.bounding_box().size.X
    if w > P.TFT_VA_L - 4.0:
        raise ValueError(f"label '{label}' is {w:.1f} mm wide; shorten it or reduce LABEL_SIZE")
    return part - Pos(cx, cy, P.FACE_Z - P.LABEL_DEPTH) * extrude(txt, P.LABEL_DEPTH + 0.2)


def _snap_tabs(part):
    """Flexible tabs on the left end; their 45 degree catches click into grooves in the base's left wall."""
    x0, x1 = 0.15, 0.15 + P.SNAP_TAB_T
    zr = P.Z_SPLIT + P.TONGUE_H + P.TONGUE_TOP_GAP
    zc = P.Z_SPLIT - P.SNAP_TAB_L + 1.5
    c = P.SNAP_CATCH
    for yc in P.SNAP_TABS_Y:
        y0, y1 = yc - P.SNAP_TAB_W / 2, yc + P.SNAP_TAB_W / 2
        part = part + box(x0, x1, y0, y1, P.Z_SPLIT - P.SNAP_TAB_L, zr + 1.0)
        part = part + box(-0.3, x1, y0, y1, zr, zr + 1.0)
        part = part + prism_xz([(x0 + 0.01, zc - c), (x0 - c, zc), (x0 + 0.01, zc + c)], y0, y1)
    return part


def make_lid_blank():
    """Lid without the role label (the five role lids differ only by the label)."""
    P.check()
    part = _body()
    part = _screen(part)
    part = _tft_bosses(part)
    part = _keys_bosses(part)
    part = _lid_screw_bosses(part)
    part = _keys_and_led(part)
    part = _snap_tabs(part)
    return part


def add_label(blank, label):
    return _label(blank, label)


def make_lid(label=None):
    label = label if label is not None else P.LABEL
    return add_label(make_lid_blank(), label)


def print_pose(part):
    """Face down on the bed, origin at the bed."""
    flipped = Rot(180, 0, 0) * part
    return Pos(0, 0, -flipped.bounding_box().min.Z) * flipped


def slug(label):
    return label.lower().replace(" ", "")


def export(part, label, out_dir, step=True):
    out_dir = Path(out_dir)
    out_dir.mkdir(exist_ok=True)
    name = f"lid_{slug(label)}"
    if step:
        export_step(part, str(out_dir / f"{name}.step"))
    export_stl(print_pose(part), str(out_dir / f"{name}.stl"), tolerance=0.01, angular_tolerance=0.15)
    return name


if __name__ == "__main__":
    lab = sys.argv[1] if len(sys.argv) > 1 else P.LABEL
    lid = make_lid(lab)
    print(f"lid '{lab}': volume {lid.volume / 1000:.1f} cm3, valid {lid.is_valid}")
    export(lid, lab, Path(__file__).parent / "out")
