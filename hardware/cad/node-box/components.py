"""Simple solids standing in for the boards, modules, cables and hardware inside the node box.

Every builder takes g (grow): g = 0 gives the nominal model, g > 0 enlarges every box and cylinder by g on all
sides (holes shrink by g). The interference check intersects the printed parts with the grown models to test
clearance without offsetting complex solids.

These are envelopes for fit checking, not detailed models: dimensions come from params.py (many are MEASURE).
"""

from build123d import Line, Plane, Rectangle, ThreePointArc, Wire, sweep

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
    jx, jy0 = P.carrier_xy(P.J2_X, P.J2_Y0)
    jy1 = jy0 - P.J2_PINS * P.HDR_PITCH
    out["j2_header"] = box(jx - 1.27, jx + 1.27, jy1, jy0, zt, zt + P.MALE_HDR_PLASTIC, g)
    out["j2_housings"] = box(jx - 1.27, jx + 1.27, jy1, jy0, zt + P.MALE_HDR_PLASTIC, zt + P.MALE_HDR_PLASTIC + P.DUPONT_L, g)
    rx0, ry1 = P.carrier_xy(P.RIGHT_STRIP_X[0], P.RIGHT_STRIP_Y[0])
    rx1, ry0 = P.carrier_xy(P.RIGHT_STRIP_X[1], P.RIGHT_STRIP_Y[1])
    out["right_strip"] = box(rx0, rx1, ry0, ry1, zt, zt + P.CARRIER_PARTS_H, g)
    return out


def antenna_zone():
    """Glyph PCB antenna (last 12.8 mm at the end opposite the USB-C), as a thin box on the module PCB."""
    x0, y1 = P.carrier_xy(P.GLYPH_CX - P.GLYPH_W / 2, P.GLYPH_Y0)
    x1, y0 = P.carrier_xy(P.GLYPH_CX + P.GLYPH_W / 2, P.GLYPH_Y0 + P.GLYPH_ANT_L)
    return box(x0, x1, y0, y1, P.GLYPH_PCB_Z, P.GLYPH_PCB_Z + P.GLYPH_T)


# ------------------------------------------------------------------------------------------------ jumper ribbon
RIBBON_T = 1.4  # bundle thickness (one layer of 1.2 mm Dupont wires)
RIBBON_U_Z = 19.0  # centre height of the U-turn below the TFT header
RIBBON_UP_X = 93.0  # where the bundle rises past the carrier's left edge


def ribbon_path():
    """Centre line in the XZ plane (Y fixed): TFT housings down, U-turn, up past the carrier edge, over, down into J2."""
    xa = P.TFT_HDR_X
    za = P.TFT_PCB_BACK_Z - P.TFT_DUPONT_DROP
    xj, _ = P.carrier_xy(P.J2_X, 0)
    zj = P.CARRIER_TOP_Z + P.MALE_HDR_PLASTIC + P.DUPONT_L
    zarc = zj + 0.3
    xu = RIBBON_UP_X
    r1 = (xu - xa) / 2
    r2 = (xj - xu) / 2
    return {
        "pts": [(xa, za), (xa, RIBBON_U_Z), (xa + r1, RIBBON_U_Z - r1), (xu, RIBBON_U_Z), (xu, zarc),
                (xu + r2, zarc + r2), (xj, zarc), (xj, zj)],
        "r1": r1,
        "r2": r2,
    }


def ribbon(g=0.0):
    rp = ribbon_path()
    (a, b, c, d, e, f, h, k) = rp["pts"]
    yj0 = P.carrier_xy(0, P.J2_Y0)[1]
    yj1 = yj0 - P.J2_PINS * P.HDR_PITCH
    ylo = min(P.TFT_Y0 + P.TFT_HDR_SPAN[0] - 1.27, yj1) - g
    yhi = max(P.TFT_Y0 + P.TFT_HDR_SPAN[1] + 1.27, yj0) + g
    ym = (ylo + yhi) / 2

    def v(p):
        return (p[0], ym, p[1])

    path = Wire(
        [
            Line(v(a), v(b)),
            ThreePointArc(v(b), v(c), v(d)),
            Line(v(d), v(e)),
            ThreePointArc(v(e), v(f), v(h)),
            Line(v(h), v(k)),
        ]
    )
    plane = Plane(origin=v(a), x_dir=(1, 0, 0), z_dir=(0, 0, -1))
    profile = plane * Rectangle(RIBBON_T + 2 * g, yhi - ylo)
    return {"bundle": sweep(profile, path)}, path.length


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
    rib, _ = ribbon(g)
    sc = screws(g)
    return {
        "tft": tft(g),
        "keys": keys(g),
        "ups": ups(g),
        "carrier": carrier(g),
        "ribbon": rib,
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
