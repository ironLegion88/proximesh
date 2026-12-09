"""Deck: closes the body, carries the car controller board, the switches and the lead ports.

Prints flat, top face up (standoffs up), no supports. The lattice under the board follows
the X-truss look of the reference rover's top cap.
"""

import math

from build123d import Kind, Pos, Rectangle, Rot, RectangleRounded, offset

import params as P
from common import box, cyl_z, export_part, inset, on_bed, prism
from body import outline


def lattice():
    """Triangular windows under the board, separated by an X truss and centre ribs."""
    hx, hy, rib = 40.0, 26.0, 5.0
    region = Rectangle(2 * hx, 2 * hy)
    ribs = Rectangle(2 * hx + 10, rib) + Rectangle(rib, 2 * hy + 10)
    ang = math.degrees(math.atan2(hy, hx))
    diag = math.hypot(hx, hy) * 2 + 10
    ribs += Rot(0, 0, ang) * Rectangle(diag, rib) + Rot(0, 0, -ang) * Rectangle(diag, rib)
    windows = region - ribs
    windows = inset(windows, 1.0)
    windows = offset(offset(windows, amount=-1.5, kind=Kind.ARC), amount=1.5, kind=Kind.ARC)
    return windows


def build():
    o = outline()
    deck = prism(o, P.DECK_Z0, P.DECK_Z1)
    cx = P.BOARD_FRONT_X - P.BOARD_L / 2
    deck -= prism(Pos(cx, 0) * lattice(), P.DECK_Z0 - 1, P.DECK_Z1 + 1)
    # board standoffs with inserts from the top
    for hx, hy in P.BOARD_HOLES:
        x, y = P.board_to_car(hx, hy)
        deck += cyl_z(x, y, P.DECK_Z0, P.BOARD_Z0, P.STANDOFF_D)
    for hx, hy in P.BOARD_HOLES:
        x, y = P.board_to_car(hx, hy)
        deck -= cyl_z(x, y, P.BOARD_Z0 - P.INSERT_DEPTH, P.BOARD_Z0 + 1, P.INSERT_HOLE)
    # screws into the body
    for x, y in P.DECK_SCREWS:
        deck -= cyl_z(x, y, P.DECK_Z0 - 1, P.DECK_Z1 + 1, P.M3_CLEAR)
    # motor lead pass-throughs at the four corners, balance lead ports on both sides
    for (x0, x1, a0, a1) in (P.FRONT_SLOT, P.REAR_SLOT, P.BAL_SLOT):
        for s in (-1, 1):
            ya, yb = sorted((s * a0, s * a1))
            w, h = x1 - x0, yb - ya
            slot = Pos((x0 + x1) / 2, (ya + yb) / 2) * RectangleRounded(w, h, min(w, h) / 2 - 0.01)
            deck -= prism(slot, P.DECK_Z0 - 1, P.DECK_Z1 + 1)
    x, y = P.MAIN_SW_POS
    if P.MAIN_SW_TYPE == "rocker":
        # main switch (rocker): cut-out with the deck thinned from below for the snap clips
        ay, ax = P.MAIN_SW_RECT
        deck -= box(x - ax / 2, x + ax / 2, y - ay / 2, y + ay / 2, P.DECK_Z0 - 1, P.DECK_Z1 + 1)
        thin = P.DECK_T - P.MAIN_SW_PANEL_T
        if thin > 0:
            deck -= box(x - ax / 2 - 2.5, x + ax / 2 + 2.5, y - ay / 2 - 2.5, y + ay / 2 + 2.5,
                        P.DECK_Z0 - 1, P.DECK_Z0 + thin)
    else:
        # main switch (toggle): same hole as the kill switch
        deck -= cyl_z(x, y, P.DECK_Z0 - 1, P.DECK_Z1 + 1, P.KILL_SW_HOLE)
    # motor kill switch (toggle)
    x, y = P.KILL_SW_POS
    deck -= cyl_z(x, y, P.DECK_Z0 - 1, P.DECK_Z1 + 1, P.KILL_SW_HOLE)
    return deck


def print_pose(part):
    return on_bed(part)


if __name__ == "__main__":
    d = build()
    print("volume cm3", round(d.volume / 1000, 1), d.bounding_box())
    export_part("deck", d, print_pose(d))
