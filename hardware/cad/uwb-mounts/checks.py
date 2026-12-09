"""Design checks at the current parameters: boolean interference, RF keep-out, plug access, joint fits,
build volume and a rough tipping estimate. Writes out/checks.txt and returns the numbers for the README.

Overlap volumes come from boolean intersections of the solids; anything below TOL mm3 counts as clear
(touching faces give zero). The component solids are simple blocks built from params.py, so a pass means
"clear in CAD at these dimensions", not a fit test on the real parts.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

from build123d import Part

import params as P
from assembly import ROLE, box_items, box_to_world, stand_items
from clamp_tab import placed_tabs
from geom import fuse, overlap_volume, ycyl
from layout import BoxLayout, stand_stack
from lid import build_lid
from stand_base import support_inradius
from tray import build_tray

TOL = 0.01
OUT = Path(__file__).resolve().parent / "out"


def _row(rows, group, a, b, vol, expect="clear"):
    ok = (not math.isnan(vol)) and vol < TOL
    status = "PASS" if ok else ("FAIL" if expect == "clear" else "INFO")
    rows.append((group, a, b, vol, status))
    return ok


def box_checks(variant: str, switch: str) -> list:
    lay = BoxLayout(variant)
    printed = {
        "tray": build_tray(variant, switch),
        "lid": build_lid(variant, "X"),
    }
    tabs = placed_tabs(lay)
    if tabs:
        printed["clamp tabs"] = fuse(tabs)
    comps = lay.components(switch)
    comps.update(lay.plug_solids())
    rows = []
    group = f"box {variant}/{switch}"
    for pname, p in printed.items():
        for cname, c in comps.items():
            _row(rows, group, pname, cname, overlap_volume(p, c))
    # Boards and switch must not collide with each other either
    names = list(comps)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a.startswith("plug") or b.startswith("plug"):
                continue
            if {a.split("_")[0], b.split("_")[0]} <= {"ups", "cell"} or {a.split("_")[0], b.split("_")[0]} == {"uwb"}:
                continue  # parts of the same board
            _row(rows, group, a, b, overlap_volume(comps[a], comps[b]))
    # USB plug paths past the switch
    for a in [n for n in names if n.startswith("plug")]:
        for b in [n for n in names if n.startswith("switch")]:
            _row(rows, group, a, b, overlap_volume(comps[a], comps[b]))
    # Standoffs: STANDOFF_MARGIN clear of the header rows and their Dupont keep-out; screw heads clear of the pin ends
    if lay.standoffs:
        y = lay.y
        grown = fuse([ycyl(x, z, P.STANDOFF_D / 2 + P.STANDOFF_MARGIN, y(lay.b_d0), y(0.0)) for x, z in lay.standoffs])
        grown = lay.place(grown)
        for c in ("uwb_header_plastic", "uwb_dupont_envelope"):
            _row(rows, group, f"standoffs + {P.STANDOFF_MARGIN} mm", c, overlap_volume(grown, comps[c]))
        for hname, head in lay.standoff_screw_heads().items():
            _row(rows, group, hname, "uwb_front_pins", overlap_volume(head, comps["uwb_front_pins"]))

    # RF keep-out: no battery, metal or copper within RF_KEEPOUT of the antenna (sideways, forwards, up)
    keep = lay.rf_keepout()
    rf = {k: v for k, v in comps.items() if k.startswith(("ups", "cell", "switch"))}
    rf.update(lay.metal_solids())
    for name, solid in rf.items():
        _row(rows, f"RF {variant}/{switch}", "antenna keep-out", name, overlap_volume(keep, solid))
    _row(rows, f"RF {variant}/{switch}", "antenna keep-out", "plug_ups (charging cable, only while charging)",
         overlap_volume(keep, comps["plug_ups"]), expect="info")
    return rows


def stand_checks() -> tuple[list, list]:
    rows, stacks = [], []
    for variant, target, label in (("dwm", P.ANCHOR_ANTENNA_HEIGHT, "A1"), ("bu03", P.LANE_ANTENNA_HEIGHT, "LANE")):
        items, st = stand_items(variant, target)
        stacks.append(st)
        shapes = {n: s for n, s, _ in items}
        names = list(shapes)
        for i in range(len(names) - 1):
            _row(rows, f"stand {variant}", names[i], names[i + 1], overlap_volume(shapes[names[i]], shapes[names[i + 1]]))
        move = box_to_world(variant, st)
        box_parts = {n: move * s for n, s, _ in box_items(variant, label) if n in ("tray", "lid")}
        for bname, b in box_parts.items():
            _row(rows, f"stand {variant}", "stand_head", bname, overlap_volume(shapes["stand_head"], b))
        lay = BoxLayout(variant)
        for pname, plug in lay.plug_solids().items():
            for sname, s in shapes.items():
                _row(rows, f"stand {variant}", sname, f"{pname} (USB plug path)", overlap_volume(s, move * plug))
    return rows, stacks


def build_volume_rows(stl_dir: Path) -> list:
    rows = []
    if not stl_dir.exists():
        return rows
    import struct

    for stl in sorted(stl_dir.glob("*.stl")):
        data = stl.read_bytes()
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        if data[:5] == b"solid" and b"facet" in data[:400]:
            for line in data.decode(errors="ignore").splitlines():
                parts = line.split()
                if parts[:1] == ["vertex"]:
                    for k in range(3):
                        val = float(parts[k + 1])
                        lo[k], hi[k] = min(lo[k], val), max(hi[k], val)
        else:
            count = struct.unpack("<I", data[80:84])[0]
            for i in range(count):
                vals = struct.unpack("<12f", data[84 + 50 * i: 84 + 50 * i + 48])
                for j in range(3):
                    for k in range(3):
                        val = vals[3 + 3 * j + k]
                        lo[k], hi[k] = min(lo[k], val), max(hi[k], val)
        size = [hi[k] - lo[k] for k in range(3)]
        ok = size[0] <= P.BED_X - 2 * P.PRINT_MARGIN + 1e-6 and size[1] <= P.BED_Y - 2 * P.PRINT_MARGIN + 1e-6 \
            and size[2] <= P.BED_Z - P.PRINT_MARGIN + 1e-6 and abs(lo[2]) < 1e-3
        rows.append((stl.name, size, "PASS" if ok else "FAIL"))
    return rows


def _grams() -> dict:
    path = OUT / "print_estimates.csv"
    grams = {}
    if path.exists():
        with path.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                try:
                    grams[row["part"]] = float(row["grams"])
                except ValueError:
                    pass
    return grams


def tipping(variant: str, target: float, label: str, ballast: float) -> dict:
    """Static tipping estimate: tilt angle and horizontal push at the antenna that lift two leg tips."""
    grams = _grams()
    items, st = stand_items(variant, target)
    move = box_to_world(variant, st)
    lay = BoxLayout(variant)
    fill = {"stand": 0.55, "printed": 0.8}

    def printed_mass(stl_name: str, shape: Part, kind: str) -> float:
        if stl_name in grams:
            return grams[stl_name]
        return shape.volume / 1000.0 * P.PETG_DENSITY * fill[kind]

    masses = []  # (grams, x, y, z)
    seg_name = f"mast_segment_{ROLE[variant]}"
    head_name = f"stand_head_{ROLE[variant]}"
    for name, shape, _ in items:
        stl = "stand_base" if name == "stand_base" else (seg_name if name.startswith("mast") else head_name)
        c = shape.center()
        masses.append((printed_mass(stl, shape, "stand"), c.X, c.Y, c.Z))
    for name, shape, kind in box_items(variant, label):
        shape = move * shape
        c = shape.center()
        if name == "tray":
            masses.append((printed_mass(f"tray_{variant}_rocker", shape, "printed"), c.X, c.Y, c.Z))
        elif name == "lid":
            masses.append((printed_mass(f"lid_{variant}_{label}", shape, "printed"), c.X, c.Y, c.Z))
        elif name.startswith("clamp_tab"):
            masses.append((printed_mass("clamp_tab", shape, "printed"), c.X, c.Y, c.Z))
        elif name == "cell":
            masses.append((P.MASS["cell"], c.X, c.Y, c.Z))
        elif name == "ups_pcb":
            masses.append((P.MASS["ups"], c.X, c.Y, c.Z))
        elif name == "uwb_pcb":
            masses.append((P.MASS["dwm" if variant == "dwm" else "bu03"], c.X, c.Y, c.Z))
        elif name == "switch_body":
            masses.append((P.MASS["switch"] + P.MASS["screws_inserts"], c.X, c.Y, c.Z))
    if ballast:
        masses.append((ballast, 0.0, 0.0, P.BASE_FLOOR + 10.0))
    m = sum(w for w, *_ in masses)
    cx = sum(w * x for w, x, _, _ in masses) / m
    cy = sum(w * y for w, _, y, _ in masses) / m
    cz = sum(w * z for w, _, _, z in masses) / m
    r = support_inradius()
    e = math.hypot(cx, cy)
    worst = r - e  # tipping edge nearest to the centre of mass (conservative: offset taken towards it)
    angle = math.degrees(math.atan2(worst, cz))
    push = m / 1000.0 * 9.81 * worst / st["antenna"]
    return dict(variant=variant, label=label, ballast=ballast, mass=m, cg_z=cz, cg_offset=e, inradius=r,
                tilt_deg=angle, push_n=push, antenna=st["antenna"])


def run(write: bool = True) -> dict:
    rows = []
    for variant in ("dwm", "bu03"):
        for switch in P.SWITCH_TYPES:
            rows += box_checks(variant, switch)
    srows, stacks = stand_checks()
    rows += srows
    vol_rows = build_volume_rows(OUT / "stl")
    tips = []
    for variant, target, label in (("dwm", P.ANCHOR_ANTENNA_HEIGHT, "A1"), ("bu03", P.LANE_ANTENNA_HEIGHT, "LANE")):
        for ballast in (0.0, P.BALLAST_G):
            tips.append(tipping(variant, target, label, ballast))

    fails = [r for r in rows if r[4] == "FAIL"] + [r for r in vol_rows if r[2] == "FAIL"]
    lines = ["# Design checks (generated by checks.py)", ""]
    lines.append(f"Result: {'all checks pass' if not fails else str(len(fails)) + ' FAILED'}")
    lines.append(f"Interference pairs checked: {len(rows)}; overlap tolerance {TOL} mm3.")
    lines.append("")
    lines.append("## Box layout")
    for variant in ("dwm", "bu03"):
        lay = BoxLayout(variant)
        o = lay.outer
        lines.append(f"- {variant}: interior {lay.W_in:.1f} x {lay.D_in:.1f} x {lay.H_in:.1f} (W x D x H); outside "
                     f"{o['x1'] - o['x0']:.1f} x {o['y1'] - o['y0']:.1f} x {o['z1'] - o['z0']:.1f} incl. lid and screw ears; "
                     f"antenna centre {lay.antenna_z + P.WALL:.1f} above the box bottom; mount axis x = {lay.mount_x_out:.1f} "
                     f"(estimated centre of mass x = {lay.place_x(lay.cg_x_estimate):.1f}){'; layout mirrored (USB on the left edge)' if lay.mirrored else ''}")
        a = lay.ant
        lines.append(f"  antenna tip to top wall {lay.H_in - a['z1']:.1f} mm air + {P.TOP_WALL} mm PETG")
        if lay.standoffs:
            b = lay.b
            holes = ", ".join(f"({hu:g}, {hv:g})" for hu, hv in b["holes"])
            gap = min(abs(hu - ru) - b["header_pitch"] / 2 - P.STANDOFF_D / 2 for hu, _ in b["holes"] for ru in b["header_u"])
            lines.append(f"  board on {len(lay.standoffs)} standoffs at (u, v) {holes}: {P.STANDOFF_D:g} mm dia x "
                         f"{lay.b_d0:g} mm, {P.STANDOFF_SCREW} each; {gap:.2f} mm from the header rows; screws "
                         f"{min(hv for _, hv in b['holes']):g} mm from the antenna edge")
    lines.append("")
    lines.append("## Stand height stack")
    for st in stacks:
        lines.append(f"- {st['variant']}: target {st['target']:.0f} mm, {st['segments']} segment(s) of "
                     f"{st['segment_body']:.1f} mm body (+{P.SPIGOT_LEN:.0f} mm spigot), head neck {st['neck']:.1f} mm, "
                     f"box bottom at {st['box_bottom']:.1f} mm, antenna centre at {st['antenna']:.1f} mm")
    lines.append("")
    lines.append("## Tipping estimate (static, rigid, on a level floor)")
    for t in tips:
        lines.append(f"- {t['variant']} at {t['antenna']:.0f} mm, ballast {t['ballast']:.0f} g: total {t['mass']:.0f} g, "
                     f"centre of mass {t['cg_z']:.0f} mm high and {t['cg_offset']:.0f} mm off the mast axis, support "
                     f"inradius {t['inradius']:.0f} mm -> tips at {t['tilt_deg']:.0f} deg tilt or a {t['push_n']:.2f} N "
                     f"({t['push_n'] / 9.81 * 1000:.0f} gf) sideways push at the antenna")
    lines.append("")
    lines.append("## Build volume (print pose, K1C 220 x 220 x 250 with margin)")
    for name, size, status in vol_rows:
        lines.append(f"- {status} {name}: {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f}")
    lines.append("")
    lines.append("## Interference and keep-out (overlap volume in mm3)")
    for group, a, b, vol, status in rows:
        lines.append(f"- {status} [{group}] {a} vs {b}: {vol:.3f}")
    text = "\n".join(lines) + "\n"
    if write:
        OUT.mkdir(exist_ok=True)
        (OUT / "checks.txt").write_text(text, encoding="utf-8")
    return dict(rows=rows, fails=fails, stacks=stacks, tips=tips, text=text)


if __name__ == "__main__":
    result = run()
    print(result["text"][:3000])
    print("FAILS:", result["fails"])
