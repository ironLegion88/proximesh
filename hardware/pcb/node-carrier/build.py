"""Node carrier rev B: Glyph S3, 2.8 in touch TFT, keys board, UPS input and UWB port on a 46 x 66 mm board.

Run with KiCad's Python:  "<KiCad install>/bin/python" hardware/pcb/node-carrier/build.py

The Glyph stands upright in the middle with its USB-C flush with the bottom edge and its antenna toward the top.
Each side strip is only about 11 mm wide and no track fits between two socket pins, so the layout follows the
Glyph's own pin order:
- the TFT display header (J2) sits beside the right header row, pin for pin;
- the touch header (J5) sits beside the left row, pin for pin;
- the keys header (J4) takes its reference, LED and ladder lines from the top of the left row.
The sockets leave out EN, BAT and RST (Glyph pins 11 to 13), which opens a gap under each row for the 5 V
line to the UWB port.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import pcbgen  # noqa: E402
from pcbgen import Keepout, Part, Spec  # noqa: E402

W, H = 46.0, 66.0
GX, GY = 23.0, 40.6           # Glyph centre: 50.8 mm long, so it spans y 15.2 to 66.0 (USB-C at the bottom edge)
RIGHT_X = GX + 10.16          # right header row (1x16 positions, pins 14-28 fitted)
LEFT_X = GX - 10.16           # left header row (1x12 positions, pins 1-10 fitted)


def left_y(pin):              # Glyph pins 1..12, pin 1 at the antenna end
    return GY - (19.02 - (pin - 1) * 2.54)


def right_y(pin):             # Glyph pins 13..28, pin 28 at the antenna end
    return GY + 19.05 - (pin - 13) * 2.54


# Glyph pad (vendor header position) -> net. Pin names as printed on the Glyph, USB-C at the bottom.
GLYPH = {
    # left row, top to bottom
    "1": "KEYS_REF",    # SCL, GPIO5: driven high by firmware, feeds the keys ladder
    "2": "STATUS_LED",  # SDA, GPIO4: keys board LED
    # "3": A1, GPIO1, the Glyph's own battery sense: never connected
    "4": "T_CLK",       # A2, GPIO2
    "5": "T_CS",        # A6, GPIO6
    "6": "T_DIN",       # A7, GPIO7
    "7": "T_DO",        # A8, GPIO8
    "8": "T_IRQ",       # A9, GPIO9
    "9": "KEYS",        # A10, GPIO10 (ADC1)
    "10": "5V",         # VB
    # right row, bottom to top (13 RST has no pad)
    "14": "3V3", "15": "3V3", "16": "GND",
    "17": "TFT_CS",     # D13
    "18": "TFT_RST",    # D14
    "19": "TFT_DC",     # D15
    "20": "TFT_MOSI",   # D16
    "21": "TFT_SCK",    # D17
    "22": "TFT_BL",     # D18
    "23": "TFT_MISO",   # "SCK" pad, GPIO35
    # "24": "MO" pad, GPIO36: free
    "25": "UWB_RST",    # "MI" pad, GPIO37
    "26": "UWB_RX",     # RX, GPIO44 (from the UWB kit's TX)
    "27": "UWB_TX",     # TX, GPIO43 (to the UWB kit's RX)
    "28": "GND",
}

HDR = "ProxiMesh:Header_1x{:02d}_P2.54mm_2mmPads"
J2_X, J5_X, J4_X = 38.5, 9.0, 4.5


def spec():
    parts = [
        Part("U1", "ProxiMesh:Glyph_S3_Sockets_Short", "Glyph S3", GX, GY, 90, dict(GLYPH)),
        # TFT display lines: female-female jumpers to the module's pins 1-9. Pin 1 at the bottom, in line with
        # Glyph pin 15 (3V3); every pin faces the Glyph pin that drives it.
        Part("J2", HDR.format(9), "TFT 1-9", J2_X, right_y(15), 180,
             {"1": "3V3", "2": "GND", "3": "TFT_CS", "4": "TFT_RST", "5": "TFT_DC", "6": "TFT_MOSI",
              "7": "TFT_SCK", "8": "TFT_BL", "9": "TFT_MISO"}),
        # Touch lines: jumpers to the module's pins 10-14, in line with Glyph pins 4-8.
        Part("J5", HDR.format(5), "TFT 10-14 touch", J5_X, left_y(4), 0,
             {"1": "T_CLK", "2": "T_CS", "3": "T_DIN", "4": "T_DO", "5": "T_IRQ"}),
        # Keys board lead: 1 KEYS_REF, 2 LED, 3 GND, 4 KEYS (same order as the keys board's J1).
        Part("J4", HDR.format(4), "Keys", J4_X, left_y(1), 0,
             {"1": "KEYS_REF", "2": "STATUS_LED", "3": "GND", "4": "KEYS"}),
        # UPS (HW-465A) input and the Schottky into the Glyph's 5 V pin, so USB cannot back-feed the UPS.
        Part("D2", "Diode_THT:D_DO-41_SOD81_P7.62mm_Horizontal", "1N5819", 10.2, 47.8, 180,
             {"1": "5V", "2": "UPS_5V"}),
        Part("J3", "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "UPS in", 3.5, 54.0, 0,
             {"1": "UPS_5V", "2": "GND"}),
        # UWB port (IF-12 order): 1 GND, 2 5V, 3 3V3, 4 TX, 5 RX, 6 RST. Optional; fit it only on a node that
        # talks to a UWB kit over UART.
        Part("J1", "Connector_JST:JST_XH_B6B-XH-A_1x06_P2.50mm_Vertical", "UWB port", 39.5, 16.5, 270,
             {"1": "GND", "2": "5V", "3": "3V3", "4": "UWB_TX", "5": "UWB_RX", "6": "UWB_RST"}),
    ]
    silk = [("PROXIMESH NODE rev B", 23, 3.2, 1.0), ("ANTENNA: NO COPPER", 23, 11.5, 0.8),
            ("UWB", 43.6, 14.0, 0.8), ("UPS", 3.5, 59.6, 0.8), ("+", 3.5, 51.2, 0.8),
            ("TFT", 42.4, 31.2, 0.8)]
    for i, name in enumerate(["VCC", "GND", "CS", "RST", "DC", "SDI", "SCK", "LED", "SDO"]):
        silk.append((name, 42.4, right_y(15) - i * 2.54, 0.7))
    for i, name in enumerate(["TCK", "TCS", "TDI", "TDO", "IRQ"]):
        silk.append((name, 6.75, left_y(4) + i * 2.54, 0.6))
    for i, name in enumerate(["REF", "LED", "GND", "KEY"]):
        silk.append((name, 1.75, left_y(1) + i * 2.54, 0.6))
    return Spec(
        name="node-carrier", title="ProxiMesh Node Carrier", rev="B", w=W, h=H, radius=3,
        holes=[(4, 4), (42, 4), (4, 62), (42, 62)], parts=parts,
        # No copper under or beyond the Glyph's PCB antenna (its top ~5 mm) up to the board edge.
        keepouts=[Keepout(11.0, 0.0, 35.0, 20.0, "antenna")],
        order=["3V3", "5V", "KEYS", "UPS_5V"],
        silk=silk,
        comments=["Single-sided in-house node carrier, 46 x 66 mm",
                  "Glyph S3, TFT and touch headers, keys lead, UPS input, UWB port"])


if __name__ == "__main__":
    s = spec()
    pcb, failed, viol, unconn = pcbgen.build(s, HERE)
    pcbgen.dump_geometry(pcb, os.path.join(HERE, "geometry.json"))
    print("unrouted:", failed, "violations:", len(viol), "unconnected:", len(unconn))
    for v in (viol + unconn)[:20]:
        print(" ", v.get("type"), v.get("description"), [i.get("description") for i in v.get("items", [])])
