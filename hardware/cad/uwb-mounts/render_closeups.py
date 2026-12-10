"""Stand-less close-ups of the UWB kit boxes for presentations: transparent PNGs plus a JSON per image.

Usage: python render_closeups.py [output folder] [--quick]

Writes anchor-dwm.png (closed), anchor-dwm-open.png (pulled apart), lane-bu03.png (closed) and
lane-bu03-open.png, each with a .json holding the image size and, per component, a description and the pixel (x, y)
of a visible point on it for an arrow tip. Uses the demo car's z-buffer renderer; the stands are left out.
"""

import importlib.util
import os
import sys
import time
from pathlib import Path

import assembly as A

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("car_render", HERE.parent / "demo-car" / "render.py")
car_render = importlib.util.module_from_spec(spec)
spec.loader.exec_module(car_render)

KIT = {"dwm": "Qorvo DWM3001CDK", "bu03": "Ai-Thinker BU03-Kit"}
BOARD_WORD = {"dwm": "DWM3001CDK board", "bu03": "BU03-Kit board"}
VIEWS = {  # variant, state -> (azimuth, elevation); camera conventions of render.camera
    ("dwm", "closed"): (-60, 22), ("dwm", "open"): (-125, 22),
    ("bu03", "closed"): (-60, 22), ("bu03", "open"): (-55, 22),
}
FILES = {("dwm", "closed"): "anchor-dwm", ("dwm", "open"): "anchor-dwm-open",
         ("bu03", "closed"): "lane-bu03", ("bu03", "open"): "lane-bu03-open"}
LABEL = {"dwm": "A1", "bu03": "LANE"}


def describe(variant):
    kit = KIT[variant]
    d = {
        "tray": "Printed tray (box body)",
        "lid": f"Printed lid, engraved {LABEL[variant]}",
        "ups_pcb": "HW-465A UPS board (18650 charger and 5 V boost)",
        "ups_holders": "18650 cell holder of the UPS board",
        "ups_back_parts": "Components on the back of the UPS board",
        "ups_usbc": "UPS board USB-C charging socket",
        "cell": "18650 lithium cell",
        "uwb_pcb": f"{kit} board",
        "uwb_antenna": f"{kit} UWB antenna",
        "uwb_usb1": f"{kit} USB-C port",
        "uwb_usb2": f"{kit} second USB-C port",
        "uwb_header_plastic": f"{kit} header plastic",
        "switch_body": "Power switch body",
        "switch_bezel": "Power switch bezel",
    }
    for i in range(1, 5):
        d[f"clamp_tab_{i}"] = f"Printed clamp tab {i}, holds the UWB board down"
    return d


def main(argv):
    folder = Path(next((a for a in argv[1:] if not a.startswith("--")), HERE / "out" / "presentation"))
    ss = 1 if "--quick" in argv else 2
    folder.mkdir(parents=True, exist_ok=True)
    for variant in ("dwm", "bu03"):
        label = LABEL[variant]
        desc = describe(variant)
        for state in ("closed", "open"):
            if state == "closed":
                items = A.box_items(variant, label)
            else:
                items = A.exploded_box_items(variant, label)
            named = [(s, tuple(255 * v for v in A.PART_COLORS[c]), n) for n, s, c in items]
            missing = [n for _, _, n in named if n not in desc]
            if missing:
                raise SystemExit(f"no description for {missing}")
            az, el = VIEWS[(variant, state)]
            name = FILES[(variant, state)]
            t0 = time.time()
            info = {}
            car_render.render(named, str(folder / (name + ".png")), azimuth=az, elevation=el, size=(2400, 2000), ss=ss,
                              transparent=True, info=info, margin=0.04, ambient=0.6, edge_dz=4.0, id_edges=True)
            car_render.write_anchor_json(folder / (name + ".json"), name + ".png", info, desc,
                                         {"azimuth": az, "elevation": el})
            print(f"{name}: {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main(sys.argv)
