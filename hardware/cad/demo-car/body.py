"""Chassis body: open tub with motor cradles, battery bay, deck columns and mast piers.

Prints upright (floor on the bed), no supports. The motor gearboxes sit in pockets in the
side walls behind a thin skin with a hole for the shaft, so the skin is the outward stop.
"""

from build123d import Pos, RectangleRounded

import params as P
from common import (box, chamfered_outline, cut_all, cyl_x, cyl_y, cyl_z, export_part, fuse_all,
                    inset, on_bed, prism)


def outline():
    return chamfered_outline(P.BODY_X0, P.BODY_X1, P.HALF_W, P.CORNER_CHAMFER)


def cradle(cx, side):
    """Supports, side cheeks and clamp bosses for the motor at axle X = cx on one side."""
    s = side
    wall_in = P.HALF_W - P.WALL_T
    half = P.GB_W / 2 + P.MOTOR_FIT
    cheek = 2.2
    parts = []
    can_end = P.GB_FACE_Y - P.GB_LEN - P.CAN_LEN
    for y0, y1 in ((wall_in - 2.4, wall_in + 0.01), (can_end + 1.0, can_end + 3.4)):
        ya, yb = sorted((s * y0, s * y1))
        parts.append(box(cx - half - cheek, cx + half + cheek, ya, yb, P.FLOOR_Z1 - 0.01, P.MOTOR_Z0))
        for sx in (-1, 1):
            xa, xb = sorted((cx + sx * half, cx + sx * (half + cheek)))
            parts.append(box(xa, xb, ya, yb, P.FLOOR_Z1 - 0.01, P.AXLE_Z))
    for sx in (-1, 1):
        bx = cx + sx * P.CLAMP_SCREW_DX
        parts.append(cyl_z(bx, s * P.CLAMP_Y, P.FLOOR_Z1 - 0.01, P.BOSS_TOP, P.CLAMP_BOSS_D))
        ya, yb = sorted((s * P.CLAMP_Y, s * (wall_in + 0.01)))
        parts.append(box(bx - 1.2, bx + 1.2, ya, yb, P.FLOOR_Z1 - 0.01, P.BOSS_TOP - 1.0))
    return parts


def cradle_cuts(cx, side):
    s = side
    half = P.GB_W / 2 + P.MOTOR_FIT
    wall_in = P.HALF_W - P.WALL_T
    ya, yb = sorted((s * (wall_in - 0.5), s * (P.HALF_W - P.SKIN_T)))
    cuts = [box(cx - half, cx + half, ya, yb, P.MOTOR_Z0 - P.MOTOR_FIT, P.MOTOR_Z1 + P.MOTOR_FIT)]
    cuts.append(cyl_y(cx, P.AXLE_Z, s * (P.HALF_W - P.SKIN_T - 0.5), s * (P.HALF_W + 1.0),
                      P.GB_FACE_HOLE))
    for sx in (-1, 1):
        bx = cx + sx * P.CLAMP_SCREW_DX
        cuts.append(cyl_z(bx, s * P.CLAMP_Y, P.BOSS_TOP - 10.0, P.BOSS_TOP + 1.0, P.M2_PILOT))
    return cuts


def battery_guides():
    """Guides around the battery footprint. The pack's leads leave one 70 x 25 face at a corner, so the
    front and rear faces get a stop in the middle only and their corners stay open; the side faces get a
    guide at each corner."""
    hx = P.BAT_ALONG_X / 2 + P.BAT_CLEAR
    hy = P.BAT_ALONG_Y / 2 + P.BAT_CLEAR
    t, leg, h, stop_w = 1.6, 8.0, 6.0, 16.0
    z0, z1 = P.FLOOR_Z1 - 0.01, P.FLOOR_Z1 + h
    out = []
    for sx in (-1, 1):
        xa, xb = sorted((sx * hx, sx * (hx + t)))
        out.append(box(xa, xb, -stop_w / 2, stop_w / 2, z0, z1))  # front or rear stop, middle of the face
        for sy in (-1, 1):
            xa, xb = sorted((sx * (hx - leg), sx * (hx + t)))
            ya, yb = sorted((sy * hy, sy * (hy + t)))
            out.append(box(xa, xb, ya, yb, z0, z1))
    return out


def deck_supports(z0=None, z1=None):
    """Front corner columns and rear piers carrying the deck inserts and the mast inserts, from z0 to z1
    (default: from the floor to the body rim)."""
    z0 = P.FLOOR_Z1 - 0.01 if z0 is None else z0
    z1 = P.BODY_Z1 if z1 is None else z1
    out = []
    for x, y in P.DECK_SCREWS:
        if x > 0:
            out.append(cyl_z(x, y, z0, z1, P.DECK_COLUMN_D))
            ya, yb = sorted((y, (P.HALF_W - 0.5) * (1 if y > 0 else -1)))
            out.append(box(x - 1.5, x + 1.5, ya, yb, z0, z1))
    x_in = P.BODY_X0 + P.WALL_T - 0.01
    for sy in (-1, 1):
        ya, yb = sorted((sy * 6.0, sy * 26.0))
        out.append(box(x_in, x_in + P.REAR_PIER_D + 0.01, ya, yb, z0, z1))
    return out


def insert_holes():
    out = []
    for x, y in P.DECK_SCREWS:
        out.append(cyl_z(x, y, P.BODY_Z1 - P.INSERT_DEPTH, P.BODY_Z1 + 1, P.INSERT_HOLE))
    for sy in (-1, 1):
        for z in P.MAST_SCREWS_Z:
            out.append(cyl_x(sy * P.MAST_SCREWS_Y, z, P.BODY_X0 - 1,
                             P.BODY_X0 + P.INSERT_DEPTH + 0.5, P.INSERT_HOLE))
    return out


def floor_cuts():
    out = []
    for sy in (-1, 1):
        y0 = P.BAT_ALONG_Y / 2 + P.BAT_CLEAR + 0.75
        ya, yb = sorted((sy * y0, sy * (y0 + P.STRAP_T)))
        out.append(box(-P.STRAP_W / 2, P.STRAP_W / 2, ya, yb, P.FLOOR_Z0 - 1, P.FLOOR_Z1 + 1))
    windows = [RectangleRounded(40.0, 52.0, 6.0)]                       # under the battery
    x0 = P.AXLE_X + P.GB_W / 2 + P.MOTOR_FIT + 3.0                           # front bay
    x1 = P.BODY_X1 - P.WALL_T - 3.0
    windows.append(Pos((x0 + x1) / 2, 0) * RectangleRounded(x1 - x0, 60.0, 3.0))
    can_end = P.GB_FACE_Y - P.GB_LEN - P.CAN_LEN
    for cx in (P.AXLE_X, -P.AXLE_X):                                         # under the encoders
        windows.append(Pos(cx, 0) * RectangleRounded(14.0, 2 * (can_end - 1.0), 3.0))
    for w in windows:
        out.append(prism(w, P.FLOOR_Z0 - 1, P.FLOOR_Z1 + 1))
    return out


def build():
    o = outline()
    shell = prism(o, P.FLOOR_Z0, P.BODY_Z1) - prism(inset(o, P.WALL_T), P.FLOOR_Z1, P.BODY_Z1 + 1)
    adds = []
    for cx in (P.AXLE_X, -P.AXLE_X):
        for side in (1, -1):
            adds += cradle(cx, side)
    adds += battery_guides()
    adds += deck_supports()
    body = fuse_all([shell] + adds)
    body = body & prism(o, P.FLOOR_Z0, P.BODY_Z1)
    cuts = []
    for cx in (P.AXLE_X, -P.AXLE_X):
        for side in (1, -1):
            cuts += cradle_cuts(cx, side)
    cuts += insert_holes()
    cuts += floor_cuts()
    return cut_all(body, cuts)


def print_pose(part):
    return on_bed(part)


if __name__ == "__main__":
    b = build()
    print("volume cm3", round(b.volume / 1000, 1), b.bounding_box())
    export_part("body", b, print_pose(b))
