"""Simple solids standing in for the boards, modules, cables and hardware inside the node box.

Every builder takes g (grow): g = 0 gives the nominal model, g > 0 enlarges every box and cylinder by g on all
sides (holes shrink by g). The interference check intersects the printed parts with the grown models to test
clearance without offsetting complex solids.

These are envelopes for fit checking, not detailed models: dimensions come from params.py (many are MEASURE).
"""

import params as P
from common import box, cyl, cyl_x


def _fuse(solids):
    out = solids[0]
    for s in solids[1:]:
        out = out + s
    return out


# ------------------------------------------------------------------------------------------------ TFT module
def tft_hole_xy():
    us = (P.TFT_HOLE_FAR, P.TFT_HOLE_FAR + P.TFT_HOLE_PITCH_L)
    vs = (P.TFT_HOLE_SIDE, P.TFT_W - P.TFT_HOLE_SIDE)
    return [P.tft_xy(u, v) for u in us for v in vs]


def tft(g=0.0):
    x0, y0 = P.TFT_X0, P.TFT_Y0
    zb, zf = P.TFT_PCB_BACK_Z, P.TFT_PCB_FRONT_Z
    pcb = box(x0, x0 + P.TFT_L, y0, y0 + P.TFT_W, zb, zf, g)
    for x, y in tft_hole_xy():
        pcb = pcb - cyl(x, y, zb - 1, zf + 1, max(P.TFT_HOLE_D - 2 * g, 0.2))
    gx0 = x0 + P.TFT_GLASS_FAR
    glass = box(gx0, gx0 + P.TFT_GLASS_L, y0, y0 + P.TFT_GLASS_W, zf, zf + P.TFT_GLASS_T, g)
    # back parts (SD socket, SMD); corners around the holes and the header strip are free
    back = box(x0 + 0.5, x0 + P.TFT_L - 5.0, y0 + 0.5, y0 + P.TFT_W - 0.5, zb - P.TFT_BACK_H, zb, g)
    for x, y in tft_hole_xy():
        back = back - cyl(x, y, zb - P.TFT_BACK_H - 1, zb + 1, 8.0 - 2 * g)
    hx = P.TFT_HDR_X
    hy0, hy1 = y0 + P.TFT_HDR_SPAN[0] - 1.27, y0 + P.TFT_HDR_SPAN[1] + 1.27
    hdr = box(hx - 1.27, hx + 1.27, hy0, hy1, zb - P.TFT_HDR_PLASTIC[1], zb - P.TFT_HDR_PLASTIC[0], g)
    hous = box(hx - 1.27, hx + 1.27, hy0, hy1, zb - P.TFT_DUPONT_DROP, zb - P.TFT_HDR_PLASTIC[1], g)
    return {"pcb": pcb, "glass": glass, "back": back, "header": hdr, "housings": hous}


# ------------------------------------------------------------------------------------------------ keys board
def keys(g=0.0):
    x0, y0 = P.KEYS_X0, P.KEYS_Y0
    zb, zt = P.KEYS_PCB_Z, P.KEYS_PCB_TOP_Z
    pcb = box(x0, x0 + P.KEYS_W, y0, y0 + P.KEYS_H, zb, zt, g)
    holes = [P.keys_xy(*h) for h in P.KEYS_HOLES]
    for x, y in holes:
        pcb = pcb - cyl(x, y, zb - 1, zt + 1, max(P.KEYS_HOLE_D - 2 * g, 0.2))
    out = {"pcb": pcb}
    s = P.SW_BODY / 2
    for name, (kx, ky) in P.KEYS.items():
        x, y = P.keys_xy(kx, ky)
        body = box(x - s, x + s, y - s, y + s, zt, zt + P.SW_BODY_H, g)
        act = cyl(x, y, zt + P.SW_BODY_H - 0.1, zt + P.SW_H, P.SW_ACT_D, g)
        out["sw_" + name] = body + act
    lx, ly = P.keys_xy(*P.LED_XY)
    out["led"] = cyl(lx, ly, zt, zt + 1.0, P.LED_FLANGE_D, g) + cyl(lx, ly, zt, zt + P.LED_H, P.LED_D, g)
    leads = box(x0 + 0.5, x0 + P.KEYS_W - 0.5, y0 + 0.5, y0 + P.KEYS_H - 0.5, zb - P.KEYS_LEADS, zb, g)
    for x, y in holes:
        leads = leads - cyl(x, y, zb - P.KEYS_LEADS - 1, zb + 1, 7.0 - 2 * g)
    # the J1 pads carry the soldered keys lead (modelled with the jumpers), not THT leads
    pads = [P.keys_xy(x, y) for x, y in P.J1_PADS]
    px = pads[0][0]
    py0, py1 = min(p[1] for p in pads), max(p[1] for p in pads)
    leads = leads - box(px - 1.5, px + 1.5, py0 - 1.5, py1 + 1.5, zb - P.KEYS_LEADS - 1, zb + 1, -g)
    out["leads"] = leads
    return out


# ------------------------------------------------------------------------------------------------ HW-465A
def ups_hole_xy():
    i = P.UPS_HOLE_INSET
    return [P.ups_xy(u, v) for u in (i, P.UPS_L - i) for v in (i, P.UPS_W - i)]


def ups(g=0.0):
    zb = P.UPS_PCB_Z
    zt = zb + P.UPS_PCB_T
    x0, y0 = P.ups_xy(0, 0)
    x1, y1 = P.ups_xy(P.UPS_L, P.UPS_W)
    pcb = box(x0, x1, y0, y1, zb, zt, g)
    for x, y in ups_hole_xy():
        pcb = pcb - cyl(x, y, zb - 1, zt + 1, max(P.UPS_HOLE_D - 2 * g, 0.2))
    hx0, hx1 = x0 + P.UPS_HOLDER_GAP_USB, x1 - P.UPS_HOLDER_GAP_OUT
    holder = box(hx0, hx1, y0, y1, zt, zt + P.UPS_HOLDER_H, g)
    cells = []
    yc = (y0 + y1) / 2
    for dy in (-P.CELL_PITCH / 2, P.CELL_PITCH / 2):
        xc = (hx0 + hx1) / 2
        cells.append(cyl_x(yc + dy, zt + 1.5 + P.CELL_D / 2, xc - P.CELL_L / 2, xc + P.CELL_L / 2, P.CELL_D, g))
    under = box(x0 + 0.5, x1 - 0.5, y0 + 0.5, y1 - 0.5, zb - P.UPS_UNDER_PARTS, zb, g)
    for cx in (x0, x1):
        for cy in (y0, y1):
            under = under - box(cx - 6.5, cx + 6.5, cy - 6.5, cy + 6.5, zb - P.UPS_UNDER - 1, zb + 1)
    uy = y0 + P.UPS_USBC_V
    usbc = box(
        x0 - P.UPS_USBC_OVERHANG,
        x0 - P.UPS_USBC_OVERHANG + P.UPS_USBC_DEPTH,
        uy - P.UPS_USBC_W / 2,
        uy + P.UPS_USBC_W / 2,
        zb - P.UPS_USBC_H,
        zb,
        g,
    )
    return {"pcb": pcb, "holder": holder, "cell_1": cells[0], "cell_2": cells[1], "under": under, "usbc": usbc}


# ------------------------------------------------------------------------------------------------ carrier rev B
def carrier(g=0.0):
    zb, zt = P.CARRIER_Z, P.CARRIER_TOP_Z
    x0, y1 = P.carrier_xy(0, 0)
    x1, y0 = P.carrier_xy(P.CARRIER_W, P.CARRIER_H)
    pcb = box(x0, x1, y0, y1, zb, zt, g)
    # rounded corners of the board (r 3): trim the square corners
    for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        r = P.CARRIER_R
        corner = box(cx, cx + sx * r, cy, cy + sy * r, zb - 1, zt + 1) - cyl(cx + sx * r, cy + sy * r, zb - 2, zt + 2, 2 * r + 2 * g)
        pcb = pcb - corner
    for hx, hy in P.CARRIER_HOLES:
        x, y = P.carrier_xy(hx, hy)
        pcb = pcb - cyl(x, y, zb - 1, zt + 1, max(P.CARRIER_HOLE_D - 2 * g, 0.2))
    out = {"pcb": pcb}
    gx0, gx1 = P.GLYPH_CX - P.GLYPH_W / 2, P.GLYPH_CX + P.GLYPH_W / 2
    gy_ant, gy_usb = P.GLYPH_Y0, P.CARRIER_H
    ga, gu = P.carrier_xy(gx0, gy_ant), P.carrier_xy(gx1, gy_usb)
    zs = zt + P.GLYPH_SOCKET_H + P.GLYPH_PIN_PLASTIC
    socks = []
    for rx in P.GLYPH_ROWS_X:
        sx, _ = P.carrier_xy(rx, 0)
        socks.append(box(sx - 1.27, sx + 1.27, gu[1] + 2.0, ga[1] - 2.0, zt, zs, g))
    out["sockets"] = _fuse(socks)
    gz0 = P.GLYPH_PCB_Z
    out["glyph"] = box(ga[0], gu[0], gu[1], ga[1], gz0, gz0 + P.GLYPH_T, g) + box(
        ga[0] + 0.5, gu[0] - 0.5, gu[1] + 0.5, ga[1] - 0.5, gz0 + P.GLYPH_T, gz0 + P.GLYPH_T + P.GLYPH_TOP_PARTS, g
    )
    ux, _ = P.carrier_xy(P.GLYPH_CX, 0)
    uface = gu[1] - P.GLYPH_USBC_OVERHANG
    out["glyph_usbc"] = box(
        ux - P.UPS_USBC_W / 2,
        ux + P.UPS_USBC_W / 2,
        uface,
        uface + P.UPS_USBC_DEPTH,
        gz0 + P.GLYPH_T,
        gz0 + P.GLYPH_T + P.UPS_USBC_H,
        g,
    )
    # male headers with Dupont housings seated on their plastic: J2 and J5 (TFT), J4 (keys lead)
    zh = zt + P.MALE_HDR_PLASTIC
    for name, conn in (("j2", P.J2), ("j5", P.J5), ("j4", P.J4)):
        x0h, x1h, y0h, y1h = header_extent(conn)
        out[f"{name}_header"] = box(x0h, x1h, y0h, y1h, zt, zh, g)
        out[f"{name}_housings"] = box(x0h, x1h, y0h, y1h, zh, zh + P.DUPONT_L, g)
    # vertical JST-XH connectors with their plugs and wires (courtyard footprint)
    for name, (cx0, cx1, cy0, cy1) in (("j3_ups", P.J3_COURTYARD), ("j1_uwb", P.J1_COURTYARD)):
        bx0, by1 = P.carrier_xy(cx0, cy0)
        bx1, by0 = P.carrier_xy(cx1, cy1)
        out[name] = box(bx0, bx1, by0, by1, zt, zt + P.CARRIER_PARTS_H, g)
    (dx0, dy), (dx1, _) = P.D2_PADS
    bx0, by = P.carrier_xy(dx0, dy)
    bx1, _ = P.carrier_xy(dx1, dy)
    out["d2"] = box(bx0 - 1.0, bx1 + 1.0, by - 1.5, by + 1.5, zt, zt + P.D2_H, g)
    return out


def header_extent(conn):
    """Box X0, X1, Y0, Y1 of a 2.54 mm header on the carrier."""
    pins = [P.carrier_xy(x, y) for x, y in P.header_pins(conn)]
    xs = [p[0] for p in pins]
    ys = [p[1] for p in pins]
    return min(xs) - 1.27, max(xs) + 1.27, min(ys) - 1.27, max(ys) + 1.27


def antenna_zone():
    """Glyph PCB antenna (last 12.8 mm at the end opposite the USB-C), as a thin box on the module PCB."""
    x0, y1 = P.carrier_xy(P.GLYPH_CX - P.GLYPH_W / 2, P.GLYPH_Y0)
    x1, y0 = P.carrier_xy(P.GLYPH_CX + P.GLYPH_W / 2, P.GLYPH_Y0 + P.GLYPH_ANT_L)
    return box(x0, x1, y0, y1, P.GLYPH_PCB_Z, P.GLYPH_PCB_Z + P.GLYPH_T)


# ------------------------------------------------------------------------------------------------ jumper bundles
# Three bundles of Dupont jumpers, each modelled as a fan of wires at both connectors plus a bunched route of
# axis-aligned segments (a segment's box is its end points grown by half the bunch size, so corners are filled):
#   tft    TFT pins 1-9  -> J2 (right of the Glyph): down from the TFT, U-turn in the bay, over the Glyph front half
#   touch  TFT pins 10-14 -> J5 (left of the Glyph): down, U-turn in the bay, along the carrier's left strip
#   keys   carrier J4 -> keys board pads J1: up from J4, along the keys board's underside, up into the pads
# Routes are the shortest practical paths; jumper slack folds into the bay below the U-turns.
BUNDLE_SIZE = {"tft": (3.0, 6.0, 3.0), "touch": (2.6, 5.0, 2.6), "keys": (2.0, 5.6, 1.6)}  # X, Y, Z of the bunch
FAN_L = 2.0  # wires leaving a connector before they bunch
FAN_HALF = 1.0  # fan half-width around the end pins (one wire is about 1.3 mm)
BAY_DOWN_DX = 2.0  # descent column in the bay, from the TFT header
BAY_UP_GAP = 2.5  # rise column centre, from the carrier's left edge
U_BELOW_FAN = 2.9  # U-turn centre below the TFT fan
TFT_BUNCH_Y = 22.5  # tft bundle centre Y in the bay and over the carrier (between J3 and J5, in front of the antenna)
TOUCH_BUNCH_Y = (45.4, 31.0)  # touch bundle centre Y under the TFT fan, then from the U-turn on (in front of J4)


def _route(points, size, g):
    sx, sy, sz = (s / 2 + g for s in size)
    segs = []
    for (x0, y0, z0), (x1, y1, z1) in zip(points, points[1:]):
        segs.append(box(min(x0, x1) - sx, max(x0, x1) + sx, min(y0, y1) - sy, max(y0, y1) + sy,
                        min(z0, z1) - sz, max(z0, z1) + sz))
    return _fuse(segs)


def _fan_down(x, ys, z_end, g):
    """Wires leaving housings that point down (TFT header), FAN_L long."""
    return box(x - 0.7, x + 0.7, min(ys) - FAN_HALF, max(ys) + FAN_HALF, z_end - FAN_L, z_end, g)


def _fan_up(x, ys, z_end, g, length=FAN_L):
    """Wires leaving housings or pads that point up from z_end."""
    return box(x - 0.7, x + 0.7, min(ys) - FAN_HALF, max(ys) + FAN_HALF, z_end, z_end + length, g)


def _polyline_len(points):
    return sum(sum((a - b) ** 2 for a, b in zip(p, q)) ** 0.5 for p, q in zip(points, points[1:]))


def jumper_routes():
    """Centre lines of the three bundles and their connector pins (box coordinates)."""
    za = P.TFT_PCB_BACK_Z - P.TFT_DUPONT_DROP  # TFT housings end, wires point down
    zc = P.CARRIER_TOP_Z + P.MALE_HDR_PLASTIC + P.DUPONT_L  # carrier housings end, wires point up
    z_top = P.KEYS_PCB_Z - P.KEYS_LEADS - P.MIN_CLEAR - 0.2  # runs pass just under the keys board
    xa = P.TFT_HDR_X
    x_down = xa + BAY_DOWN_DX
    x_up = P.CARRIER_X0 - BAY_UP_GAP
    z_u = za - FAN_L - U_BELOW_FAN
    routes = {}

    tft_pins = [P.tft_pin_xy(n)[1] for n in range(1, 10)]
    j2 = [P.carrier_xy(x, y) for x, y in P.header_pins(P.J2)]
    xj2 = j2[0][0]
    y, z_run = TFT_BUNCH_Y, z_top - BUNDLE_SIZE["tft"][2] / 2
    routes["tft"] = {
        "pts": [(xa, y, za - FAN_L), (x_down, y, za - FAN_L), (x_down, y, z_u), (x_up, y, z_u), (x_up, y, z_run),
                (xj2, y, z_run), (xj2, y, zc + FAN_L)],
        "a": (xa, tft_pins, za), "b": (xj2, [p[1] for p in j2], zc), "pairs": list(zip(tft_pins, [p[1] for p in j2])),
    }

    touch_pins = [P.tft_pin_xy(n)[1] for n in range(10, 15)]
    j5 = [P.carrier_xy(x, y) for x, y in P.header_pins(P.J5)]
    xj5 = j5[0][0]
    y0, y1 = TOUCH_BUNCH_Y
    z_run = z_top - BUNDLE_SIZE["touch"][2] / 2
    routes["touch"] = {
        "pts": [(xa, y0, za - FAN_L), (x_down, y0, za - FAN_L), (x_down, y0, z_u), (x_down, y1, z_u), (x_up, y1, z_u),
                (x_up, y1, z_run), (xj5, y1, z_run), (xj5, y1, zc + FAN_L)],
        "a": (xa, touch_pins, za), "b": (xj5, [p[1] for p in j5], zc),
        "pairs": list(zip(touch_pins, [p[1] for p in j5])),
    }

    j4 = [P.carrier_xy(x, y) for x, y in P.header_pins(P.J4)]
    xj4 = j4[0][0]
    pads = [P.keys_xy(x, y) for x, y in P.J1_PADS]
    xp = pads[0][0]
    yk = (sum(p[1] for p in j4) / 4 + sum(p[1] for p in pads) / 4) / 2
    z_run = z_top - BUNDLE_SIZE["keys"][2] / 2
    routes["keys"] = {
        "pts": [(xj4, yk, zc + FAN_L), (xj4, yk, z_run), (xp, yk, z_run), (xp, yk, P.KEYS_PCB_Z - P.KEYS_LEADS)],
        "a": (xj4, [p[1] for p in j4], zc), "b": (xp, [p[1] for p in pads], P.KEYS_PCB_Z - P.KEYS_LEADS),
        "pairs": list(zip([p[1] for p in j4], [p[1] for p in pads])),
    }
    run_start = {"tft": 4, "touch": 5, "keys": 1}  # index of the point where the long run along X begins
    for name, r in routes.items():
        pts = r["pts"]
        k = run_start[name]
        leg_a = FAN_L + _polyline_len(pts[: k + 1])
        leg_b = _polyline_len(pts[k:]) + FAN_L
        core = leg_a + leg_b
        # a wire whose pin is off the bundle centre spreads diagonally over the leg on that side
        extra = max(
            ((leg_a ** 2 + (ya - pts[0][1]) ** 2) ** 0.5 - leg_a) + ((leg_b ** 2 + (yb - pts[-1][1]) ** 2) ** 0.5 - leg_b)
            for ya, yb in r["pairs"]
        )
        r["length"] = core
        r["longest"] = core + extra
        # order check: a bundle that keeps its wires side by side keeps the pin order along Y at both ends
        ya = [p[0] for p in r["pairs"]]
        yb = [p[1] for p in r["pairs"]]
        r["crossover"] = (ya[-1] - ya[0]) * (yb[-1] - yb[0]) < 0
    return routes


def jumpers(g=0.0):
    """Dict of bundle name -> {'fan_a', 'route', 'fan_b'} solids."""
    out = {}
    for name, r in jumper_routes().items():
        xa, ysa, za = r["a"]
        xb, ysb, zb = r["b"]
        fan_a = _fan_down(xa, ysa, za, g) if name != "keys" else _fan_up(xa, ysa, za, g)
        if name == "keys":
            fan_b = box(xb - 0.7, xb + 0.7, min(ysb) - FAN_HALF, max(ysb) + FAN_HALF, zb, P.KEYS_PCB_Z, g)
        else:
            fan_b = _fan_up(xb, ysb, zb, g)
        out[name] = {"fan_a": fan_a, "route": _route(r["pts"], BUNDLE_SIZE[name], g), "fan_b": fan_b}
    return out


# ------------------------------------------------------------------------------------------------ power switch
def power_switch(kind=None, g=0.0):
    kind = kind or P.PWR_SW
    y, z = P.PWR_SW_Y, P.PWR_SW_Z
    xo = -P.WALL
    if kind == "rocker":
        bw, bh, bt = P.ROCKER_BEZEL
        cw, ch = P.ROCKER_CUT
        bezel = box(xo - bt, xo, y - bw / 2, y + bw / 2, z - bh / 2, z + bh / 2, g)
        body = box(xo, xo + P.ROCKER_DEPTH, y - cw / 2 + 0.1, y + cw / 2 - 0.1, z - ch / 2 + 0.1, z + ch / 2 - 0.1, g)
        return {"bezel": bezel, "body": body}
    bw, bh, bd = P.TOGGLE_BODY
    lever = cyl_x(y, z, xo - 9.0, xo, 6.0, g)
    nut_o = cyl_x(y, z, xo - 2.0, xo, 9.2, g)
    nut_i = cyl_x(y, z, 0.0, 2.0, 9.2, g)
    bush = cyl_x(y, z, xo, 0.0, P.TOGGLE_HOLE_D - 0.4, g)
    body = box(2.0, 2.0 + bd, y - bw / 2, y + bw / 2, z - bh / 2, z + bh / 2, g)
    return {"lever": lever, "nut_out": nut_o, "bushing": bush, "nut_in": nut_i, "body": body}


# ------------------------------------------------------------------------------------------------ USB-C plugs
def plug_ups(g=0.0):
    x_face = P.UPS_X0 - P.UPS_USBC_OVERHANG
    yc = P.UPS_Y0 + P.UPS_USBC_V
    w, h = P.USBC_PLUG
    return {"overmould": box(x_face - 20.0, x_face, yc - w / 2, yc + w / 2, P.UPS_USBC_ZC - h / 2, P.UPS_USBC_ZC + h / 2, g)}


def plug_glyph(g=0.0):
    xc, yf = P.carrier_xy(P.GLYPH_CX, P.CARRIER_H)
    y_face = yf - P.GLYPH_USBC_OVERHANG
    w, h = P.USBC_PLUG
    return {"overmould": box(xc - w / 2, xc + w / 2, y_face - 20.0, y_face, P.GLYPH_USBC_ZC - h / 2, P.GLYPH_USBC_ZC + h / 2, g)}


# ------------------------------------------------------------------------------------------------ screws
def _screw_up(x, y, z_head_bottom, length, head_d, head_h, shank_d, g, washer=None):
    """Screw driven upward: head below z_head_bottom + head_h, shank going up `length` from the head's top."""
    zt = z_head_bottom + head_h
    s = cyl(x, y, z_head_bottom, zt, head_d, g) + cyl(x, y, zt, zt + length, shank_d, g)
    if washer:
        d, t = washer
        s = s + cyl(x, y, zt, zt + t, d, g)
    return s


def _screw_down(x, y, z_seat, length, head_d, head_h, shank_d, g, washer=None):
    """Screw driven downward: optional washer on z_seat, head on top, shank going down `length` from the head."""
    zw = z_seat + (washer[1] if washer else 0.0)
    s = cyl(x, y, zw, zw + head_h, head_d, g) + cyl(x, y, zw - length, zw, shank_d, g)
    if washer:
        s = s + cyl(x, y, z_seat, zw, washer[0], g)
    return s


SCREW_LEN = {"lid_bay": 12.0, "lid_carrier": 12.0, "carrier_left": 8.0, "tft": 5.0, "keys": 6.0}


def screws(g=0.0):
    """All screws, grouped by what they fasten."""
    out = {}
    lid = []
    for s in P.LID_SCREWS:
        x, y = s["xy"]
        if s["kind"] == "bay":
            zh = P.Z_SPLIT - P.BAY_POST_WEB - P.M3_HEAD_H
            lid.append(_screw_up(x, y, zh, SCREW_LEN["lid_bay"], P.M3_HEAD_D, P.M3_HEAD_H, 3.0, g))
        else:
            zh = P.CARRIER_Z - P.RIGHT_POST_WEB - P.M3_HEAD_H
            lid.append(_screw_up(x, y, zh, SCREW_LEN["lid_carrier"], P.M3_HEAD_D, P.M3_HEAD_H, 3.0, g))
    out["lid"] = _fuse(lid)
    out["carrier_left"] = _fuse([
        _screw_down(x, y, P.CARRIER_TOP_Z, SCREW_LEN["carrier_left"], P.M3_HEAD_D, P.M3_HEAD_H, 3.0, g,
                    washer=(P.M3_WASHER_D, P.M3_WASHER_T))
        for x, y in P.CARRIER_INSERT_HOLES
    ])
    zt = P.TFT_PCB_BACK_Z - P.M2_WASHER_T - P.M2_HEAD_H
    out["tft"] = _fuse([
        _screw_up(x, y, zt, SCREW_LEN["tft"], P.M2_HEAD_D, P.M2_HEAD_H, P.M2_PILOT_D - 0.02, g,
                  washer=(P.M2_WASHER_D, P.M2_WASHER_T))
        for x, y in tft_hole_xy()
    ])
    zk = P.KEYS_PCB_Z - P.M2_WASHER_T - P.M2_HEAD_H
    out["keys"] = _fuse([
        _screw_up(x, y, zk, SCREW_LEN["keys"], P.M2_HEAD_D, P.M2_HEAD_H, P.M2_PILOT_D - 0.02, g,
                  washer=(P.M2_WASHER_D, P.M2_WASHER_T))
        for x, y in (P.keys_xy(*h) for h in P.KEYS_HOLES)
    ])
    return out


# ------------------------------------------------------------------------------------------------ everything
def all_components(g=0.0, switch=None):
    """Dict of group name -> dict of sub-solids."""
    jp = jumpers(g)
    sc = screws(g)
    return {
        "tft": tft(g),
        "keys": keys(g),
        "ups": ups(g),
        "carrier": carrier(g),
        "jumpers_tft": jp["tft"],
        "jumpers_touch": jp["touch"],
        "jumpers_keys": jp["keys"],
        "switch": power_switch(switch, g),
        "plug_ups": plug_ups(g),
        "plug_glyph": plug_glyph(g),
        "screws_lid": {"screws": sc["lid"]},
        "screws_carrier": {"screws": sc["carrier_left"]},
        "screws_tft": {"screws": sc["tft"]},
        "screws_keys": {"screws": sc["keys"]},
    }


def fused(group):
    return _fuse(list(group.values()))
