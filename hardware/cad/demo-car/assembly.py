"""Demo car assembly at the default parameters, with interference and clearance checks."""

import math

from build123d import Compound, Color, Plane, mirror

import body
import cover
import deck
import deck_spacer
import mast
import motor_clamp
import params as P
import refs
import wheel
from common import cyl_y

PRINTED = {
    "body": (110, 190, 120),
    "deck": (225, 225, 225),
    "deck_spacer": (200, 200, 200),
    "clamp": (230, 140, 60),
    "wheel": (55, 55, 60),
    "mast": (90, 140, 220),
    "cover": (240, 240, 235),
}
CORNERS = {"FL": (1, 1), "FR": (1, -1), "RL": (-1, 1), "RR": (-1, -1)}


def build_parts():
    """Return a list of (name, shape, rgb, printed) in vehicle coordinates."""
    items = [("body", body.build(), PRINTED["body"], True),
             ("deck", deck.build(), PRINTED["deck"], True),
             ("deck_spacer", deck_spacer.build(), PRINTED["deck_spacer"], True),
             ("mast", mast.build(), PRINTED["mast"], True),
             ("cover", cover.build(), PRINTED["cover"], True)]
    clamp_fl = motor_clamp.build(P.AXLE_X, 1, seated=False)
    wheel_fl = wheel.build(P.AXLE_X, 1)
    motor_fl = refs.motor(P.AXLE_X, 1)
    for tag, (sx, sy) in CORNERS.items():
        c, w, m = clamp_fl, wheel_fl, motor_fl
        if sx < 0:
            c, w, m = (mirror(s, about=Plane.YZ) for s in (c, w, m))
        if sy < 0:
            c, w, m = (mirror(s, about=Plane.XZ) for s in (c, w, m))
        items.append((f"clamp_{tag}", c, PRINTED["clamp"], True))
        items.append((f"wheel_{tag}", w, PRINTED["wheel"], True))
        items.append((f"motor_{tag}", m, (190, 190, 200), False))
    pcb, parts, leads = refs.board()
    items += [("battery", refs.battery(), (60, 90, 200), False),
              ("bms", refs.bms(), (40, 120, 230), False),
              ("board", pcb, (30, 120, 60), False),
              ("board_parts_envelope", parts, (150, 210, 160), False),
              ("board_leads_envelope", leads, (150, 210, 160), False),
              ("usb_c_plug_keepout", refs.usb_plug(), (240, 220, 120), False)]
    b_pcb, b_parts, b_leads = refs.bu03()
    items += [("bu03_pcb", b_pcb, (40, 110, 50), False),
              ("bu03_parts", b_parts, (200, 190, 70), False),
              ("bu03_leads_keepout", b_leads, (240, 220, 120), False)]
    items += [(f"bu03_usb_plug_{n}", s, (240, 220, 120), False)
              for n, s in zip(("ttl", "usb"), refs.bu03_usb_plugs())]
    for name, s in refs.switches():
        items.append((name, s, (40, 40, 40), False))
    return items


def overlap_volume(a, b):
    ba, bb = a.bounding_box(), b.bounding_box()
    if (ba.min.X > bb.max.X or bb.min.X > ba.max.X or ba.min.Y > bb.max.Y or
            bb.min.Y > ba.max.Y or ba.min.Z > bb.max.Z or bb.min.Z > ba.max.Z):
        return 0.0
    try:
        return (a & b).volume
    except Exception:   # noqa: BLE001 - report the pair rather than abort the run
        return float("nan")


def interference(items, threshold=0.01):
    """All pairs whose common volume exceeds threshold (mm^3)."""
    hits = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            na, sa = items[i][0], items[i][1]
            nb, sb = items[j][0], items[j][1]
            if na.startswith("board") and nb.startswith("board"):
                continue
            if na.startswith("bu03") and nb.startswith("bu03"):
                continue
            v = overlap_volume(sa, sb)
            if not v <= threshold:
                hits.append((na, nb, v))
    return hits


def wheel_checks(items):
    """Spin envelope of each wheel (tread plus 1.5 mm rubber band) against everything else,
    minimum wheel-to-body gap, and the circle swept when the car turns in place."""
    out = []
    shapes = {n: s for n, s, _, _ in items}
    for tag, (sx, sy) in CORNERS.items():
        y0 = sy * P.WHEEL_Y0
        y1 = sy * (P.WHEEL_Y0 + P.WHEEL_W)
        env = cyl_y(sx * P.AXLE_X, P.AXLE_Z, y0, y1, P.WHEEL_D + 3.0)
        for n, s in shapes.items():
            if n.startswith(("wheel_" + tag, "motor_" + tag)):
                continue
            v = overlap_volume(env, s)
            if v > 0.01:
                out.append(f"FAIL wheel {tag} spin envelope meets {n}: {v:.2f} mm3")
        gap = shapes["wheel_" + tag].distance_to(shapes["body"])
        out.append(f"wheel {tag} to body minimum gap: {gap:.2f} mm")
    r = 0.0
    for n, s, _, _ in items:
        if n.endswith("keepout"):
            continue
        bb = s.bounding_box()
        for x in (bb.min.X, bb.max.X):
            for y in (bb.min.Y, bb.max.Y):
                r = max(r, math.hypot(x, y))
    # the wheels are discs: use their true extreme point rather than the bounding box corner
    rw = math.hypot(P.AXLE_X + P.WHEEL_D / 2 + 1.5, P.WHEEL_Y0 + P.WHEEL_W)
    out.append(f"turn in place: wheel outer corner radius {rw:.1f} mm, bounding radius of all "
               f"parts {r:.1f} mm, so the car sweeps a circle of about {2 * max(rw, r):.0f} mm "
               f"diameter about its centre (skid steer, wheels fixed to the body)")
    return out


def clearance_checks(items):
    out = []
    shapes = {n: s for n, s, _, _ in items}
    zmin = min(s.bounding_box().min.Z for n, s, _, _ in items if not n.startswith("wheel"))
    out.append(f"ground clearance (lowest non-wheel part): {zmin:.1f} mm "
               f"({'ok' if zmin >= 10 else 'FAIL'}, brief asks for at least 10)")
    ant_z = P.BU03_ANTENNA_Z
    out.append(f"BU03 antenna centre height: {ant_z:.1f} mm above the floor")
    ant = refs.bu03_antenna()
    d_m2 = min(ant.distance_to(s) for s in refs.bu03_screws())
    screw_top = max(P.MAST_SCREWS_Z)
    out.append(f"nearest metal to the BU03 antenna block: the two M2 screws holding the BU03-Kit, "
               f"{d_m2:.1f} mm away ({'ok' if d_m2 >= 15 else 'FAIL'}, at least 15); the mast screws "
               f"at z = {screw_top:.0f} are {P.BU03_PCB_TOP - screw_top:.0f} mm below the antenna edge")
    for name, plug in refs.bu03_lead_plugs():
        d = ant.distance_to(plug)
        out.append(f"BU03 {name} Dupont plug to the antenna block: {d:.1f} mm "
                   f"({'ok' if d >= 15 else 'FAIL'}, at least 15)")
    d = min(s.distance_to(shapes["bu03_leads_keepout"]) for s in mast.standoffs())
    out.append(f"BU03 standoffs to the header and Dupont keep-out: {d:.2f} mm "
               f"({'ok' if d >= 0.5 else 'FAIL'}, at least 0.5)")
    w, t, _ = P.BU03_USB_PLUG
    d = min(shapes["mast"].distance_to(s) for s in refs.bu03_usb_plugs())
    out.append(f"BU03 USB-C plugs ({w:g} x {t:g} overmould, ports {P.BU03_USB_TOL:g} mm either way) to the mast: "
               f"{d:.2f} mm ({'ok' if d >= 0.5 else 'FAIL'}, at least 0.5; the ribs are cut back below the USB edge)")
    gap = shapes["deck"].bounding_box().min.Z - shapes["bms"].bounding_box().max.Z
    out.append(f"deck underside above the BMS on the pack: {gap:.1f} mm")
    gap = shapes["deck"].bounding_box().min.Z - max(
        shapes[f"clamp_{t}"].bounding_box().max.Z for t in CORNERS)
    out.append(f"deck underside above the motor clamps: {gap:.1f} mm")
    room = shapes["deck"].bounding_box().min.Z - P.AXLE_Z
    out.append(f"deck underside above the motor axis (room for the encoder board, plug and cable above the motor): "
               f"{room:.1f} mm, of which the deck spacer adds {P.DECK_SPACER_H:.1f}")
    engage = P.SHAFT_LEN - P.SKIN_T - P.WHEEL_GAP
    out.append(f"shaft engaged in the wheel hub: {engage:.1f} mm")
    return out


def assembly_compound(items):
    children = []
    for name, shape, rgb, _ in items:
        if name.endswith(("envelope", "keepout")):
            continue
        shape.label = name
        shape.color = Color(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
        children.append(shape)
    return Compound(label="proximesh_demo_car", children=children)
