"""Exploded view of the demo car for presentations: PNGs with a transparent background and a JSON per image.

Usage: python render_exploded.py [output folder] [--quick]

Writes car-exploded.png (isometric-style), car-exploded-front.png (plainer, low front-left view) and a .json next to
each with the image size and, for every component, a short description and the pixel (x, y) of a visible point on
the part for an arrow tip, computed from the same projection as the picture. Uses assembly.exploded_parts(); the
normal assembly output is not touched.
"""

import os
import sys
import time

import assembly
import render
from common import OUT

DESCRIPTIONS = {
    "body": "Printed chassis tub (PETG)",
    "deck": "Printed deck carrying the board standoffs and the two toggle switches",
    "deck_spacer": "Printed spacer frame between body and deck",
    "mast": "Printed mast carrying the BU03-Kit",
    "cover": "Optional printed lattice cover over the board",
    "battery": "3S 2600 mAh battery pack",
    "bms": "Optional TDT 3S battery management board",
    "board": "Car controller PCB, 100 x 70 mm",
    "glyph_s3": "Glyph ESP32-S3 on sockets",
    "drv8833_right": "DRV8833 motor driver, right side",
    "drv8833_left": "DRV8833 motor driver, left side",
    "mp1584_5v": "MP1584 buck, 5 V logic rail",
    "mp1584_motor_right": "MP1584 buck, 10 V right motor rail",
    "mp1584_motor_left": "MP1584 buck, 10 V left motor rail",
    "sockets_glyph": "Female sockets for the Glyph",
    "sockets_drv_right": "Female sockets for the right DRV8833",
    "sockets_drv_left": "Female sockets for the left DRV8833",
    "toggle_main": "Main power toggle switch",
    "toggle": "Motor kill toggle switch",
    "bu03_pcb": "BU03-Kit UWB board",
    "bu03_parts": "BU03-Kit module and antenna",
}
CORNER_NAME = {"FL": "front left", "FR": "front right", "RL": "rear left", "RR": "rear right"}
for tag, label in CORNER_NAME.items():
    DESCRIPTIONS[f"motor_{tag}"] = f"N20 encoder gear motor, {label}"
    DESCRIPTIONS[f"clamp_{tag}"] = f"Printed motor clamp, {label}"
    DESCRIPTIONS[f"wheel_{tag}"] = f"Printed 60 mm wheel with rubber bands, {label}"

LIGHTER = {"wheel": (105, 105, 115)}   # the stock wheel colour is nearly black once shaded

VIEWS = [  # file, azimuth, elevation, size
    ("car-exploded", 40, 30, (2600, 2200)),
    ("car-exploded-front", 25, 20, (2400, 2200)),
]


def main(argv):
    folder = next((a for a in argv[1:] if not a.startswith("--")), os.path.join(OUT, "presentation"))
    ss = 1 if "--quick" in argv else 2
    os.makedirs(folder, exist_ok=True)
    items = assembly.exploded_parts()
    named = [(s, LIGHTER.get(n[:5], rgb), n) for n, s, rgb, _ in items]
    unknown = [n for _, _, n in named if n not in DESCRIPTIONS]
    if unknown:
        raise SystemExit(f"no description for: {unknown}")
    for name, az, el, size in VIEWS:
        t0 = time.time()
        info = {}
        render.render(named, os.path.join(folder, name + ".png"), azimuth=az, elevation=el, size=size, ss=ss,
                      transparent=True, info=info, margin=0.03, ambient=0.5, edge_dz=4.0, id_edges=True)
        render.write_anchor_json(os.path.join(folder, name + ".json"), name + ".png", info, DESCRIPTIONS,
                                 {"azimuth": az, "elevation": el})
        print(f"{name}: {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main(sys.argv)
