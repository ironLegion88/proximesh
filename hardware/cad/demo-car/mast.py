"""BU03 mast: U-channel bolted to the rear wall, holding the BU03-Kit upright on two standoffs.

The BU03-Kit's header side faces the plate and its components face rearward. Two standoffs
from the plate meet the PCB back at its mounting holes; an M2 x 8 socket screw goes through
each hole from the outside into a pilot in the standoff. A pad at the standoff height supports
the antenna end between the header rows. The side ribs and a fence above the top edge locate
the PCB, all outside its outline and clear of the header rows. The gap behind the PCB holds
the header pins and the Dupont plugs on them; the three leads bend at the plate, run down the
channel behind the snap lips (all below the PCB) and leave through the slot above the deck.
The only metal near the antenna is the two M2 screws (see the clearance checks); the four M3
screws sit at the bottom of the mast. Prints lying on the plate (the face that bears on the
rear wall), no supports.
"""

from build123d import Polygon, Pos, Rot, extrude

import params as P
from common import box, cyl_x, export_part, on_bed

PLATE_X1 = P.MAST_X0                       # face against the rear wall
PLATE_X0 = P.MAST_X0 - P.MAST_PLATE_T
RIB_X0 = PLATE_X0 - P.MAST_DEPTH           # rear edge of the ribs
RIB_IN = P.BU03_W / 2 + P.BU03_FIT         # rib inner face (side fences)
HALF = RIB_IN + P.MAST_RIB_T               # outer half width
LIP_X = PLATE_X0 - P.MAST_LEAD_POCKET      # rear face of the snap lips
CLIP_Z = (52.0, 69.0, 86.0)                # snap lip centres, all below the PCB


def lip(z_c, side):
    """Snap lip on a rib, 45 degree underside (towards the plate)."""
    s = side
    reach, t = 4.0, 1.2
    pts = [(LIP_X, s * RIB_IN), (LIP_X, s * (RIB_IN - reach)), (LIP_X + t, s * (RIB_IN - reach)),
           (LIP_X + t + reach, s * RIB_IN)]
    prof = Polygon(*pts, align=None)
    return Pos(0, 0, z_c - 4.0) * extrude(prof, amount=8.0)


def standoffs():
    """The two BU03 standoffs, from the plate to the PCB back at the mounting holes."""
    out = []
    for u, v in P.BU03_HOLES:
        y, z = P.bu03_to_car(u, v)
        out.append(cyl_x(y, z, P.BU03_X_BACK, PLATE_X0 + 0.01, P.BU03_STANDOFF_D))
    return out


def build():
    z0, z1 = P.MAST_Z0, P.MAST_Z1
    m = box(PLATE_X0, PLATE_X1, -HALF, HALF, z0, z1)
    for s in (-1, 1):
        ya, yb = sorted((s * RIB_IN, s * HALF))
        m += box(RIB_X0, PLATE_X0 + 0.01, ya, yb, z0, z1)
        for zc in CLIP_Z:
            m += lip(zc, s)
    for so in standoffs():
        m += so
    # ribs cut back below the USB edge so the USB-C cable plugs (with their position allowance) pass them
    x_in = P.BU03_X_BACK - P.BU03_T - P.BU03_USB_Y + P.BU03_USB_PLUG[1] / 2 + P.BU03_USB_CLEAR
    z_low = P.BU03_PCB_BOT - P.BU03_USB_PROUD - P.BU03_USB_PLUG[2] - P.BU03_USB_CLEAR
    for s in (-1, 1):
        ya, yb = sorted((s * RIB_IN, s * (HALF + 1.0)))
        m -= box(RIB_X0 - 1.0, x_in, ya, yb, z_low, P.BU03_PCB_BOT)
    # support pad behind the antenna end, at the standoff height, continued up into the top fence
    u0, u1, v0, v1 = P.BU03_PAD
    ya, _ = P.bu03_to_car(u0, v0)
    yb, zb = P.bu03_to_car(u1, v1)
    m += box(P.BU03_X_BACK, PLATE_X0 + 0.01, ya, yb, zb, z1)
    # top fence over the PCB's top edge, notched behind the PCB plane around the antenna overhang
    fence = box(RIB_X0, PLATE_X0 + 0.01, -RIB_IN - 0.01, RIB_IN + 0.01, P.BU03_PCB_TOP + P.BU03_FIT, z1)
    ant_half = P.BU03_ANT_W / 2 + 0.5
    m += fence - box(RIB_X0 - 1, P.BU03_X_BACK, -ant_half, ant_half, P.BU03_PCB_TOP, z1 + 1)
    # M2 pilots in the standoffs
    for u, v in P.BU03_HOLES:
        y, z = P.bu03_to_car(u, v)
        m -= cyl_x(y, z, P.BU03_X_BACK - 1, P.BU03_X_BACK + P.BU03_PILOT_DEPTH, P.M2_PILOT)
    # window in the plate behind the PCB (above the standoffs), lead slot above the deck, mast screws
    hole_z = max(P.bu03_to_car(u, v)[1] for u, v in P.BU03_HOLES)
    m -= box(PLATE_X0 - 1, PLATE_X1 + 1, -12, 12, hole_z + P.BU03_STANDOFF_D / 2 + 4.0, P.BU03_PCB_TOP - 6)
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
