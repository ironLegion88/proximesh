"""Deck spacer: a frame between the body rim and the deck that lifts the deck by DECK_SPACER_H.

It gives the encoder boards, their plugs and cables room above the motors without reprinting the body. The
frame repeats the body's top: the outer wall, the two front screw columns with their ribs and the two rear
piers, with M3 clearance holes where the body has its deck inserts. The four deck screws (M3 x 12 for a 5 mm
spacer) pass through the deck and the spacer into those inserts. Prints flat, no supports.
"""

import params as P
from body import deck_supports, outline
from common import cut_all, cyl_z, export_part, fuse_all, inset, on_bed, prism


def build():
    z0, z1 = P.BODY_Z1, P.DECK_Z0
    o = outline()
    rim = prism(o, z0, z1) - prism(inset(o, P.WALL_T), z0 - 1, z1 + 1)
    frame = fuse_all([rim] + deck_supports(z0, z1)) & prism(o, z0, z1)
    holes = [cyl_z(x, y, z0 - 1, z1 + 1, P.M3_CLEAR) for x, y in P.DECK_SCREWS]
    return cut_all(frame, holes)


def print_pose(part):
    return on_bed(part)


if __name__ == "__main__":
    s = build()
    print("volume cm3", round(s.volume / 1000, 2), s.bounding_box())
    export_part("deck_spacer", s, print_pose(s))
