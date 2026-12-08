"""Optional top cover: lattice roof over the car controller board on four posts.

The board's own M3 screws hold it: replace the four M3 x 8 board screws with M3 x 25,
which pass through the roof and posts, the board, and into the standoff inserts. The
sides stay open for the motor leads, the BU03 lead and the USB-C plug; the ARM button
is reached through the lattice, or through a dedicated hole when ARM_BUTTON is set.
Prints roof down, posts up, no supports. The car runs without it.
"""

from build123d import Pos, RectangleRounded, Rot

import params as P
from common import cut_all, cyl_z, export_part, fuse_all, on_bed, prism
from deck import lattice


def build():
    cx = P.BOARD_FRONT_X - P.BOARD_L / 2
    outline = Pos(cx, 0) * RectangleRounded(P.BOARD_L, P.BOARD_W, P.BOARD_R)
    roof = prism(outline, P.COVER_Z0, P.COVER_Z1)
    posts = []
    holes = [prism(Pos(cx, 0) * lattice(), P.COVER_Z0 - 1, P.COVER_Z1 + 1)]
    for hx, hy in P.BOARD_HOLES:
        x, y = P.board_to_car(hx, hy)
        posts.append(cyl_z(x, y, P.BOARD_Z1, P.COVER_Z0 + 0.01, P.COVER_POST_D))
        holes.append(cyl_z(x, y, P.BOARD_Z1 - 1, P.COVER_Z1 + 1, P.M3_CLEAR))
        if P.COVER_CBORE > 0:
            holes.append(cyl_z(x, y, P.COVER_Z1 - P.COVER_CBORE, P.COVER_Z1 + 1, P.M3_HEAD_D + 0.4))
    if P.ARM_BUTTON is not None:
        x, y = P.board_to_car(*P.ARM_BUTTON)
        holes.append(cyl_z(x, y, P.COVER_Z0 - 1, P.COVER_Z1 + 1, P.ARM_HOLE_D))
    return cut_all(fuse_all([roof] + posts), holes)


def print_pose(part):
    return on_bed(Rot(180, 0, 0) * part)


if __name__ == "__main__":
    c = build()
    print("volume cm3", round(c.volume / 1000, 2), c.bounding_box(), "cbore", P.COVER_CBORE)
    export_part("cover", c, print_pose(c))
