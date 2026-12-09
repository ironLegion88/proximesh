"""Bought parts modelled as simple solids for fit and interference checks (not printed).

All solids are in vehicle coordinates (X forward, Y left, Z up, floor at Z = 0).
"""

from build123d import Plane, Pos, RectangleRounded, mirror

import params as P
from common import box, cyl_y, cyl_z, prism


def d_shaft(y0, y1, x, z, sign):
    """D-shaped shaft along Y with the flat facing down (-Z)."""
    s = cyl_y(x, z, y0, y1, P.SHAFT_D)
    flat_z = z - (P.SHAFT_FLAT - P.SHAFT_D / 2.0)
    return s - box(x - 2, x + 2, min(y0, y1) - 1, max(y0, y1) + 1, z - 3, flat_z)


def motor(cx, side):
    """N20 encoder motor at axle X = cx; side = +1 (left, gearbox at +Y) or -1."""
    z = P.AXLE_Z
    y_face = P.GB_FACE_Y
    gb = box(cx - P.GB_W / 2, cx + P.GB_W / 2, y_face - P.GB_LEN, y_face,
             P.MOTOR_Z0, P.MOTOR_Z1)
    can_y0 = y_face - P.GB_LEN - P.CAN_LEN
    can = cyl_y(cx, z, can_y0, y_face - P.GB_LEN, P.GB_W) & box(
        cx - 7, cx + 7, can_y0, y_face - P.GB_LEN, P.MOTOR_Z0, P.MOTOR_Z1)
    enc_y0 = can_y0 - P.ENC_LEN
    enc = cyl_y(cx, z, enc_y0, can_y0, P.ENC_D)
    plug = box(cx - 5, cx + 5, enc_y0 - P.CONN_LEN, enc_y0, z - 3, z + 3)
    boss = cyl_y(cx, z, y_face, y_face + 1.0, 4.0)
    shaft = d_shaft(y_face, y_face + P.SHAFT_LEN, cx, z, 1)
    m = gb + can + enc + plug + boss + shaft
    return m if side > 0 else mirror(m, about=Plane.XZ)


def battery():
    hx = P.BAT_ALONG_X / 2
    hy = P.BAT_ALONG_Y / 2
    return box(-hx, hx, -hy, hy, P.BAT_Z0, P.BAT_Z1)


def bms():
    return box(-P.BMS_X / 2, P.BMS_X / 2, -P.BMS_Y / 2, P.BMS_Y / 2, P.BAT_Z1, P.BAT_Z1 + P.BMS_H)


def board():
    """Car controller board with its component envelope above and clipped leads below."""
    x_front = P.BOARD_FRONT_X
    cx = x_front - P.BOARD_L / 2
    outline = Pos(cx, 0) * RectangleRounded(P.BOARD_L, P.BOARD_W, P.BOARD_R)
    pcb = prism(outline, P.BOARD_Z0, P.BOARD_Z1)
    parts = prism(outline, P.BOARD_Z1, P.BOARD_Z1 + P.BOARD_PARTS_H)
    leads = prism(outline, P.BOARD_Z0 - P.BOARD_LEADS_H, P.BOARD_Z0)
    for hx, hy in P.BOARD_HOLES:
        x, y = P.board_to_car(hx, hy)
        pcb = pcb - cyl_z(x, y, P.BOARD_Z0 - 1, P.BOARD_Z1 + 1, P.BOARD_HOLE_D)
        leads = leads - cyl_z(x, y, P.BOARD_Z0 - 3, P.BOARD_Z0 + 1, P.STANDOFF_D + 2.0)
        # keep-out around each hole for the screw head and the cover post
        parts = parts - cyl_z(x, y, P.BOARD_Z1 - 1, P.BOARD_Z1 + 30, P.COVER_POST_D + 0.6)
    return pcb, parts, leads


def usb_plug():
    """Keep-out for a USB-C cable plug in the Glyph port on the board's front edge."""
    x, y = P.board_to_car(0.0, P.BOARD_USB_Y)
    z = P.BOARD_Z1 + P.USB_ABOVE_BOARD
    return box(x, x + 30.0, y - 6.5, y + 6.5, z - 3.5, z + 3.5)


def bu03():
    """BU03-Kit standing on the mast: PCB, module with overhanging antenna, parts envelope."""
    x_back = P.BU03_X_BACK
    hw = P.BU03_W / 2
    pcb = box(x_back - P.BU03_T, x_back, -hw, hw, P.BU03_PCB_BOT, P.BU03_PCB_TOP)
    x_front = x_back - P.BU03_T
    module = box(x_front - P.BU03_MOD_T, x_front, -P.BU03_ANT_W / 2, P.BU03_ANT_W / 2,
                 P.BU03_PCB_TOP - 18.0, P.BU03_PCB_TOP + P.BU03_ANT_OVER)
    parts = box(x_front - P.BU03_FRONT_H, x_front, -hw + 1.5, hw - 1.5,
                P.BU03_PCB_BOT, P.BU03_PCB_TOP - 18.0)
    return pcb, module + parts


def _toggle(x, y):
    bx, by, depth = P.KILL_SW_BODY
    t = box(x - bx / 2, x + bx / 2, y - by / 2, y + by / 2, P.DECK_Z1 - depth, P.DECK_Z0 - 0.3)
    t += cyl_z(x, y, P.DECK_Z0 - 0.3, P.DECK_Z1 + 9.0, P.KILL_SW_HOLE - 0.3)
    t += cyl_z(x, y, P.DECK_Z1 + 9.0, P.DECK_Z1 + 20.0, 3.0)
    return t


def switches():
    """Main power and motor kill switch envelopes: collar and lever above the deck, body below."""
    out = []
    x, y = P.MAIN_SW_POS
    if P.MAIN_SW_TYPE == "rocker":
        ay, ax = P.MAIN_SW_RECT
        bx, by, depth = P.MAIN_SW_BODY
        main = box(x - bx / 2, x + bx / 2, y - by / 2, y + by / 2, P.DECK_Z1 - depth, P.DECK_Z1)
        main += box(x - ax / 2 - 1, x + ax / 2 + 1, y - ay / 2 - 1, y + ay / 2 + 1,
                    P.DECK_Z1, P.DECK_Z1 + 9.0)
    else:
        main = _toggle(x, y)
    out.append(("rocker" if P.MAIN_SW_TYPE == "rocker" else "toggle_main", main))
    out.append(("toggle", _toggle(*P.KILL_SW_POS)))
    return out
