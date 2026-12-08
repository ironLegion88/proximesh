"""Car controller rev A: Glyph S3, two DRV8833 modules, motor and 5 V bucks, sensing and connectors, 100 x 70 mm.

Run with KiCad's Python:  "<KiCad install>/bin/python" hardware/pcb/car-controller/build.py

Board coordinates: x = 0 is the car's front (the Glyph's USB-C edge), y = 0 is the car's right side.
The outline and the four M3 holes match the demo car deck (hardware/cad/demo-car, BOARD_* parameters).

Layout, single-sided like every in-house board:
- The Glyph lies along the board with USB-C at the front edge and its antenna toward the rear, over an
  antenna keep-out. No track fits between two socket pins, so the space between the socket rows (under the
  Glyph, about 11 mm of headroom) is only reachable through the two gaps in front of the rows; it carries
  the lines that would otherwise be trapped, plus three resistors that lie flat under the Glyph.
- The right driver (U2) sits above the top socket row with its input row facing the Glyph, pin for pin; the
  left driver (U3) sits behind the bottom row. Each driver runs one side of the car: both bridges get the
  same inputs (IN1 = IN3, IN2 = IN4), bridge A drives the front motor and bridge B the rear one.
- The motor supply (VM) and the 5 V rail run along the top edge to the right driver and the Glyph's VB pin.
- Power comes in at the rear: battery terminal, fuse, main switch lead, kill switch lead, one MP1584 buck for
  the motors (about 10 V) and one for 5 V. The VM track passes between the pads of the 5 V buck and the fuse.
- The four encoder headers sit under the bottom socket row, each fed by two Glyph pins and a 3V3 bus.

Almost every track is placed by hand (FIXED below) because the order of the lines matters on one layer;
the router only joins the battery terminal, fuse and main switch lead.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import pcbgen  # noqa: E402
from pcbgen import Keepout, Part, Spec  # noqa: E402

W, H = 100.0, 70.0
GX, GY = 25.4, 35.0            # Glyph footprint origin: USB-C at x = 0, rows at y 24.84 and 45.16
TY, BY = 24.84, 45.16          # top row (pins 1-12) and bottom row (pins 13-28)


def tp(n):                     # top row pin n (1..10): pin 1 at the antenna end
    return 44.42 - (n - 1) * 2.54


def bp(n):                     # bottom row pin n (14..28): pin 14 at the USB end
    return 6.35 + (n - 13) * 2.54


# Glyph pad -> net. GPIO numbers in comments; ADC1 is on the top row only (GPIO1-10).
GLYPH = {
    "1": "KILL_S",     # GPIO5, ADC1: kill switch sense (VMOT divider)
    "2": "VBAT_S",     # GPIO4, ADC1: battery sense (VBAT divider)
    # "3": GPIO1, the Glyph's own battery sense: never connected
    "4": "NFAULT",     # GPIO2: both drivers' nFAULT (open drain, internal pull-up)
    "5": "NSLEEP",     # GPIO6: both drivers' nSLEEP (R4 10k pull-down holds them asleep through boot)
    "6": "ARM",        # GPIO7: ARM button to GND
    "7": "UWB_RX",     # GPIO8: from the BU03 kit's TX
    "8": "R_IN2",      # GPIO9: right driver IN2 and IN4
    "9": "R_IN1",      # GPIO10: right driver IN1 and IN3
    "10": "VB",        # 5 V in, through D1
    # "14": the second 3V3 pin, left free so the bottom gap stays open
    "15": "3V3", "16": "GND",
    "17": "FR_A", "18": "FR_B",    # GPIO13, GPIO14: front right encoder
    "19": "FL_A", "20": "FL_B",    # GPIO15, GPIO16: front left encoder
    "21": "RR_A", "22": "RR_B",    # GPIO17, GPIO18: rear right encoder
    "23": "RL_A", "24": "RL_B",    # GPIO35, GPIO36: rear left encoder
    "25": "LED",       # GPIO37: status LED
    "26": "L_IN2",     # GPIO44: left driver IN2 and IN4
    "27": "L_IN1",     # GPIO43: left driver IN1 and IN3 (UART0 TX: toggles at boot while the drivers sleep)
    "28": "GND",
}

HDR = "ProxiMesh:Header_1x{:02d}_P2.54mm_2mmPads"
R_H = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
XH2 = "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"
DRV = "ProxiMesh:DRV8833_Module_2x6"
MP = "ProxiMesh:MP1584_Module"

# Right driver U2, rot 90: inputs along y 20.6 (x 24.10 .. 36.80), outputs along y 5.36.
RX0, RIN_Y, ROUT_Y = 24.1, 20.6, 5.36
# Left driver U3, rot 0: inputs along x 49.0 (y 51.50 .. 64.20), outputs along x 64.24.
LX, LOUT_X, LY0 = 49.0, 64.24, 51.5


def rin(k):                    # right driver input row, k = 0 (IN1) .. 5 (ULT); same x for the output row
    return RX0 + k * 2.54


def lin(k):                    # left driver rows, k = 0 (IN1 / VCC) .. 5 (ULT / OUT4)
    return LY0 + k * 2.54


ENC_Y = 50.5                   # encoder header pin 1 row
BUS_Y = 61.0                   # 3V3 bus under the encoder headers
NSL_X, NFL_X = 2.3, 3.8        # NSLEEP / NFAULT down the front edge, under the Glyph and out the bottom gap

FIXED = {
    # --- top edge: 5 V outermost, VM inside it
    "5V": [[(89.75, 5.75), (89.75, 2.0), (19.5, 2.0), (19.5, 13.78)],      # U4 OUT+ -> D1 anode
           [(19.5, 2.0), (15.5, 2.0), (15.5, 6.0)]],                       # -> BU03 port 5V
    "VM": [[(rin(0), ROUT_Y), (rin(0), 3.4), (80.0, 3.4), (80.0, 48.0), (89.75, 48.0),
            (89.75, 57.0), (67.5, 57.0), (67.5, 49.25), (LOUT_X, 49.25), (LOUT_X, LY0)]],
    "VB": [[(tp(10), TY), (19.5, 22.78), (19.5, 21.4)]],                    # D1 cathode -> Glyph VB
    # --- right driver: risers from the Glyph, input joins under the module and in the gap
    "R_IN1": [[(tp(9), TY), (rin(0), RIN_Y), (rin(0), 18.75), (rin(2), 18.75), (rin(2), RIN_Y)]],
    "R_IN2": [[(tp(8), TY), (rin(1), RIN_Y)], [(rin(1), 22.72), (rin(3), 22.72), (rin(3), RIN_Y)]],
    "NSLEEP": [[(tp(5), TY), (rin(4), RIN_Y)],
               # under the Glyph to the front, down the front edge, along the bottom to the left driver
               [(tp(5), TY), (tp(5), 29.75), (NSL_X, 29.75), (NSL_X, 59.5), (9.25, 59.5), (9.25, 66.05),
                (50.85, 66.05), (50.85, lin(4)), (LX, lin(4))],
               [(NSL_X, 29.75), (NSL_X, 26.6)]],                           # R4 pull-down
    "NFAULT": [[(tp(4), TY), (rin(5), RIN_Y)],
               [(tp(4), TY), (tp(4), 31.25), (NFL_X, 31.25), (NFL_X, 58.0), (10.75, 58.0), (10.75, lin(5)),
                (LX, lin(5))]],
    # right driver outputs out of the module's inner side to the motor headers J4 (FR) and J5 (RR)
    "R_OUT4": [[(rin(5), ROUT_Y), (rin(5), 7.25), (42.5, 7.25)]],
    "R_OUT3": [[(rin(4), ROUT_Y), (rin(4), 9.79), (42.5, 9.79)]],
    "R_OUT2": [[(rin(3), ROUT_Y), (rin(3), 12.33), (42.5, 12.33)]],
    "R_OUT1": [[(rin(2), ROUT_Y), (rin(2), 14.87), (42.5, 14.87)]],
    # --- sensing: high side in the top strip, low side under the Glyph
    "VBAT_S": [[(tp(2), TY), (tp(2), 27.5)], [(tp(2), TY), (tp(2), 19.0), (48.0, 19.0)]],
    "KILL_S": [[(tp(1), TY), (tp(1), 27.5)], [(tp(1), TY), (tp(1), 20.75), (51.5, 20.75)]],
    # --- power entry. VBAT passes the 5 V buck's input pads on the inside of the module and VMOT runs
    # down the left of it, so the buck's IN- pad keeps a ground path out between R1 and R3.
    "VBAT": [[(70.5, 30.0), (70.5, 28.0), (74.0, 24.5), (74.0, 8.0), (70.25, 5.75), (53.62, 5.75), (48.0, 11.38)],
             [(70.5, 30.0), (70.5, 32.0), (73.0, 34.5), (73.0, 38.0)]],
    "VMOT": [[(70.5, 38.0), (70.5, 48.5), (70.25, 50.75)],
             [(70.5, 38.0), (66.5, 34.0), (66.5, 22.5), (57.13, 13.13), (51.5, 13.13)]],
    # --- ARM button and BU03 port in front of the right driver, reached under the Glyph
    "UWB_RX": [[(tp(7), TY), (tp(7), 26.75), (15.5, 26.75), (15.5, 11.08)]],
    "ARM": [[(tp(6), TY), (tp(6), 28.25), (12.0, 28.25), (12.0, 16.5)]],
    # --- encoders: pin 1 A, pin 2 B, pin 3 GND, pin 4 3V3
    "3V3": [[(bp(15), BY), (bp(15), 47.5), (13.6, 49.67), (13.6, BUS_Y), (bp(23), BUS_Y)]]
    + [[(bp(n), BUS_Y), (bp(n), ENC_Y + 3 * 2.54)] for n in (17, 19, 21, 23)],
    "LED": [[(bp(25), BY), (bp(25), 49.6)]],
    "LED_A": [[(bp(25), 57.22), (bp(25), 60.0)]],
    # --- left driver
    "L_IN1": [[(bp(27), BY), (bp(27), lin(0)), (LX, lin(0)), (50.85, lin(0)), (50.85, lin(2)), (LX, lin(2))]],
    "L_IN2": [[(bp(26), BY), (bp(26), lin(1)), (LX, lin(1))], [(46.0, lin(1)), (46.0, lin(3)), (LX, lin(3))]],
    # outputs out of the module's inner side and up to J6 (FL) and J7 (RL)
    "L_OUT1": [[(LOUT_X, lin(2)), (62.4, lin(2)), (62.4, 47.0), (65.52, 43.88), (65.52, 40.0)]],
    "L_OUT2": [[(LOUT_X, lin(3)), (60.9, lin(3)), (60.9, 45.5), (62.98, 43.42), (62.98, 40.0)]],
    "L_OUT3": [[(LOUT_X, lin(4)), (59.4, lin(4)), (59.4, 44.0), (60.44, 42.96), (60.44, 40.0)]],
    "L_OUT4": [[(LOUT_X, lin(5)), (57.9, lin(5)), (57.9, 40.0)]],
}
for _a, _b in ((17, 18), (19, 20), (21, 22), (23, 24)):
    _name = {17: "FR", 19: "FL", 21: "RR", 23: "RL"}[_a]
    FIXED[_name + "_A"] = [[(bp(_a), BY), (bp(_a), ENC_Y)]]
    FIXED[_name + "_B"] = [[(bp(_b), BY), (bp(_b), ENC_Y + 2.54), (bp(_a), ENC_Y + 2.54)]]


def spec():
    parts = [
        Part("U1", "ProxiMesh:Glyph_S3_Sockets_Short", "Glyph S3", GX, GY, 0, dict(GLYPH)),
        Part("U2", DRV, "DRV8833 right", RX0, RIN_Y, 90,
             {"IN1": "R_IN1", "IN2": "R_IN2", "IN3": "R_IN1", "IN4": "R_IN2", "EEP": "NSLEEP", "ULT": "NFAULT",
              "VCC": "VM", "GND": "GND", "OUT1": "R_OUT1", "OUT2": "R_OUT2", "OUT3": "R_OUT3", "OUT4": "R_OUT4"}),
        Part("U3", DRV, "DRV8833 left", LX, LY0, 0,
             {"IN1": "L_IN1", "IN2": "L_IN2", "IN3": "L_IN1", "IN4": "L_IN2", "EEP": "NSLEEP", "ULT": "NFAULT",
              "VCC": "VM", "GND": "GND", "OUT1": "L_OUT1", "OUT2": "L_OUT2", "OUT3": "L_OUT3", "OUT4": "L_OUT4"}),
        # 5 V buck (set to 5.0 V before fitting) and motor buck (set to 10.0 V)
        Part("U4", MP, "MP1584 5V", 80.0, 12.5, 0, {"IN+": "VBAT", "IN-": "GND", "OUT+": "5V", "OUT-": "GND"}),
        Part("U5", MP, "MP1584 VM 10V", 80.0, 57.5, 0, {"IN+": "VMOT", "IN-": "GND", "OUT+": "VM", "OUT-": "GND"}),
        # power entry: battery -> fuse -> main switch -> VBAT -> kill switch -> VMOT
        Part("J1", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
             "Battery 3S", 92.5, 30.0, 90, {"1": "BAT+", "2": "GND"}),   # wire entry faces the rear edge
        Part("F1", "Fuse:Fuse_Littelfuse_372_D8.50mm", "3 A", 77.96, 30.0, 0, {"1": "BAT_F", "2": "BAT+"}),
        Part("J2", XH2, "Main switch", 73.0, 30.0, 180, {"1": "BAT_F", "2": "VBAT"}),
        Part("J3", XH2, "Kill switch", 73.0, 38.0, 180, {"1": "VBAT", "2": "VMOT"}),
        Part("D1", "Diode_THT:D_DO-41_SOD81_P7.62mm_Horizontal", "1N5819", 19.5, 21.4, 90,
             {"1": "VB", "2": "5V"}),
        # sense dividers: VBAT 47k / 10k (max 2.2 V at 12.6 V), VMOT 33k / 10k (max 2.9 V)
        Part("R1", R_H, "47k", 48.0, 19.0, 90, {"1": "VBAT_S", "2": "VBAT"}),
        Part("R2", R_H, "10k", tp(2), 27.5, 270, {"1": "VBAT_S", "2": "GND"}),
        Part("R3", R_H, "33k", 51.5, 20.75, 90, {"1": "KILL_S", "2": "VMOT"}),
        Part("R5", R_H, "10k", tp(1), 27.5, 270, {"1": "KILL_S", "2": "GND"}),
        Part("R4", R_H, "10k", NSL_X, 26.6, 0, {"1": "NSLEEP", "2": "GND"}),
        Part("R6", R_H, "330", bp(25), 49.6, 270, {"1": "LED", "2": "LED_A"}),
        Part("D2", "LED_THT:LED_D3.0mm", "LED", bp(26), 60.0, 180, {"1": "GND", "2": "LED_A"}),
        Part("SW1", "ProxiMesh:SW_Tactile_6x6mm_THT", "ARM", 12.0, 16.5, 180, {"1": "ARM", "2": "GND"}),
        # BU03 port: 1 5V, 2 GND, 3 RX (from the kit's TX)
        Part("J8", HDR.format(3), "BU03", 15.5, 6.0, 0, {"1": "5V", "2": "GND", "3": "UWB_RX"}),
        # motor headers: right side on U2 (J4 front, J5 rear), left side on U3 (J6 front, J7 rear)
        Part("J4", HDR.format(2), "FR motor", 42.5, 12.33, 0, {"1": "R_OUT2", "2": "R_OUT1"}),
        Part("J5", HDR.format(2), "RR motor", 42.5, 7.25, 0, {"1": "R_OUT4", "2": "R_OUT3"}),
        Part("J6", HDR.format(2), "FL motor", 62.98, 40.0, 90, {"1": "L_OUT2", "2": "L_OUT1"}),
        Part("J7", HDR.format(2), "RL motor", 57.9, 40.0, 90, {"1": "L_OUT4", "2": "L_OUT3"}),
    ]
    for ref, a, name in (("J9", 17, "FR"), ("J10", 19, "FL"), ("J11", 21, "RR"), ("J12", 23, "RL")):
        parts.append(Part(ref, HDR.format(4), name + " encoder", bp(a), ENC_Y, 0,
                          {"1": name + "_A", "2": name + "_B", "3": "GND", "4": "3V3"}))

    silk = [("PROXIMESH CAR rev A", 72.0, 68.2, 1.0), ("ANTENNA: NO COPPER", 51.3, 35.0, 0.8),
            ("BAT+", 92.5, 35.0, 0.8), ("GND", 95.8, 20.6, 0.8), ("MAIN", 72.0, 33.6, 0.8),
            ("KILL", 72.0, 41.6, 0.8), ("FUSE", 80.5, 35.5, 0.8), ("5V BUCK", 80.0, 12.5, 1.0),
            ("10V BUCK", 80.0, 60.5, 1.0), ("BU03", 15.5, 13.6, 0.7), ("ARM", 8.75, 19.6, 0.8),
            ("FR", 45.2, 13.6, 0.8), ("RR", 45.2, 8.5, 0.8), ("FL", 64.25, 37.7, 0.8), ("RL", 59.2, 37.7, 0.8),
            ("LED", 39.4, 62.6, 0.7)]
    for x, name in ((bp(17), "FR"), (bp(19), "FL"), (bp(21), "RR"), (bp(23), "RL")):
        silk.append((name, x + 1.2, 63.2, 0.7))
    return Spec(
        name="car-controller", title="ProxiMesh Car Controller", rev="A", w=W, h=H, radius=3,
        holes=[(4.5, 4.5), (95.5, 4.5), (4.5, 65.5), (95.5, 65.5)], parts=parts,
        # No copper under or past the Glyph's PCB antenna (its last ~5 mm, x 45.8 to 50.8).
        keepouts=[Keepout(45.6, 22.0, 57.0, 48.0, "antenna")],
        widths={"BAT+": 1.5, "BAT_F": 1.5},
        order=["BAT+", "BAT_F"],
        fixed=FIXED,
        silk=silk,
        comments=["Single-sided in-house car controller, 100 x 70 mm",
                  "Glyph S3, 2x DRV8833, 2x MP1584, sensing, encoders, BU03 port"])


if __name__ == "__main__":
    s = spec()
    fab = "--no-fab" not in sys.argv
    pcb, failed, viol, unconn = pcbgen.build(s, HERE, fab=fab)
    pcbgen.dump_geometry(pcb, os.path.join(HERE, "geometry.json"))
    print("unrouted:", failed, "violations:", len(viol), "unconnected:", len(unconn))
    for v in (viol + unconn)[:40]:
        print(" ", v.get("type"), v.get("description"), [i.get("description") for i in v.get("items", [])])
