"""Motor clamp: saddle over the N20 gearbox and the start of the can, two M2 screws.

Adapted from the reference rover's flat motor holder. The pocket is CLAMP_SQUEEZE shallower
than the motor, so tightening the screws preloads the gearbox against the cradle. Prints
on its side (profile on the bed), no supports. Four identical clamps.
"""

from build123d import Polygon, Pos, Rot, extrude

import params as P
from common import box, cyl_z, export_part, on_bed


def build(cx=0.0, side=1, seated=True):
    """Clamp over the motor at axle X = cx; seated=True puts the ears on the bosses."""
    z0 = P.BOSS_TOP if seated else P.BOSS_TOP + P.CLAMP_SQUEEZE
    pocket_half = P.GB_W / 2 + 0.15
    hump_half = pocket_half + P.CLAMP_SIDE_T
    ear_half = P.CLAMP_SCREW_DX + P.CLAMP_BOSS_D / 2
    top = z0 + (P.CLAMP_TOP - P.BOSS_TOP)
    ch = 1.2
    # XZ profile, extruded along the motor axis
    pts = [(-ear_half, z0), (ear_half, z0), (ear_half, z0 + P.CLAMP_EAR_T),
           (hump_half, z0 + P.CLAMP_EAR_T), (hump_half, top - ch), (hump_half - ch, top),
           (-hump_half + ch, top), (-hump_half, top - ch), (-hump_half, z0 + P.CLAMP_EAR_T),
           (-ear_half, z0 + P.CLAMP_EAR_T)]
    prof = Polygon(*pts, align=None)
    solid = Rot(90, 0, 0) * extrude(prof, amount=P.CLAMP_W / 2, both=True)   # XY -> XZ
    pocket_top = z0 + (P.CLAMP_POCKET_TOP - P.BOSS_TOP)
    solid -= box(-pocket_half, pocket_half, -P.CLAMP_W, P.CLAMP_W, z0 - 1, pocket_top)
    ch_c = P.CLAMP_CORNER
    hw = P.CLAMP_W / 2
    for sx in (-1, 1):
        solid -= cyl_z(sx * P.CLAMP_SCREW_DX, 0, z0 - 1, top + 1, P.M2_CLEAR)
        for sy in (-1, 1):
            tri = Polygon((sx * ear_half, sy * (hw - ch_c)), (sx * (ear_half + 1), sy * (hw - ch_c)),
                          (sx * (ear_half + 1), sy * (hw + 1)), (sx * (ear_half - ch_c - 1), sy * (hw + 1)),
                          (sx * (ear_half - ch_c), sy * hw), align=None)
            solid -= Pos(0, 0, z0 - 1) * extrude(tri, amount=top - z0 + 2)
    return Pos(cx, side * P.CLAMP_Y, 0) * solid


def print_pose(part):
    # lay the clamp on its side: the motor axis (Y) becomes vertical
    return on_bed(Rot(90, 0, 0) * part)


if __name__ == "__main__":
    c = build()
    print("volume cm3", round(c.volume / 1000, 2), c.bounding_box())
    export_part("motor_clamp", c, print_pose(c))
