"""BU03 mast: U-channel bolted to the rear wall, holding the BU03-Kit upright.

The BU03-Kit slides down two grooves from the top until its lower edge rests on the
groove ends; two 1.75 mm filament pins through the ribs above its upper corners stop it
from rising. Nothing metallic is near the antenna: the four M3 screws sit at the bottom of
the mast, more than 100 mm below the antenna. The three-wire lead runs down the channel
behind the snap lips and leaves through the slot above the deck. Prints lying on the
plate (the face that bears on the rear wall), no supports.
"""

from build123d import Polygon, Pos, Rot, extrude

import params as P
from common import box, cyl_x, cyl_y, export_part, on_bed

PLATE_X1 = P.MAST_X0                       # face against the rear wall
PLATE_X0 = P.MAST_X0 - P.MAST_PLATE_T
RIB_X0 = PLATE_X0 - P.MAST_DEPTH           # rear edge of the ribs
HALF = P.BU03_W / 2 + 0.25 + 1.6           # outer half width
RIB_IN = P.BU03_W / 2 + 0.25 - P.BU03_GRIP  # rib inner face
GROOVE_X = (P.BU03_X_BACK - P.BU03_T - 0.2, P.BU03_X_BACK + 0.2)
CLIP_Z = (52.0, 72.0, 92.0)


def lip(z_c, side):
    """Snap lip at the rear edge of a rib, 45 degree underside (towards the plate)."""
    s = side
    reach, t = 4.0, 1.2
    pts = [(RIB_X0, s * RIB_IN), (RIB_X0, s * (RIB_IN - reach)), (RIB_X0 + t, s * (RIB_IN - reach)),
           (RIB_X0 + t + reach, s * RIB_IN)]
    prof = Polygon(*pts, align=None)
    return Pos(0, 0, z_c - 4.0) * extrude(prof, amount=8.0)


def build():
    z0, z1 = P.MAST_Z0, P.MAST_Z1
    m = box(PLATE_X0, PLATE_X1, -HALF, HALF, z0, z1)
    for s in (-1, 1):
        ya, yb = sorted((s * RIB_IN, s * HALF))
        m += box(RIB_X0, PLATE_X0 + 0.01, ya, yb, z0, z1)
        for zc in CLIP_Z:
            m += lip(zc, s)
    # grooves for the BU03 PCB edges, open at the top, closed below the PCB
    for s in (-1, 1):
        ya, yb = sorted((s * (RIB_IN - 0.5), s * (P.BU03_W / 2 + 0.25)))
        m -= box(GROOVE_X[0], GROOVE_X[1], ya, yb, P.BU03_PCB_BOT, z1 + 1)
        # filament pin hole above the PCB corner
        m -= cyl_y((GROOVE_X[0] + GROOVE_X[1]) / 2, P.BU03_PCB_TOP + 1.3,
                   s * (RIB_IN - 0.5), s * (HALF + 0.5), P.PIN_HOLE)
    # window in the plate behind the PCB, lead slot above the deck, mast screws
    m -= box(PLATE_X0 - 1, PLATE_X1 + 1, -12, 12, P.BU03_PCB_BOT + 6, P.BU03_PCB_TOP - 6)
    m -= box(PLATE_X0 - 1, PLATE_X1 + 1, -5.5, 5.5, P.DECK_Z1 + 1.0, P.DECK_Z1 + 9.0)
    z_w0, z_w1 = P.DECK_Z1 + 14.0, P.BU03_PCB_BOT - 6.0      # windows in the column
    n = max(1, round((z_w1 - z_w0) / 22.0))
    step = (z_w1 - z_w0) / n
    for i in range(n):
        m -= box(PLATE_X0 - 1, PLATE_X1 + 1, -11, 11, z_w0 + i * step + 2.0, z_w0 + (i + 1) * step - 2.0)
    for s in (-1, 1):
        for z in P.MAST_SCREWS_Z:
            m -= cyl_x(s * P.MAST_SCREWS_Y, z, PLATE_X0 - 1, PLATE_X1 + 1, P.M3_CLEAR)
    return m


def print_pose(part):
    # plate face (vehicle +X side) on the bed: vehicle -X becomes print +Z
    return on_bed(Rot(0, 90, 0) * part)


if __name__ == "__main__":
    m = build()
    print("volume cm3", round(m.volume / 1000, 2), m.bounding_box())
    export_part("mast", m, print_pose(m))
