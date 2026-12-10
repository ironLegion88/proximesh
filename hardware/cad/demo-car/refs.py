"""Bought parts modelled as simple solids for fit and interference checks (not printed).

All solids are in vehicle coordinates (X forward, Y left, Z up, floor at Z = 0).
"""

from build123d import Plane, Pos, RectangleRounded, mirror

import params as P
from common import box, cyl_x, cyl_y, cyl_z, prism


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


def _bu03_area(u0, u1, v0, v1, x0, x1):
    """Box over a BU03-Kit board area (u0..u1, v0..v1) between car X = x0 and x1."""
    y0, z0 = P.bu03_to_car(u0, v0)
    y1, z1 = P.bu03_to_car(u1, v1)
    return box(x0, x1, y0, y1, z0, z1)


def _bu03_rows():
    """(u0, u1) of the header plastic of each pin row."""
    return [(u - P.BU03_HEADER_W / 2, u + P.BU03_HEADER_W / 2) for u in P.BU03_ROWS_U]


def bu03():
    """BU03-Kit on the mast standoffs, header side towards the plate, components rearward.

    Returns the PCB with its mounting holes; the parts (module with the overhanging antenna,
    component envelope between the header rows, pin ends on the front, USB-C shell tabs on the
    back); and the keep-out behind both header rows for the pins and the Dupont plugs.
    """
    x_back = P.BU03_X_BACK
    x_front = x_back - P.BU03_T
    hw = P.BU03_W / 2
    pcb = box(x_front, x_back, -hw, hw, P.BU03_PCB_BOT, P.BU03_PCB_TOP)
    for u, v in P.BU03_HOLES:
        y, z = P.bu03_to_car(u, v)
        pcb = pcb - cyl_x(y, z, x_front - 1, x_back + 1, P.BU03_HOLE_D)
    module = box(x_front - P.BU03_MOD_T, x_front, -P.BU03_ANT_W / 2, P.BU03_ANT_W / 2,
                 P.BU03_PCB_TOP - 18.0, P.BU03_PCB_TOP + P.BU03_ANT_OVER)
    (r0a, r0b), (r1a, r1b) = _bu03_rows()
    parts = module + _bu03_area(r0b, r1a, 18.0, P.BU03_L + P.BU03_USB_PROUD,
                                x_front - P.BU03_FRONT_H, x_front)
    parts += _bu03_area(r0b, r1a, P.BU03_L - P.BU03_TAB_V, P.BU03_L, x_back, x_back + P.BU03_TAB_H)
    keepout = None
    for ua, ub in _bu03_rows():
        parts += _bu03_area(ua, ub, *P.BU03_ROW_V, x_front - P.BU03_PIN_FRONT, x_front)
        k = _bu03_area(ua, ub, *P.BU03_ROW_V, x_back, x_back + P.BU03_PLUG_DEPTH)
        keepout = k if keepout is None else keepout + k
    return pcb, parts, keepout


def bu03_usb_plugs():
    """USB-C cable plugs in both BU03-Kit ports, widened by the position allowance either way."""
    x_c = P.BU03_X_BACK - P.BU03_T - P.BU03_USB_Y
    w, t, length = P.BU03_USB_PLUG
    half = w / 2 + P.BU03_USB_TOL
    z1 = P.BU03_PCB_BOT - P.BU03_USB_PROUD
    out = []
    for u in P.BU03_USB_U:
        y, _ = P.bu03_to_car(u, 0.0)
        out.append(box(x_c - t / 2, x_c + t / 2, y - half, y + half, z1 - length, z1))
    return out


def bu03_antenna():
    """The BU03-Kit's antenna block: the module part that overhangs the top edge."""
    x_front = P.BU03_X_BACK - P.BU03_T
    return box(x_front - P.BU03_MOD_T, x_front, -P.BU03_ANT_W / 2, P.BU03_ANT_W / 2,
               P.BU03_PCB_TOP, P.BU03_PCB_TOP + P.BU03_ANT_OVER)


def bu03_screws():
    """The M2 screws through the BU03-Kit's holes, as head-diameter cylinders over their length."""
    x_front = P.BU03_X_BACK - P.BU03_T
    out = []
    for u, v in P.BU03_HOLES:
        y, z = P.bu03_to_car(u, v)
        out.append(cyl_x(y, z, x_front, x_front + P.BU03_SCREW_LEN, P.M2_HEAD_D))
    return out


def bu03_lead_plugs():
    """(name, solid) for each Dupont plug on a modelled lead pin: one pin cell over the plug depth."""
    h = P.BU03_HEADER_W / 2
    return [(name, _bu03_area(u - h, u + h, v - h, v + h, P.BU03_X_BACK,
                              P.BU03_X_BACK + P.BU03_PLUG_DEPTH)) for name, u, v in P.BU03_LEADS]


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


# --- stand-in modules on the car controller board (exploded presentation view only) --------------------------------

def _bbox(xb0, xb1, yb0, yb1, z0, z1):
    """Box between two board-coordinate rectangle corners (xb right, yb down) and two heights."""
    x0, y0 = P.board_to_car(xb0, yb0)
    x1, y1 = P.board_to_car(xb1, yb1)
    return box(x0, x1, y0, y1, z0, z1)


def _socket_strip(xb0, xb1, yb0, yb1):
    """Female socket strip on the board between pin centres (board coordinates), half a pitch around them."""
    h = 1.27
    return _bbox(min(xb0, xb1) - h, max(xb0, xb1) + h, min(yb0, yb1) - h, max(yb0, yb1) + h,
                 P.BOARD_Z1, P.BOARD_Z1 + P.GLYPH_SOCKET_H)


def board_sockets():
    """(name, solid) of the female sockets the Glyph and the two drivers plug into (on the board, with it)."""
    out = []
    rows = [("sockets_glyph_top", P.GLYPH_TOP_ROW_X, P.GLYPH_ROW_Y[0]),
            ("sockets_glyph_bottom", P.GLYPH_BOT_ROW_X, P.GLYPH_ROW_Y[1])]
    glyph = [_socket_strip(x0, x1, y, y) for _, (x0, x1), y in rows]
    out.append(("sockets_glyph", glyph[0] + glyph[1]))
    rx0, r_in, r_out = P.DRV_RIGHT
    right = [_socket_strip(rx0, rx0 + 6 * 2.54, y, y) for y in (r_in,)]          # input row: 1x7
    right.append(_socket_strip(rx0, rx0 + 7 * 2.54, r_out, r_out))               # output row: 1x8
    out.append(("sockets_drv_right", right[0] + right[1]))
    l_in, ly0, l_out = P.DRV_LEFT
    left = [_socket_strip(l_in, l_in, ly0, ly0 + 6 * 2.54),
            _socket_strip(l_out, l_out, ly0, ly0 + 7 * 2.54)]
    out.append(("sockets_drv_left", left[0] + left[1]))
    return out


def glyph_s3():
    """Glyph (ESP32-S3) module on its sockets: PCB, male header plastic, USB-C receptacle, top parts.

    The 50.8 x 22.9 x 1.6 mm outline, the 11 mm of socket plus pin plastic under the PCB, the 6.5 mm tallest
    part and the receptacle are measured (node box); the top-parts block is a plain box between the receptacle
    and the PCB antenna.
    """
    x0, x1, y0, y1 = P.GLYPH_BOARD_XY
    z0 = P.BOARD_Z1 + P.GLYPH_SOCKET_H + P.GLYPH_PIN_PLASTIC
    z1 = z0 + P.GLYPH_PCB_T
    g = _bbox(x0, x1, y0, y1, z0, z1)
    for (a, b), y in zip((P.GLYPH_TOP_ROW_X, P.GLYPH_BOT_ROW_X), P.GLYPH_ROW_Y):
        g += _bbox(a - 1.27, b + 1.27, y - 1.27, y + 1.27, z0 - P.GLYPH_PIN_PLASTIC, z0)
    w, h, depth, over = P.GLYPH_USBC
    yc = (y0 + y1) / 2
    g += _bbox(-over, depth - over, yc - w / 2, yc + w / 2, z1, z1 + h)
    g += _bbox(8.0, x1 - P.GLYPH_ANT_L - 1.0, y0 + 1.5, y1 - 1.5, z1, z0 + P.GLYPH_PCB_T + P.GLYPH_TOP_PARTS)
    return g


def drv8833_modules():
    """(name, solid) for the right (U2) and left (U3) DRV8833 modules on the board's sockets."""
    z0 = P.BOARD_Z1 + P.GLYPH_SOCKET_H + P.GLYPH_PIN_PLASTIC   # same socket and pin plastic as the Glyph
    z1 = z0 + P.DRV_PCB_T
    length, across = P.DRV_BODY
    out = []
    rx0, r_in, r_out = P.DRV_RIGHT
    cx, cy = rx0 + 3.5 * 2.54, (r_in + r_out) / 2
    m = _bbox(cx - length / 2, cx + length / 2, cy - across / 2, cy + across / 2, z0, z1)
    m += _bbox(rx0 - 1.27, rx0 + 6 * 2.54 + 1.27, r_in - 1.27, r_in + 1.27, z0 - P.GLYPH_PIN_PLASTIC, z0)
    m += _bbox(rx0 - 1.27, rx0 + 7 * 2.54 + 1.27, r_out - 1.27, r_out + 1.27, z0 - P.GLYPH_PIN_PLASTIC, z0)
    m += _bbox(cx - 5, cx + 5, cy - 4, cy + 4, z1, z1 + P.DRV_PARTS_H)
    out.append(("drv8833_right", m))
    l_in, ly0, l_out = P.DRV_LEFT
    cx, cy = (l_in + l_out) / 2, ly0 + 3.5 * 2.54
    m = _bbox(cx - across / 2, cx + across / 2, cy - length / 2, cy + length / 2, z0, z1)
    m += _bbox(l_in - 1.27, l_in + 1.27, ly0 - 1.27, ly0 + 6 * 2.54 + 1.27, z0 - P.GLYPH_PIN_PLASTIC, z0)
    m += _bbox(l_out - 1.27, l_out + 1.27, ly0 - 1.27, ly0 + 7 * 2.54 + 1.27, z0 - P.GLYPH_PIN_PLASTIC, z0)
    m += _bbox(cx - 4, cx + 4, cy - 5, cy + 5, z1, z1 + P.DRV_PARTS_H)
    out.append(("drv8833_left", m))
    return out


def mp1584_modules():
    """(name, solid) for the three MP1584 buck modules (5 V, right and left motor rails)."""
    z0 = P.BOARD_Z1 + P.BUCK_GAP
    z1 = z0 + P.BUCK_PCB_T
    w, h = P.BUCK_BODY
    cw, ch, cz = P.BUCK_COIL
    out = []
    for name, (cx, cy) in zip(("mp1584_5v", "mp1584_motor_right", "mp1584_motor_left"), P.BUCK_CENTRES):
        m = _bbox(cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2, z0, z1)
        m += _bbox(cx - cw / 2, cx + cw / 2, cy - ch / 2, cy + ch / 2, z1, z1 + cz)
        out.append((name, m))
    return out
