"""Node keys board: UP, OK, DOWN and BACK on one ADC line, plus the status LED.

Run with KiCad's Python:  "<KiCad install>/bin/python" hardware/pcb/node-keys/build.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import pcbgen  # noqa: E402
from pcbgen import Part, Spec  # noqa: E402

# Key centres (board coordinates, origin top-left, Y down). The enclosure's key caps use the same numbers.
# Four keys: UP, OK and DOWN in a column, BACK to the lower right. The touch screen does the rest.
KEYS = {
    "UP": (20.0, 11.0),
    "OK": (20.0, 23.0),
    "DOWN": (20.0, 35.0),
    "BACK": (34.0, 33.0),
}
LED = (34.0, 10.0)            # status LED centre
# Ladder: 10 k pull-up to KEYS_REF (a carrier GPIO driven high, 3.3 V); each key pulls KEYS to GND through its
# resistor (OK directly).
# Volts at the ADC: OK 0, UP 0.60, DOWN 1.06, BACK 1.65, none 3.3.
LADDER = {"UP": "2k2", "DOWN": "4k7", "BACK": "10k"}


def switch(ref, key):
    cx, cy = KEYS[key]
    pads = {"1": "KEYS", "2": "GND" if key == "OK" else f"K_{key}"}
    return Part(ref, "ProxiMesh:SW_Tactile_6x6mm_THT", key, cx - 3.25, cy - 2.25, 0, pads)


def spec():
    R = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
    parts = [switch(f"SW{i + 1}", k) for i, k in enumerate(KEYS)]
    parts += [
        # ladder resistors, each beside its key; the GND ends join the pour
        Part("R2", R, LADDER["UP"], 6.5, 13.25, 0, {"1": "GND", "2": "K_UP"}),
        Part("R3", R, LADDER["DOWN"], 6.5, 37.25, 0, {"1": "GND", "2": "K_DOWN"}),
        Part("R4", R, LADDER["BACK"], 22.0, 41.5, 0, {"1": "GND", "2": "K_BACK"}),
        Part("R1", R, "10k", 42.5, 22.0, 270, {"1": "KEYS_REF", "2": "KEYS"}),
        Part("R5", R, "330", 38.5, 12.0, 270, {"1": "LED", "2": "LED_A"}),
        Part("D1", "LED_THT:LED_D3.0mm", "LED 3 mm", LED[0] - 1.27, LED[1], 0, {"1": "GND", "2": "LED_A"}),
        # lead to the carrier's J4, same order: 1 KEYS_REF, 2 LED, 3 GND, 4 KEYS (pin 1 at the bottom)
        Part("J1", "ProxiMesh:Header_1x04_P2.54mm_2mmPads", "Lead to carrier J4", 42.5, 17.62, 180,
             {"1": "KEYS_REF", "2": "LED", "3": "GND", "4": "KEYS"}),
    ]
    return Spec(
        name="node-keys", title="ProxiMesh Node Keys", rev="B", w=46, h=46, radius=3,
        holes=[(4, 4), (42, 4), (4, 42), (42, 42)], parts=parts,
        silk=[("PROXIMESH KEYS rev B", 23, 44.6, 1.0)],
        comments=["Single-sided in-house keys board, 46 x 46 mm",
                  "UP, OK, DOWN and BACK on one ADC ladder; status LED"])


if __name__ == "__main__":
    s = spec()
    pcb, failed, viol, unconn = pcbgen.build(s, HERE)
    pcbgen.dump_geometry(pcb, os.path.join(HERE, "geometry.json"))
    print("unrouted:", failed, "violations:", len(viol), "unconnected:", len(unconn))
    for v in viol[:20]:
        print(" ", v.get("type"), v.get("description"), [i.get("description") for i in v.get("items", [])])
