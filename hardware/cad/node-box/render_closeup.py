"""Stand-less close-up of the open Glyph node box for presentations: transparent PNG plus a JSON.

Usage: python render_closeup.py [output folder] [--quick]

Writes node-box-open.png (base with the HW-465A UPS, the carrier with the Glyph, the power switch; lid,
TFT and keys removed) and node-box-open.json with the image size and, per component, a description and the pixel
(x, y) of a visible point on it for an arrow tip. Uses the demo car's z-buffer renderer.
"""

import importlib.util
import sys
import time
from pathlib import Path

import components as C
from base import make_base
import params as P

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("car_render", HERE.parent / "demo-car" / "render.py")
car_render = importlib.util.module_from_spec(spec)
spec.loader.exec_module(car_render)

COLOURS = {
    "base": (237, 237, 230), "ups": (51, 89, 179), "cell": (217, 89, 38), "carrier": (38, 128, 64),
    "glyph": (140, 80, 180), "holder": (95, 105, 135), "socket": (45, 45, 50), "metal": (180, 180, 186), "dark": (50, 50, 55),
}
# name -> (group, sub-parts, colour, description); fused per name so every component is one picture element
PARTS = [
    ("ups_pcb", "ups", ["pcb", "under"], "ups", "HW-465A UPS board (18650 charger and 5 V boost)"),
    ("ups_holder", "ups", ["holder"], "holder", "18650 cell holder (the cell sits inside)"),
    ("ups_usbc", "ups", ["usbc"], "metal", "UPS board USB-C charging socket"),
    ("carrier_pcb", "carrier", ["pcb"], "carrier", "Node carrier PCB"),
    ("glyph_sockets", "carrier", ["sockets"], "socket", "Female sockets for the Glyph"),
    ("glyph", "carrier", ["glyph"], "glyph", "Glyph ESP32-S3 module"),
    ("glyph_usbc", "carrier", ["glyph_usbc"], "metal", "Glyph USB-C port"),
    ("connectors", "carrier", ["j3_ups", "j1_uwb"], "dark", "JST-XH connectors for the UPS and UWB leads"),
    ("power_switch", "switch", ["lever", "nut_out", "bushing", "nut_in", "body"], "dark", "Power toggle switch"),
    ("carrier_screws", "screws_carrier", ["screws"], "metal", "Carrier mounting screws"),
]


def main(argv):
    folder = Path(next((a for a in argv[1:] if not a.startswith("--")), HERE / "out" / "presentation"))
    ss = 1 if "--quick" in argv else 2
    folder.mkdir(parents=True, exist_ok=True)
    nom = C.all_components(0.0, P.PWR_SW)
    named = [(make_base(P.PWR_SW), COLOURS["base"], "base")]
    desc = {"base": "Printed base tray (box body)"}
    for name, group, subs, colour, what in PARTS:
        named.append((C.fused({k: nom[group][k] for k in subs}), COLOURS[colour], name))
        desc[name] = what
    az, el = -70, 48
    t0 = time.time()
    info = {}
    car_render.render(named, str(folder / "node-box-open.png"), azimuth=az, elevation=el, size=(2400, 1800), ss=ss,
                      transparent=True, info=info, margin=0.04, ambient=0.6, edge_dz=4.0, id_edges=True)
    car_render.write_anchor_json(folder / "node-box-open.json", "node-box-open.png", info, desc,
                                 {"azimuth": az, "elevation": el})
    print(f"node-box-open: {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main(sys.argv)
