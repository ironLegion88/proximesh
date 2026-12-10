"""Rebuild every part, the assemblies, the preview images and the design checks into out/.

    python build_all.py            # parts, assemblies, previews, checks
    python build_all.py --no-png   # skip the preview images (faster)

Print-time estimates are a separate step (slice_estimate.py) because they need OrcaSlicer.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from build123d import export_step, export_stl

import checks
import params as P
import render
from assembly import ROLE, box_items, exploded_box_items, exploded_items, full_items, to_compound
from clamp_tab import build_tab
from clamp_tab import print_pose as tab_pose
from layout import BoxLayout, stand_stack
from lid import build_lid
from lid import print_pose as lid_pose
from mast_segment import build_segment
from mast_segment import print_pose as segment_pose
from stand_base import build_base
from stand_base import print_pose as base_pose
from stand_head import build_head
from stand_head import print_pose as head_pose
from tray import build_tray
from tray import print_pose as tray_pose

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
LABELS = {"dwm": ("A1", "A2", "A3"), "bu03": ("LANE",)}
TARGET = {"dwm": P.ANCHOR_ANTENNA_HEIGHT, "bu03": P.LANE_ANTENNA_HEIGHT}


def part_list() -> list[tuple[str, object, object, str]]:
    """(name, part in the use frame, part in the print pose, preview colour)."""
    parts = []
    for variant in ("dwm", "bu03"):
        for switch in P.SWITCH_TYPES:
            t = build_tray(variant, switch)
            parts.append((f"tray_{variant}_{switch}", t, tray_pose(t), "print"))
        for label in LABELS[variant]:
            lid = build_lid(variant, label)
            parts.append((f"lid_{variant}_{label}", lid, lid_pose(lid), "print"))
    tab = build_tab()
    parts.append(("clamp_tab", tab, tab_pose(tab), "print"))
    base = build_base()
    parts.append(("stand_base", base, base_pose(base), "stand"))
    for variant in ("dwm", "bu03"):
        st = stand_stack(variant, TARGET[variant])
        if st["segments"]:
            seg = build_segment(st["segment_body"])
            parts.append((f"mast_segment_{ROLE[variant]}", seg, segment_pose(seg), "stand"))
        head = build_head(st["neck"])
        parts.append((f"stand_head_{ROLE[variant]}", head, head_pose(head), "stand"))
    return parts


def main(argv: list[str]) -> None:
    pngs = "--no-png" not in argv
    t0 = time.time()
    for sub in ("step", "stl", "assembly", "preview"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    parts = part_list()
    for name, use, pose, colour in parts:
        export_step(use, OUT / "step" / f"{name}.step")
        export_stl(pose, OUT / "stl" / f"{name}.stl", tolerance=0.02, angular_tolerance=0.2)
        if pngs:
            render.render([(pose, colour)], OUT / "preview" / f"{name}.png", view=(30, -55), title=f"{name} (print pose)",
                          size=(6, 6))
        print(f"{time.time() - t0:6.1f} s  {name}")

    for variant in ("dwm", "bu03"):
        label = LABELS[variant][0]
        items, st = full_items(variant, label, TARGET[variant])
        export_step(to_compound(items, f"{ROLE[variant]}_{label}"), OUT / "assembly" / f"{ROLE[variant]}_{label}_assembly.step")
        box = box_items(variant, label)
        export_step(to_compound(box, f"kit_box_{variant}"), OUT / "assembly" / f"kit_box_{variant}_assembly.step")
        if pngs:
            colours = {"printed": "print", "stand": "stand", "ups": "ups", "cell": "cell", "pcb": "pcb_green",
                       "metal": "metal", "dark": "plug"}
            render.render([(s, colours[c]) for _, s, c in items], OUT / "preview" / f"{ROLE[variant]}_{label}_assembly.png",
                          view=(15, -60), title=f"{ROLE[variant]} stand, antenna centre {st['antenna']:.0f} mm", size=(7, 9))
            inside = [(s, colours[c]) for n, s, c in box if n != "lid"]
            render.render(inside, OUT / "preview" / f"kit_box_{variant}_open.png", view=(15, -75),
                          title=f"kit box {variant}, lid off", size=(7, 7))
            lay = BoxLayout(variant)
            render.render([(s, colours[c]) for n, s, c in box if n != "lid"] + [(lay.rf_keepout(), "keepout", 0.25)],
                          OUT / "preview" / f"kit_box_{variant}_rf_keepout.png", view=(15, -75),
                          title=f"kit box {variant}: antenna keep-out (red)", size=(7, 7))
            # exploded views, seen from the UWB board's side (the DWM box is mirrored)
            render.render([(s, colours[c]) for _, s, c in exploded_box_items(variant, label)],
                          OUT / "preview" / f"kit_box_{variant}_exploded.png", view=(22, -125 if variant == "dwm" else -55),
                          title=f"kit box {variant}, exploded", size=(8, 8))
            ex, _ = exploded_items(variant, label, TARGET[variant])
            render.render([(s, colours[c]) for _, s, c in ex], OUT / "preview" / f"{ROLE[variant]}_{label}_exploded.png",
                          view=(15, -125 if variant == "dwm" else -55), title=f"{ROLE[variant]} {label}, exploded", size=(8, 11))
        print(f"{time.time() - t0:6.1f} s  assembly {variant}")

    result = checks.run()
    print(f"{time.time() - t0:6.1f} s  checks: {'all pass' if not result['fails'] else 'FAILURES, see out/checks.txt'}")


if __name__ == "__main__":
    main(sys.argv)
