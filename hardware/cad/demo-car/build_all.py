"""Build every demo car part, export STEP and STL, the assembly STEP, previews and checks.

Usage: python build_all.py [--no-render] [--slice [path to orca-slicer]]

Outputs in out/:
  step/<part>.step       each printed part in vehicle coordinates (X forward, Y left, Z up)
  stl/<part>.stl         each printed part in its print orientation, ready to slice
  demo-car-assembly.step printed parts and the bought parts at the default parameters
  preview-*.png          assembly views and a sheet of the parts in print orientation
  checks.txt             interference, wheel clearance, ground clearance and bed fit
  print-estimates.md     (with --slice) OrcaSlicer time and filament per plate
"""

import os
import sys
import time

from build123d import Pos, export_step

import assembly
import body
import cover
import deck
import deck_spacer
import mast
import motor_clamp
import params as P
import render
import wheel
from common import OUT, export_part

PARTS = [  # name, module, quantity
    ("body", body, 1),
    ("deck", deck, 1),
    ("deck_spacer", deck_spacer, 1),
    ("motor_clamp", motor_clamp, 4),
    ("wheel", wheel, 4),
    ("mast", mast, 1),
    ("cover", cover, 1),   # optional
]


def main(argv):
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    report = ["# Demo car checks at the default parameters", ""]
    errors = P.check()
    report.append("parameter checks: " + ("ok" if not errors else "; ".join(errors)))

    # printed parts
    printed = {}
    for name, mod, qty in PARTS:
        car = mod.build()
        pose = mod.print_pose(car)
        export_part(name, car, pose)
        bb = pose.bounding_box()
        fits = bb.size.X <= P.BED_X and bb.size.Y <= P.BED_Y and bb.size.Z <= P.BED_Z
        printed[name] = pose
        report.append(f"{name} x{qty}: {car.volume / 1000:.1f} cm3 each, print envelope "
                      f"{bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm, "
                      f"{'fits' if fits else 'DOES NOT FIT'} the K1C bed")
        print(report[-1])

    # assembly and checks
    items = assembly.build_parts()
    hits = assembly.interference(items)
    report += ["", "## Interference (common volume above 0.01 mm3 between any two solids)"]
    report += [f"FAIL {a} / {b}: {v:.2f} mm3" for a, b, v in hits] or ["none"]
    report += ["", "## Wheels and turning"] + assembly.wheel_checks(items)
    report += ["", "## Clearances"] + assembly.clearance_checks(items)
    export_step(assembly.assembly_compound(items), os.path.join(OUT, "demo-car-assembly.step"))
    with open(os.path.join(OUT, "checks.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(report) + "\n")
    print("\n".join(report[report.index("## Interference (common volume above 0.01 mm3 between any two solids)"):]))

    if "--no-render" not in argv:
        vis = [(s, c) for n, s, c, _ in items if not n.endswith(("envelope", "keepout"))]
        render.render(vis, os.path.join(OUT, "preview-assembly-front-left.png"), azimuth=-50,
                      elevation=28, title="Demo car, front left (board, deck, body, wheels, BU03 mast)")
        render.render(vis, os.path.join(OUT, "preview-assembly-rear-right.png"), azimuth=-150,
                      elevation=22, size=(1000, 1100), title="Demo car, rear right (BU03 mast)")
        render.render(vis, os.path.join(OUT, "preview-assembly-left.png"), azimuth=90, elevation=0,
                      title="Demo car, left side")
        render.render(vis, os.path.join(OUT, "preview-assembly-top.png"), azimuth=-90.01,
                      elevation=89.9, title="Demo car, top (front at the top)")
        no_deck = [(s, c) for n, s, c, _ in items
                   if not n.endswith(("envelope", "keepout")) and not n.startswith(
                       ("deck", "board", "rocker", "toggle", "mast", "bu03", "cover"))]
        no_cover = [(s, c) for n, s, c, _ in items
                    if not n.endswith(("envelope", "keepout")) and n != "cover"]
        render.render(no_cover, os.path.join(OUT, "preview-assembly-no-cover.png"), azimuth=-50,
                      elevation=28, title="Demo car without the optional cover")
        render.render(no_deck, os.path.join(OUT, "preview-chassis-open.png"), azimuth=-50,
                      elevation=45, title="Body with motors, clamps, battery and BMS (deck removed)")
        sheet, x = [], 0.0
        colours = {"body": (110, 190, 120), "deck": (225, 225, 225), "deck_spacer": (200, 200, 200), "motor_clamp": (230, 140, 60),
                   "wheel": (55, 55, 60), "mast": (90, 140, 220), "cover": (240, 240, 235)}
        for name, pose in printed.items():
            bb = pose.bounding_box()
            sheet.append((Pos(x - bb.min.X, 0, 0) * pose, colours[name]))
            x += bb.size.X + 15
        render.render(sheet, os.path.join(OUT, "preview-print-parts.png"), azimuth=-70, elevation=40,
                      size=(1600, 700), title="Printed parts in print orientation: body, deck, deck spacer, "
                      "motor clamp (x4), wheel (x4), mast, optional cover")

    if "--slice" in argv:
        import slice_estimate
        i = argv.index("--slice")
        exe = argv[i + 1] if len(argv) > i + 1 and not argv[i + 1].startswith("--") else None
        slice_estimate.main(["slice_estimate.py"] + ([exe] if exe else []))
    print(f"done in {time.time() - t0:.0f} s")
    return 1 if hits or errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
