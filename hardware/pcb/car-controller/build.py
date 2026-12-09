"""Car controller rev A: Glyph S3, two DRV8833 modules, three MP1584 bucks, sensing and connectors, 100 x 70 mm.

Run with KiCad's Python:  "<KiCad install>/bin/python" hardware/pcb/car-controller/build.py

Board coordinates: x = 0 is the car's front (the Glyph's USB-C edge), y = 0 is the car's right side.
The outline and the four M3 holes match the demo car deck (hardware/cad/demo-car, BOARD_* parameters).

Layout, single-sided like every in-house board:
- The Glyph lies along the board with USB-C at the front edge and its antenna toward the rear, over an
  antenna keep-out. No track fits between two socket pins, so the space between the socket rows (under the
  Glyph, about 11 mm of headroom) is only reachable through the two gaps in front of the rows; it carries
  the lines that would otherwise be trapped, plus three resistors that lie flat under the Glyph.
- The drivers are the 16-pin DRV8833 modules (TB6612-style layout). The right driver (U2) sits above the top
  socket row with its input row facing the Glyph; the left driver (U3) sits behind the bottom row. Each driver
  runs one side of the car: both bridges get the same inputs (AIN1 = BIN1, AIN2 = BIN2, joined under the
  module), bridge A drives the front motor and bridge B the rear one. The module has no nFAULT pin.
- Three MP1584 bucks are stacked along the rear: 5 V (U4), 10 V for the right driver (U5) and 10 V for the left
  driver (U6), so each motor rail carries two motors. The battery terminal and the two switch leads sit
  in a column along the rear edge. There is no fuse: the pack's protection board is the over-current cut-off.
- The 5 V rail runs along the top edge to the Glyph's VB pin and the BU03 port. The right motor rail (VM_R)
  runs inside it to the right driver, crossing the battery and kill sense feeds on a wire link (JP1).
- The four encoder headers sit under the bottom socket row, each fed by two Glyph pins and a 3V3 bus.

Every track is placed by hand (FIXED below) because the order of the lines matters on one layer.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import pcbgen  # noqa: E402
from make_footprints import DRV_ROW, MP_PX, MP_PY  # noqa: E402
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
    "4": "R_IN1",      # GPIO2: right driver AIN1 and BIN1
    "5": "NSLEEP",     # GPIO6: both drivers' STBY (nSLEEP; R4 10k pull-down holds them asleep through boot)
    "6": "ARM",        # GPIO7: ARM button to GND
    "7": "UWB_RX",     # GPIO8: from the BU03 kit's TX
    "8": "R_IN2",      # GPIO9: right driver AIN2 and BIN2
    # "9": GPIO10, free
    "10": "VB",        # 5 V in, through D1
    # "14": the second 3V3 pin, left free so the bottom gap stays open
    "15": "3V3", "16": "GND",
    "17": "FR_A", "18": "FR_B",    # GPIO13, GPIO14: front right encoder
    "19": "FL_A", "20": "FL_B",    # GPIO15, GPIO16: front left encoder
    "21": "RR_A", "22": "RR_B",    # GPIO17, GPIO18: rear right encoder
    "23": "RL_A", "24": "RL_B",    # GPIO35, GPIO36: rear left encoder
    "25": "LED",       # GPIO37: status LED
    "26": "L_IN1",     # GPIO44: left driver AIN1 and BIN1
    "27": "L_IN2",     # GPIO43: left driver AIN2 and BIN2 (UART0 TX: toggles at boot while the drivers sleep)
    "28": "GND",
}

HDR = "ProxiMesh:Header_1x{:02d}_P2.54mm_2mmPads"
R_H = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
XH2 = "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"
DRV = "ProxiMesh:DRV8833_Module_2x8"
MP = "ProxiMesh:MP1584_Module"

# Driver module rows, position k = 0..7 (see make_footprints.py):
#   input row  GND NC BIN2 BIN1 STBY AIN1 AIN2 (no pad)
#   output row GND BO1 BO2 AO2 AO1 GND NC VM
# Right driver U2, rot 90: input row along y 20.6 (x 24.10 .. 41.88), output row DRV_ROW above it (y 5.6).
RX0, RIN_Y = 24.1, 20.6
ROUT_Y = RIN_Y - DRV_ROW
AO1_Y = ROUT_Y + 1.89          # R_AO1 under the output row: pad radius, clearance and half a track below it
# Left driver U3, rot 0: input row along x 49.0 (y 49.40 .. 67.18), output row DRV_ROW behind it (x 64.0).
LX, LY0 = 49.0, 49.4
LOUT_X = LX + DRV_ROW


def rin(k):                    # right driver position k along x, both rows
    return RX0 + k * 2.54


def lin(k):                    # left driver position k along y, both rows
    return LY0 + k * 2.54


# Bucks, rot 180: OUT+ top left, OUT- bottom left, IN+ top right, IN- bottom right; holes 2.54 mm apart in pairs.
MPX = 77.5                               # centre x
MPL, MPR = MPX - MP_PX / 2, MPX + MP_PX / 2   # left and right hole columns (68.0, 87.0)
U4Y, U5Y, U6Y = 11.5, 29.5, 57.5         # 5 V, right motor rail, left motor rail


def mp_top(cy):                # top hole pair (outer, inner)
    return cy - MP_PY[1], cy - MP_PY[0]


TRUNK_X = 89.6                 # VMOT down the rear column to the motor bucks
J2Y, J3Y, J1Y = 12.3, 18.5, 42.5   # rear column: main and kill switch leads, battery
J1X = 94.4
R1_X, R3_X = 48.5, 52.0        # battery and kill sense dividers, high side
JP_X = 63.5                    # wire link carrying VM_R over the sense feeds

ENC_Y = 50.5                   # encoder header pin 1 row
BUS_Y = 61.0                   # 3V3 bus under the encoder headers
NSL_X = 2.3                    # NSLEEP down the front edge, under the Glyph and out the bottom gap

FIXED = {
    # --- top edge: 5 V outermost, the right motor rail inside it
    "5V": [[(MPL, mp_top(U4Y)[0]), (MPL, mp_top(U4Y)[1])],                  # U4 OUT+ pair
           [(MPL, mp_top(U4Y)[0]), (MPL, 2.0), (19.5, 2.0), (19.5, 13.78)],  # -> D1 anode
           [(19.5, 2.0), (15.5, 2.0), (15.5, 6.0)]],                       # -> BU03 port 5V
    "VM_R": [[(rin(7), ROUT_Y), (rin(7), 3.4), (JP_X, 3.4), (JP_X, 6.84)],  # U2 VM <- JP1
             [(JP_X, 17.0), (JP_X, 19.0), (MPL, mp_top(U5Y)[0]), (MPL, mp_top(U5Y)[1])]],  # JP1 <- U5 OUT+
    "VM_L": [[(MPL, mp_top(U6Y)[0]), (MPL, mp_top(U6Y)[1]), (MPL + 2.0, U6Y - 2.16), (MPL + 2.0, lin(7)),
              (LOUT_X, lin(7))]],                                          # U6 OUT+ -> U3 VM, under U6
    "VB": [[(tp(10), TY), (19.5, 22.78), (19.5, 21.4)]],                    # D1 cathode -> Glyph VB
    # --- right driver: risers from the Glyph, A and B inputs joined under the module
    "R_IN1": [[(tp(4), TY), (rin(5), RIN_Y)],
              [(rin(3), RIN_Y), (rin(3), 18.75), (rin(5), 18.75), (rin(5), RIN_Y)]],
    "R_IN2": [[(tp(8), TY), (tp(8), 22.72), (rin(2), 22.72), (rin(2), RIN_Y)],
              [(rin(2), RIN_Y), (rin(2), 16.9), (rin(6), 16.9), (rin(6), RIN_Y)]],
    "NSLEEP": [[(tp(5), TY), (rin(4), RIN_Y)],
               # under the Glyph to the front, down the front edge, along the bottom to the left driver
               [(tp(5), TY), (tp(5), 29.75), (NSL_X, 29.75), (NSL_X, 59.5), (9.25, 59.5), (9.25, 66.05),
                (46.0, 66.05), (46.0, lin(4)), (LX, lin(4))],
               [(NSL_X, 29.75), (NSL_X, 26.6)]],                           # R4 pull-down
    # right driver outputs out of the module's inner side to the motor headers J4 (FR) and J5 (RR). R_AO1 passes
    # under the last three output pads at AO1_Y and steps 45 degrees onto J4 pin 2 inside its pad.
    "R_AO1": [[(rin(4), ROUT_Y), (rin(4), AO1_Y), (45.2 - (AO1_Y - 7.25), AO1_Y), (45.2, 7.25)]],
    "R_AO2": [[(rin(3), ROUT_Y), (rin(3), 9.79), (45.2, 9.79)]],
    "R_BO2": [[(rin(2), ROUT_Y), (rin(2), 12.33), (45.2, 12.33)]],
    "R_BO1": [[(rin(1), ROUT_Y), (rin(1), 14.87), (45.2, 14.87)]],
    # --- sensing: high side in the top strip, low side under the Glyph
    "VBAT_S": [[(tp(2), TY), (tp(2), 27.5)], [(tp(2), TY), (tp(2), 19.0), (R1_X, 19.0)]],
    "KILL_S": [[(tp(1), TY), (tp(1), 27.5)], [(tp(1), TY), (tp(1), 20.75), (R3_X, 20.75)]],
    # --- power. VBAT and VMOT feed the sense resistors through the 5 V buck, between its hole pairs.
    "VBAT": [[(91.5, J2Y), (89.0, 9.8), (R1_X + 1.6, 9.8), (R1_X, 11.38)],      # J2 -> R1, through U4
             [(MPR, mp_top(U4Y)[0]), (MPR, 9.8)],                          # U4 IN+ pair
             [(91.5, J2Y), (91.5, J2Y + 1.3), (94.0, J2Y + 3.8), (94.0, J3Y)]],  # J2 -> J3 (kill switch in)
    "VMOT": [[(R3_X, 13.13), (88.6, 13.13), (TRUNK_X, 14.13), (TRUNK_X, mp_top(U6Y)[1]),
              (MPR, mp_top(U6Y)[1]), (MPR, mp_top(U6Y)[0])],               # R3 <- through U4 -> U6 IN+
             [(91.5, J3Y), (TRUNK_X, J3Y)],                                 # J3 (kill switch out)
             [(TRUNK_X, mp_top(U5Y)[1]), (MPR, mp_top(U5Y)[1]), (MPR, mp_top(U5Y)[0])]],  # -> U5 IN+
    "BAT+": [[(J1X, J1Y), (97.3, J1Y - 2.9), (97.3, J2Y + 3.4), (94.0, J2Y)]],  # J1 -> J2 (main switch in)
    # --- ARM button and BU03 port in front of the right driver, reached under the Glyph
    "UWB_RX": [[(tp(7), TY), (tp(7), 26.75), (15.5, 26.75), (15.5, 11.08)]],
    "ARM": [[(tp(6), TY), (tp(6), 28.25), (12.0, 28.25), (12.0, 16.5)]],
    # --- encoders: pin 1 A, pin 2 B, pin 3 GND, pin 4 3V3
    "3V3": [[(bp(15), BY), (bp(15), 47.5), (13.6, 49.67), (13.6, BUS_Y), (bp(23), BUS_Y)]]
    + [[(bp(n), BUS_Y), (bp(n), ENC_Y + 3 * 2.54)] for n in (17, 19, 21, 23)],
    "LED": [[(bp(25), BY), (bp(25), 49.6)]],
    "LED_A": [[(bp(25), 57.22), (bp(25), 60.0)]],
    # --- left driver: inputs from the left, A and B joined under the module
    "L_IN1": [[(bp(26), BY), (bp(26), lin(3)), (LX, lin(3))],
              [(LX, lin(3)), (50.85, lin(3)), (50.85, lin(5)), (LX, lin(5))]],
    "L_IN2": [[(bp(27), BY), (bp(27), lin(2)), (LX, lin(2))],
              [(LX, lin(2)), (52.7, lin(2)), (52.7, lin(6)), (LX, lin(6))]],
    # outputs out of the module's inner side and up to J7 (FL, bridge A) and J6 (RL, bridge B), in lanes 1.42 apart
    # from x 62.16 (pad radius, clearance and half a track inside the output row) to J7 pin 2 at 57.9, each turning
    # 45 degrees onto its header pin
    "L_BO1": [[(LOUT_X, lin(1)), (62.16, lin(1)), (62.16, 47.24), (65.52, 43.88), (65.52, 40.0)]],
    "L_BO2": [[(LOUT_X, lin(2)), (60.74, lin(2)), (60.74, 45.66), (62.98, 43.42), (62.98, 40.0)]],
    "L_AO2": [[(LOUT_X, lin(3)), (59.32, lin(3)), (59.32, 44.08), (60.44, 42.96), (60.44, 40.0)]],
    "L_AO1": [[(LOUT_X, lin(4)), (57.9, lin(4)), (57.9, 40.0)]],
}
for _a, _b in ((17, 18), (19, 20), (21, 22), (23, 24)):
    _name = {17: "FR", 19: "FL", 21: "RR", 23: "RL"}[_a]
    FIXED[_name + "_A"] = [[(bp(_a), BY), (bp(_a), ENC_Y)]]
    FIXED[_name + "_B"] = [[(bp(_b), BY), (bp(_b), ENC_Y + 2.54), (bp(_a), ENC_Y + 2.54)]]


def spec():
    parts = [
        Part("U1", "ProxiMesh:Glyph_S3_Sockets_Short", "Glyph S3", GX, GY, 0, dict(GLYPH)),
        Part("U2", DRV, "DRV8833 right", RX0, RIN_Y, 90,
             {"GND": "GND", "BIN2": "R_IN2", "BIN1": "R_IN1", "STBY": "NSLEEP", "AIN1": "R_IN1", "AIN2": "R_IN2",
              "BO1": "R_BO1", "BO2": "R_BO2", "AO2": "R_AO2", "AO1": "R_AO1", "VM": "VM_R"}),
        Part("U3", DRV, "DRV8833 left", LX, LY0, 0,
             {"GND": "GND", "BIN2": "L_IN2", "BIN1": "L_IN1", "STBY": "NSLEEP", "AIN1": "L_IN1", "AIN2": "L_IN2",
              "BO1": "L_BO1", "BO2": "L_BO2", "AO2": "L_AO2", "AO1": "L_AO1", "VM": "VM_L"}),
        # bucks: set U4 to 5.0 V and U5, U6 to 10.0 V before fitting
        Part("U4", MP, "MP1584 5V", MPX, U4Y, 180, {"IN+": "VBAT", "IN-": "GND", "OUT+": "5V", "OUT-": "GND"}),
        Part("U5", MP, "MP1584 VM right 10V", MPX, U5Y, 180,
             {"IN+": "VMOT", "IN-": "GND", "OUT+": "VM_R", "OUT-": "GND"}),
        Part("U6", MP, "MP1584 VM left 10V", MPX, U6Y, 180,
             {"IN+": "VMOT", "IN-": "GND", "OUT+": "VM_L", "OUT-": "GND"}),
        Part("JP1", "ProxiMesh:WireLink_P10.16mm", "Link", JP_X, 6.84, 270, {"1": "VM_R"}),
        # power entry: battery -> main switch -> VBAT -> kill switch -> VMOT
        Part("J1", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
             "Battery 3S", J1X, J1Y, 90, {"1": "BAT+", "2": "GND"}),   # wire entry faces the rear edge
        Part("J2", XH2, "Main switch", 94.0, J2Y, 180, {"1": "BAT+", "2": "VBAT"}),
        Part("J3", XH2, "Kill switch", 94.0, J3Y, 180, {"1": "VBAT", "2": "VMOT"}),
        Part("D1", "Diode_THT:D_DO-41_SOD81_P7.62mm_Horizontal", "1N5819", 19.5, 21.4, 90,
             {"1": "VB", "2": "5V"}),
        # sense dividers: VBAT 47k / 10k (max 2.2 V at 12.6 V), VMOT 33k / 10k (max 2.9 V)
        Part("R1", R_H, "47k", R1_X, 19.0, 90, {"1": "VBAT_S", "2": "VBAT"}),
        Part("R2", R_H, "10k", tp(2), 27.5, 270, {"1": "VBAT_S", "2": "GND"}),
        Part("R3", R_H, "33k", R3_X, 20.75, 90, {"1": "KILL_S", "2": "VMOT"}),
        Part("R5", R_H, "10k", tp(1), 27.5, 270, {"1": "KILL_S", "2": "GND"}),
        Part("R4", R_H, "10k", NSL_X, 26.6, 0, {"1": "NSLEEP", "2": "GND"}),
        Part("R6", R_H, "330", bp(25), 49.6, 270, {"1": "LED", "2": "LED_A"}),
        Part("D2", "LED_THT:LED_D3.0mm", "LED", bp(26), 60.0, 180, {"1": "GND", "2": "LED_A"}),
        Part("SW1", "ProxiMesh:SW_Tactile_6x6mm_THT", "ARM", 12.0, 16.5, 180, {"1": "ARM", "2": "GND"}),
        # BU03 port: 1 5V, 2 GND, 3 RX (from the kit's TX)
        Part("J8", HDR.format(3), "BU03", 15.5, 6.0, 0, {"1": "5V", "2": "GND", "3": "UWB_RX"}),
        # motor headers, pin 1 on each bridge's OUT2: right side on U2 (J4 front = bridge A, J5 rear = B),
        # left side on U3 (J7 front = bridge A, J6 rear = B)
        Part("J4", HDR.format(2), "FR motor", 45.2, 9.79, 180, {"1": "R_AO2", "2": "R_AO1"}),
        Part("J5", HDR.format(2), "RR motor", 45.2, 12.33, 0, {"1": "R_BO2", "2": "R_BO1"}),
        Part("J6", HDR.format(2), "RL motor", 62.98, 40.0, 90, {"1": "L_BO2", "2": "L_BO1"}),
        Part("J7", HDR.format(2), "FL motor", 60.44, 40.0, 270, {"1": "L_AO2", "2": "L_AO1"}),
    ]
    for ref, a, name in (("J9", 17, "FR"), ("J10", 19, "FL"), ("J11", 21, "RR"), ("J12", 23, "RL")):
        parts.append(Part(ref, HDR.format(4), name + " encoder", bp(a), ENC_Y, 0,
                          {"1": name + "_A", "2": name + "_B", "3": "GND", "4": "3V3"}))

    silk = [("PROXIMESH CAR rev A", 77.0, 68.6, 1.0), ("ANTENNA: NO COPPER", 51.3, 35.0, 0.8),
            ("BAT+", 97.6, J1Y + 1.7, 0.7), ("GND", 97.6, J1Y - 9.0, 0.7), ("MAIN", 98.3, J2Y, 0.7),
            ("KILL", 98.3, J3Y, 0.7), ("5V BUCK", MPX, U4Y, 1.0),
            ("10V R BUCK", MPX, U5Y, 1.0), ("10V L BUCK", MPX, U6Y, 1.0), ("LINK", 61.6, 11.9, 0.6),
            ("BU03", 15.5, 13.6, 0.7), ("ARM", 8.75, 19.6, 0.8),
            ("FR", 47.6, 8.5, 0.7), ("RR", 47.6, 15.2, 0.7), ("FL", 59.2, 37.7, 0.8), ("RL", 64.25, 37.7, 0.8),
            ("LED", 39.4, 62.6, 0.7)]
    for x, name in ((bp(17), "FR"), (bp(19), "FL"), (bp(21), "RR"), (bp(23), "RL")):
        silk.append((name, x + 1.2, 63.2, 0.7))
    return Spec(
        name="car-controller", title="ProxiMesh Car Controller", rev="A", w=W, h=H, radius=3,
        holes=[(4.5, 4.5), (95.5, 4.5), (4.5, 65.5), (95.5, 65.5)], parts=parts,
        # No copper under or past the Glyph's PCB antenna (its last ~5 mm, x 45.8 to 50.8).
        keepouts=[Keepout(45.6, 22.0, 57.0, 48.0, "antenna")],
        widths={"BAT+": 1.5},
        fixed=FIXED,
        silk=silk,
        comments=["Single-sided in-house car controller, 100 x 70 mm",
                  "Glyph S3, 2x DRV8833, 3x MP1584, sensing, encoders, BU03 port"])


if __name__ == "__main__":
    s = spec()
    fab = "--no-fab" not in sys.argv
    pcb, failed, viol, unconn = pcbgen.build(s, HERE, fab=fab)
    pcbgen.dump_geometry(pcb, os.path.join(HERE, "geometry.json"))
    print("unrouted:", failed, "violations:", len(viol), "unconnected:", len(unconn))
    for v in (viol + unconn)[:40]:
        print(" ", v.get("type"), v.get("description"), [i.get("description") for i in v.get("items", [])])
