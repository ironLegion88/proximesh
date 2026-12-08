"""Rebuild every output of the Glyph node box into out/.

    python build_all.py                      parts, assembly, fit check, previews
    python build_all.py --orca <orca-slicer> also slice the printable STLs for time and filament estimates
    python build_all.py --no-previews        skip the PNG previews (faster)

Outputs (out/):
  base_rocker.step/.stl, base_toggle.step/.stl     base tray for a snap-in rocker or a mini toggle switch
  lid_<role>.stl (five roles), lid_coordinator.step lids, label engraved; STL face down for printing
  keycaps_set.step/.stl, keycaps_x5.stl            four caps per node; x5 = one plate for all five nodes
  assembly.step                                     closed box with every component stand-in
  checks.md                                         interference, clearance and antenna keep-out report
  dimensions.md                                     main dimensions and part volumes
  print_estimates.md                                with --orca
  preview/*.png, preview/drawing.svg                shaded views; 1:1 top, front and left line drawing
STEP files are in the assembly frame (face up); STL files are in print orientation.
"""

import argparse
import time
from pathlib import Path

from build123d import Box, Compound, ExportSVG, Pos, export_step

import assembly as A
import components as C
import params as P
import render as R
from base import export as export_base
from base import make_base
from keycaps import caps_in_assembly
from keycaps import export as export_caps
from lid import add_label, make_lid_blank
from lid import export as export_lid

HERE = Path(__file__).parent
OUT = HERE / "out"
PREV = OUT / "preview"
JUMPERS = ["jumpers_tft", "jumpers_touch", "jumpers_keys"]


def log(msg, t0=[time.time()]):
    print(f"[{time.time() - t0[0]:6.0f} s] {msg}", flush=True)


def _cut(shape, axis, value, keep_above=True):
    big = 1000.0
    lo, hi = (value, value + big) if keep_above else (value - big, value)
    if axis == "y":
        half = Pos(0, (lo + hi) / 2, 0) * Box(big, hi - lo, big)
    else:
        half = Pos((lo + hi) / 2, 0, 0) * Box(hi - lo, big, big)
    return shape & half


def previews(printed, switch):
    PREV.mkdir(parents=True, exist_ok=True)
    nom = C.all_components(0.0, switch)
    col = R.COLORS

    def comp_items(groups, dz=0.0, alpha=1.0):
        items = []
        for g in groups:
            key = "screws" if g.startswith("screws") else g
            items.append((Pos(0, 0, dz) * C.fused(nom[g]), col[key], alpha))
        return items

    base_groups = ["ups", "carrier", "switch", "screws_lid", "screws_carrier"]
    lid_groups = ["tft", "keys", "screws_tft", "screws_keys"]
    lid, base, caps = printed["lid"], printed["base"], printed["caps"]

    R.render([(lid, col["lid"], 1.0), (caps, col["caps"], 1.0)], PREV / "lid_face.png", elev=55, azim=-70,
             title="Lid, face (COORDINATOR) with key caps")
    R.render([(lid, col["lid"], 1.0)], PREV / "lid_underside.png", elev=-55, azim=-70,
             title="Lid, underside: glass pocket, TFT and keys bosses, insert bosses, columns, snap tabs")
    R.render([(base, col["base"], 1.0)], PREV / "base_front_left.png", elev=35, azim=-60,
             title="Base: front wall with Glyph USB-C opening")
    R.render([(base, col["base"], 1.0)], PREV / "base_back_left.png", elev=35, azim=150,
             title=f"Base: left wall with HW-465A USB-C and {switch} switch openings")
    R.render([(base, col["base"], 1.0)], PREV / "base_bottom.png", elev=-60, azim=-60,
             title="Base underside: four lid screws, vents")
    R.render([(base, col["base"], 1.0)] + comp_items(base_groups + JUMPERS), PREV / "base_with_boards.png",
             elev=60, azim=-70, title="Base with HW-465A (one cell), carrier rev B, switch and jumper route")
    R.render([(caps, col["caps"], 1.0)], PREV / "keycaps.png", elev=60, azim=-90, max_edge=1.0,
             title="Key caps in place: UP, OK, DOWN, BACK")
    R.render([(base, col["base"], 1.0), (lid, col["lid"], 1.0), (caps, col["caps"], 1.0)]
             + comp_items(["tft", "plug_ups", "plug_glyph"]), PREV / "assembly.png", elev=30, azim=-60,
             title="Closed node box with the TFT and USB-C plugs")
    dz = 55.0
    R.render([(base, col["base"], 1.0)] + comp_items(base_groups)
             + [(Pos(0, 0, dz) * lid, col["lid"], 1.0), (Pos(0, 0, dz) * caps, col["caps"], 1.0)]
             + comp_items(lid_groups, dz), PREV / "assembly_exploded.png", elev=-25, azim=-60,
             title="Exploded from below: lid group raised 55 mm")
    # sections
    allp = [(base, col["base"]), (lid, col["lid"]), (caps, col["caps"])]
    allc = [(C.fused(nom[g]), col["screws" if g.startswith("screws") else g])
            for g in ["tft", "keys", "ups", "carrier", *JUMPERS, "switch", "screws_lid", "screws_carrier",
                      "screws_tft", "screws_keys"]]
    for name, axis, v, elev, azim, title in [
        ("section_y34", "y", 34.0, 0, -90, "Section Y = 34 (through TFT, HW-465A cell, OK key), seen from the front"),
        ("section_y22", "y", 22.5, 0, -90, "Section Y = 22.5 (TFT-to-J2 jumpers, HW-465A USB-C, DOWN key)"),
        ("section_x116", "x", 116.5, 0, 180, "Section X = 116.5 (Glyph USB-C, keys column), seen from the left"),
    ]:
        items = []
        for s, c in allp + allc:
            cs = _cut(s, axis, v)
            if cs is not None and cs.volume > 1e-6:
                items.append((cs, c, 1.0))
        R.render(items, PREV / f"{name}.png", elev=elev, azim=azim, title=title, size=(11, 5))


def drawing_svg(printed, switch, path):
    """1:1 line drawing (visible edges): top view above the front view, left-wall view on the left."""
    import warnings

    nom = C.all_components(0.0, switch)
    closed = Compound(children=[printed["base"], printed["lid"], printed["caps"], C.fused(nom["tft"]),
                                C.fused(nom["plug_ups"]), C.fused(nom["plug_glyph"])])
    far, gap = 1000.0, 45.0  # gap leaves room for the USB-C plugs sticking out of the walls
    zc = P.FACE_Z / 2
    views = [  # (viewport origin, up, look-at, offset of the view on the sheet)
        ((P.CX, P.CY, far), (0, 1, 0), (P.CX, P.CY, 0), (0.0, P.FACE_Z / 2 + gap + P.W_OUT / 2)),
        ((P.CX, -far, zc), (0, 0, 1), (P.CX, 0, zc), (0.0, 0.0)),
        ((-far, P.CY, zc), (0, 0, 1), (0, P.CY, zc), (-(P.L_OUT / 2 + gap + P.W_OUT / 2), 0.0)),
    ]
    exp = ExportSVG(scale=1.0, margin=5.0)
    exp.add_layer("visible", line_weight=0.25)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        for origin, up, at, (dx, dy) in views:
            vis, _ = closed.project_to_viewport(origin, up, at)
            exp.add_shape([Pos(dx, dy, 0) * e for e in vis], layer="visible")
    exp.write(str(path))


def dimensions_md(parts):
    rows = [
        ("Outer length x width x height", f"{P.L_OUT:.1f} x {P.W_OUT:.1f} x {P.FACE_Z:.1f} mm"),
        ("Seam height (base walls)", f"{P.Z_SPLIT:.1f} mm"),
        ("Walls / floor / lid plate", f"{P.WALL} / {P.FLOOR} / {P.LID_T} mm"),
        ("HW-465A PCB underside / holder top", f"{P.UPS_PCB_Z:.1f} / {P.UPS_TOP_Z:.1f} mm"),
        ("TFT PCB back / front, glass front", f"{P.TFT_PCB_BACK_Z:.1f} / {P.TFT_PCB_FRONT_Z:.1f}, {P.GLASS_FRONT_Z:.1f} mm"),
        ("Keys board top", f"{P.KEYS_PCB_TOP_Z:.1f} mm"),
        ("Carrier top / Glyph PCB underside", f"{P.CARRIER_TOP_Z:.1f} / {P.GLYPH_PCB_Z:.1f} mm"),
        ("Glyph USB-C centre (front wall)", f"X {P.carrier_xy(P.GLYPH_CX, 0)[0]:.1f}, Z {P.GLYPH_USBC_ZC:.2f} mm"),
        ("HW-465A USB-C centre (left wall)", f"Y {P.UPS_Y0 + P.UPS_USBC_V:.1f}, Z {P.UPS_USBC_ZC:.2f} mm"),
        ("Power switch centre (left wall)", f"Y {P.PWR_SW_Y:.1f}, Z {P.PWR_SW_Z:.1f} mm"),
        ("Key cap stem / hole / flange", f"{P.CAP_D:.2f} / {P.CAP_HOLE_D:.2f} / {P.CAP_FLANGE_D:.2f} mm"),
    ]
    lines = ["# Node box dimensions", "", "Generated by `build_all.py`. Z from the underside of the base; origin at the "
             "inner left-front corner (see `params.py`).", "", "| item | value |", "|---|---|"]
    lines += [f"| {a} | {b} |" for a, b in rows]
    lines += ["", "| part | solid volume cm3 | solid mass g (PETG 1.27 g/cm3, 100 % infill) |", "|---|---|---|"]
    for name, part in parts.items():
        v = part.volume / 1000
        lines.append(f"| {name} | {v:.1f} | {v * 1.27:.0f} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orca", help="path to the orca-slicer executable (adds print_estimates.md)")
    ap.add_argument("--no-previews", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    P.check()

    bases = {}
    for kind in ("rocker", "toggle"):
        bases[kind] = make_base(kind)
        export_base(bases[kind], f"base_{kind}", OUT)
        log(f"base_{kind}: {bases[kind].volume / 1000:.1f} cm3")

    blank = make_lid_blank()
    lids = {}
    for role in P.ROLES:
        lids[role] = add_label(blank, role)
        export_lid(lids[role], role, OUT, step=(role == P.LABEL))
        log(f"lid {role}: {lids[role].volume / 1000:.1f} cm3")

    export_caps(OUT)
    caps = None
    for c in caps_in_assembly().values():
        caps = c if caps is None else caps + c
    log("key caps")

    variants = []
    for kind in ("rocker", "toggle"):
        printed = {"base": bases[kind], "lid": lids[P.LABEL], "caps": caps}
        res = A.run_checks(printed, kind, log=log)
        variants.append((kind, res))
    (OUT / "checks.md").write_text(A.report_md(variants), encoding="utf-8")
    n_fail = sum(len(r["fails"]) for _, r in variants)
    log(f"fit check: {n_fail} failures (out/checks.md)")

    printed = {"base": bases[P.PWR_SW], "lid": lids[P.LABEL], "caps": caps}
    export_step(A.assembly_compound(printed, P.PWR_SW), str(OUT / "assembly.step"))
    log("assembly.step")

    parts = {"base (rocker)": bases["rocker"], "base (toggle)": bases["toggle"], f"lid ({P.LABEL})": lids[P.LABEL],
             "key caps, one set of four": caps}
    (OUT / "dimensions.md").write_text(dimensions_md(parts), encoding="utf-8")

    if not args.no_previews:
        previews(printed, P.PWR_SW)
        drawing_svg(printed, P.PWR_SW, PREV / "drawing.svg")
        log("previews")

    if args.orca:
        import subprocess
        import sys

        subprocess.run([sys.executable, str(HERE / "slice_estimate.py"), args.orca], check=False)
        log("print estimates")

    if n_fail:
        raise SystemExit(f"{n_fail} fit-check failures, see out/checks.md")


if __name__ == "__main__":
    main()
