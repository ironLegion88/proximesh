"""Parameters of the Glyph node box (all dimensions in mm).

Frame used by every script: X runs left to right as seen from the front (screen on the left), Y runs from the
front wall to the back wall, Z points up. The origin is the inner left-front corner of the interior, at the
underside of the base floor, so Z = 0 is the print bed for the base.

Board coordinates in the design inputs follow KiCad (origin top-left, Y down, component side up). Boards in this
box lie component side up (carrier, HW-465A) or component side toward the lid (keys board, TFT glass), with board
"top" (y = 0) toward the back wall.

Comment tags:
  MEASURE   starting value that has not been measured on our parts; check it before printing (see README).
  DRAWING   taken from the vendor outline drawing of the MSP2807 2.8 in module (LCDWiki "MSP2807_Size.pdf",
            V1.0); still to be confirmed on our module.
  PHOTO     estimated from HW-465A product photos; still to be measured.
  FIXED     board outline or hole position fixed in the design inputs (the PCB lane lays out to these).
  DESIGN    a choice of this enclosure.
"""

# ----------------------------------------------------------------------------------------------- print process
NOZZLE = 0.4  # DESIGN K1C stock nozzle
LAYER = 0.2  # DESIGN layer height used for every part
WALL = 1.8  # DESIGN side walls: 4 perimeters (0.42 + 3 x 0.45)
FLOOR = 1.6  # DESIGN base floor, 8 layers
LID_T = 2.0  # DESIGN lid face plate, 10 layers
R_PLAN = 7.0  # DESIGN outer corner radius of the body in plan
FACE_CHAMFER = 2.0  # DESIGN 45 degree chamfer on the face edge (printable face-down, unlike a round)
BOTTOM_CHAMFER = 0.8  # DESIGN 45 degree chamfer on the bottom edge (also hides elephant foot)
MIN_CLEAR = 0.5  # DESIGN clearance the interference check demands between parts that must not touch

# ----------------------------------------------------------------------------------------------- fasteners
M3_CLEAR_D = 3.4  # DESIGN clearance hole for M3
M3_HEAD_D = 5.5  # M3 socket head
M3_HEAD_H = 3.0
M3_POCKET_D = 6.2  # DESIGN counterbore for an M3 socket head (5.5) driven from below
INSERT_M3_D = 3.8  # hole for the brass M3 heat-set inserts on hand: 4.3 mm knurl diameter (measured) minus 0.5
INSERT_M3_LID_L = 6.0  # DESIGN M3 x 6 inserts in the lid bosses and columns
INSERT_M3_BASE_L = 4.0  # DESIGN M3 x 4 inserts in the two left carrier posts
M2_PILOT_D = 1.8  # MEASURE pilot for M2 screws self-tapping into PETG (print a test if unsure; 1.6-1.9 works)
M2_HEAD_D = 3.8  # M2 socket head
M2_HEAD_H = 2.0
M2_WASHER_D = 5.0
M2_WASHER_T = 0.3
M3_WASHER_D = 7.0
M3_WASHER_T = 0.5

# ----------------------------------------------------------------------------------------------- HW-465A UPS board
UPS_L = 88.8  # measured (caliper): PCB length (USB-C end to output end)
UPS_W = 42.0  # measured (caliper): PCB width
UPS_PCB_T = 1.6  # measured (caliper)
UPS_UNDER = 11.0  # height of the support posts: 10.0 capacitor allowance + 1.0 margin
UPS_UNDER_PARTS = 10.0  # tallest part under the PCB: 8.0 measured, 10.0 allowed for other boards (model only)
UPS_HOLDER_H = 22.0  # measured top of the 18650 holder (cell fitted) above the PCB top
UPS_HOLDER_GAP_USB = 6.3  # measured (caliper): PCB edge to holder at the USB-C end
UPS_HOLDER_GAP_OUT = 4.0  # measured (caliper): PCB edge to holder at the other end
UPS_HOLE_INSET = 3.45  # measured (caliper): 3.4 from the short edges, 3.5 from the long edges, one value; corner hole centres from both edges (only the support posts use this)
UPS_HOLE_D = 4.0  # measured (caliper); model only
UPS_USBC_W = 8.94  # USB-C receptacle (standard)
UPS_USBC_H = 3.26
UPS_USBC_DEPTH = 7.35
UPS_USBC_OVERHANG = 1.0  # measured: receptacle face beyond the PCB edge
UPS_USBC_V = 21.0  # measured (caliper): receptacle centre across the board width (centred)
CELL_D = 18.5  # 18650 cell
CELL_L = 65.5
CELL_PITCH = 20.6  # MEASURE centre distance of the two cells in the holder

# ----------------------------------------------------------------------------------------------- node carrier rev B
CARRIER_W = 46.0  # FIXED
CARRIER_H = 66.0  # FIXED
CARRIER_T = 1.6  # FIXED
CARRIER_R = 3.0  # FIXED corner radius
CARRIER_HOLES = [(4.0, 4.0), (42.0, 4.0), (4.0, 62.0), (42.0, 62.0)]  # FIXED, board coordinates
CARRIER_HOLE_D = 3.2  # FIXED
CARRIER_STANDOFF = 6.0  # DESIGN floor to carrier underside (room for THT leads, insert depth for M3 x 8)
CARRIER_PARTS_H = 20.0  # FIXED (inputs) JST-XH connectors with their plugs and wires, above the carrier
HDR_PITCH = 2.54
MALE_HDR_PLASTIC = 2.5  # standard 2.54 mm male header plastic (pins 8.5 above the board)
DUPONT_L = 14.0  # standard female Dupont housing length; seated on the plastic it ends 16.5 above the board
DUPONT_W = 2.54
JUMPER_ENVELOPE_H = 22.5  # FIXED (carrier rev B) header with Dupont housings and the wires turning over
# carrier rev B connectors (final layout), board coordinates: (x, y of pin 1, number of pins); pin n at y1 + dir*(n-1)*2.54
J2 = (38.5, 54.57, 9, -1)  # FIXED TFT pins 1-9 (VCC GND CS RESET DC SDI SCK LED SDO), pin 1 at the USB end
J5 = (9.0, 29.2, 5, +1)  # FIXED TFT pins 10-14 (touch), pin 1 = TFT pin 10
J4 = (4.5, 21.58, 4, +1)  # FIXED keys lead: 1 KEYS_REF, 2 LED, 3 GND, 4 KEYS
J3_COURTYARD = (0.5, 9.0, 51.1, 57.95)  # FIXED JST-XH 2P vertical, UPS input; plug inserts from above
J1_COURTYARD = (35.55, 42.4, 13.5, 32.0)  # FIXED JST-XH 6P vertical, UWB port (optional)
D2_PADS = ((2.58, 47.8), (10.2, 47.8))  # FIXED axial diode lying flat
D2_H = 3.0  # FIXED (~)

# Glyph S3 on female sockets
GLYPH_W = 22.9
GLYPH_L = 50.8
GLYPH_T = 1.6
GLYPH_CX = 23.0  # FIXED board x of the module centre line
GLYPH_Y0 = 15.2  # FIXED board y of the antenna end; USB-C end flush with y = 66
GLYPH_ROWS_X = (12.84, 33.16)  # FIXED header rows
GLYPH_SOCKET_H = 8.5  # measured (caliper): female socket height
GLYPH_PIN_PLASTIC = 2.5  # measured (caliper): plastic on the module's male pins
GLYPH_TOP_PARTS = 6.5  # measured (caliper): tallest part above the module PCB
GLYPH_ANT_L = 12.8  # FIXED antenna: board y 15.2 to 28
GLYPH_USBC_OVERHANG = 0.5  # MEASURE receptacle face beyond the module edge
GLYPH_USBC_ZOFF = 1.63  # measured (caliper): receptacle centre above the module PCB top (receptacle on the top side)
ANTENNA_KEEPOUT = 10.0  # FIXED (inputs) plastic only within this distance of the antenna

# ----------------------------------------------------------------------------------------------- TFT module
TFT_L = 85.5  # measured (caliper): PCB length
TFT_W = 50.0  # measured (caliper): PCB width
TFT_PCB_T = 1.6  # DRAWING
TFT_HOLE_D = 3.4  # measured (caliper)
TFT_HOLE_FAR = 3.0  # measured (caliper): hole centres from the far short edge (the one without the header)
TFT_HOLE_PITCH_L = 75.0  # measured (caliper): hole centre pitch along the length
TFT_HOLE_SIDE = 3.2  # hole centres from both long edges: (50 - 43.6 measured pitch) / 2 (3.0 measured, within the 3.4 hole's play)
TFT_GLASS_L = 69.5  # envelope of the touch panel: 68.5 measured, but its edge readings (6.0 from the far edge, 10.0 from the header edge) span 69.5
TFT_GLASS_W = 50.0  # measured (caliper)
TFT_GLASS_T = 4.3  # measured (caliper): glass top above the PCB front face
TFT_GLASS_FAR = 6.0  # measured (caliper): glass edge from the far short edge
GLASS_CLEAR = 0.5  # DESIGN pocket clearance around the glass envelope; the TFT bosses are notched to it
TFT_VA_L = 60.0  # viewing window: 8.5 from the far edge to 17.0 from the header edge (lit area measured 58.5)
TFT_VA_W = 45.0  # viewing window: 2.5 in from each long edge (lit area measured 43.5)
TFT_VA_FAR = 8.5  # viewing window start from the far short edge
TFT_BACK_H = 3.0  # measured (caliper): tallest part on the back, header excluded
TFT_HDR_EDGE = 1.5  # measured (caliper): header pin row from the header short edge
TFT_HDR_SPAN = (8.2, 8.2 + 13 * 2.54)  # first and last pin across the width (pin 1 at 8.2, measured)
TFT_HDR_PLASTIC = (0.24, 2.78)  # DRAWING header plastic below the PCB back (from the side view)
TFT_DUPONT_DROP = TFT_HDR_PLASTIC[1] + DUPONT_L  # housings end 16.8 below the PCB (16.5 measured)

# ----------------------------------------------------------------------------------------------- keys board
KEYS_W = 46.0  # FIXED
KEYS_H = 46.0  # FIXED
KEYS_T = 1.6
KEYS_R = 3.0  # FIXED
KEYS_HOLES = [(4.0, 4.0), (42.0, 4.0), (4.0, 42.0), (42.0, 42.0)]  # FIXED
KEYS_HOLE_D = 3.2
KEYS = {"UP": (20.0, 11.0), "OK": (20.0, 23.0), "DOWN": (20.0, 35.0), "BACK": (34.0, 33.0)}  # FIXED centres
LED_XY = (34.0, 10.0)  # FIXED status LED centre
J1_PADS = [(42.5, 17.62 - i * 2.54) for i in range(4)]  # FIXED soldered lead pads 1-4 (KEYS_REF, LED, GND, KEYS)
KEYS_LEADS = 2.0  # MEASURE THT leads and solder below the keys board
SW_BODY = 6.0  # measured (caliper): push-button body side
SW_BODY_H = 3.5  # MEASURE body height above the PCB (12 x 12: about 3.8)
SW_H = 5.0  # measured (caliper): actuator top above the PCB, seated
SW_ACT_D = 3.5  # MEASURE actuator diameter (12 x 12: about 6.7)
LED_D = 3.0  # 3 mm LED
LED_FLANGE_D = 3.8
LED_H = 6.0  # MEASURE dome top above the keys board as soldered (keep it at most 6.5)

# ----------------------------------------------------------------------------------------------- key caps
CAP_CLEAR = 0.25  # DESIGN radial clearance between cap stem and lid hole
CAP_LIP = 0.9  # DESIGN flange overhang beyond the stem (retains the cap)
CAP_FLANGE_T = 1.0  # DESIGN
CAP_GAP = 0.2  # DESIGN rest gap between flange and actuator (prevents a pre-pressed switch)
CAP_PROTRUDE = 1.6  # DESIGN cap top above the face
CAP_FLAT = 0.5  # DESIGN depth of the anti-rotation flat on UP, DOWN and BACK caps
CAP_MARK_DEPTH = 0.4  # DESIGN engraved symbol on the cap top

# ----------------------------------------------------------------------------------------------- power switch
PWR_SW = "toggle"  # chosen: flick switch with a 6 mm threaded collar; build_all writes a base for each
ROCKER_CUT = (13.2, 19.2)  # MEASURE panel cut-out, width (Y) x height (Z); KCD1-type snap-in rocker
ROCKER_BEZEL = (15.0, 21.0, 2.5)  # MEASURE bezel width, height, thickness outside the wall
ROCKER_DEPTH = 24.0  # MEASURE body + terminals + bent wires behind the wall
TOGGLE_HOLE_D = 6.4  # bushing hole for the 6.0 collar (measured)
TOGGLE_BODY = (8.5, 14.0, 23.0)  # body width (Y), height (Z), depth with wires behind the wall: 8 x 13.5 x 22 measured, plus margin
PWR_SW_Y = 55.0  # DESIGN switch centre on the left wall
PWR_SW_Z = 18.0  # DESIGN

# ----------------------------------------------------------------------------------------------- USB-C cable plugs
USBC_PLUG = (12.0, 8.0)  # measured (caliper): overmould width x height of the cables in use
USBC_SHELL = (8.3, 2.5, 6.6)  # plug shell width, height, insertion depth (standard)
USBC_CUT = (14.0, 10.0)  # DESIGN wall cut-out width x height (plug + 1.0 per side)

# ----------------------------------------------------------------------------------------------- layout (DESIGN)
UPS_X0 = 1.5  # HW-465A PCB left edge (receptacle face 0.5 from the left wall)
UPS_Y0 = 3.5  # HW-465A PCB front edge (switch sits behind the board)
BAY_W = 10.0  # ribbon bay between HW-465A and carrier: TFT header, jumper loop, two lid screws
RIGHT_GAP = 1.0  # carrier to right wall
CARRIER_Y0 = 1.0  # carrier front edge (Glyph USB-C end) to front wall
CARRIER_BACK_GAP = 1.0
TFT_HDR_BAY = 2.0  # TFT header pin row this far into the bay (past the HW-465A end)
TFT_UPS_CLEAR = 1.0  # TFT back parts above the cell holder
LID_SKIN_GLASS = 1.0  # face skin over the glass border (window frame)
LED_SKIN = 0.6  # light window over the status LED (3 layers of white PETG)
LED_POCKET_D = 4.4
Z_SPLIT = 31.0  # top of the base walls (outer seam)
TONGUE_H = 2.0  # base tongue above the seam
TONGUE_T = 0.8  # base tongue thickness (inner part of the wall)
RABBET_GAP = 0.15  # lateral clearance tongue to lid skirt
TONGUE_TOP_GAP = 0.2  # tongue top to lid
BAY_POST_D = 8.5  # base pillars for the two bay lid screws
BAY_BOSS_D = 7.5  # matching lid bosses
BAY_POST_WEB = 5.0  # solid pillar section under the seam that the screw passes through
LID_COLUMN_D = 7.0  # lid columns on the carrier's right holes
CARRIER_POST_D = 7.0  # left posts (M3 insert)
RIGHT_POST_D = 8.6  # right posts (head pocket from below, 1.2 mm walls)
RIGHT_POST_WEB = 3.0  # solid section under the carrier on the right posts
COLUMN_GAP = 0.1  # lid column end to carrier top
TFT_BOSS_D = 5.6
KEYS_BOSS_D = 7.0
SNAP_TABS_Y = (12.0, 40.0)  # lid snap tabs on the left wall (hold the screwless left end down)
SNAP_TAB_W = 8.0
SNAP_TAB_T = 1.2
SNAP_TAB_L = 9.0  # below the seam
SNAP_CATCH = 0.6
UPS_LIP_Y = (8.0, 39.0)  # wedge lips on the left wall over the HW-465A USB-C end (start Y of each 6 mm lip)
UPS_LIP_W = 6.0
UPS_LIP_OVER = 1.4  # lip overlap onto the PCB
UPS_HOOK_V = (10.0, 30.0)  # snap hooks at the HW-465A output end (board v of each hook start)
UPS_HOOK_W = 5.0
UPS_HOOK_T = 1.6
UPS_HOOK_OVER = 1.1
UPS_FENCE_U = (30.0, 60.0)  # side fences along the HW-465A long edges (board u of each fence start)
UPS_FENCE_L = 6.0
FIT = 0.2  # DESIGN clearance around boards in lips, hooks and fences
VENT_SLOTS = 8  # floor slots under the HW-465A boost converter
VENT_W = 2.0
VENT_L = 24.0

# ----------------------------------------------------------------------------------------------- role labels
ROLES = ["COORDINATOR", "GATEWAY", "RELAY 1", "RELAY 2", "FAR NODE"]
LABEL = ROLES[0]  # default for lid.py; build_all writes one lid per role
LABEL_FONT = "Arial"
LABEL_SIZE = 6.0  # font size (cap height about 4.3)
LABEL_DEPTH = 0.6  # engraving depth (3 layers)

# =============================================================================================== derived values
CARRIER_X0 = UPS_X0 + UPS_L + BAY_W
X_IN = CARRIER_X0 + CARRIER_W + RIGHT_GAP
Y_IN = CARRIER_Y0 + CARRIER_H + CARRIER_BACK_GAP
R_IN = R_PLAN - WALL
CX, CY = X_IN / 2, Y_IN / 2
L_OUT, W_OUT = X_IN + 2 * WALL, Y_IN + 2 * WALL

# Z stack: HW-465A sets the height under the TFT, the TFT stack sets the face
UPS_PCB_Z = FLOOR + UPS_UNDER  # underside of the HW-465A PCB
UPS_TOP_Z = UPS_PCB_Z + UPS_PCB_T + UPS_HOLDER_H
TFT_PCB_BACK_Z = UPS_TOP_Z + TFT_UPS_CLEAR + TFT_BACK_H
TFT_PCB_FRONT_Z = TFT_PCB_BACK_Z + TFT_PCB_T
GLASS_FRONT_Z = TFT_PCB_FRONT_Z + TFT_GLASS_T
FACE_Z = GLASS_FRONT_Z + LID_SKIN_GLASS  # overall height of the closed box
LID_UNDER_Z = FACE_Z - LID_T

# keys stack hangs from the face
KEYS_PCB_TOP_Z = LID_UNDER_Z - CAP_FLANGE_T - CAP_GAP - SW_H
KEYS_PCB_Z = KEYS_PCB_TOP_Z - KEYS_T

# carrier and Glyph
CARRIER_Z = FLOOR + CARRIER_STANDOFF
CARRIER_TOP_Z = CARRIER_Z + CARRIER_T
GLYPH_PCB_Z = CARRIER_TOP_Z + GLYPH_SOCKET_H + GLYPH_PIN_PLASTIC
GLYPH_USBC_ZC = GLYPH_PCB_Z + GLYPH_T + GLYPH_USBC_ZOFF
UPS_USBC_ZC = UPS_PCB_Z - UPS_USBC_H / 2  # receptacle on the underside (photos)

# positions of the lid-mounted boards
TFT_HDR_X = UPS_X0 + UPS_L + TFT_HDR_BAY
TFT_X0 = TFT_HDR_X - (TFT_L - TFT_HDR_EDGE)
TFT_Y0 = (Y_IN - TFT_W) / 2
KEYS_X0 = CARRIER_X0
KEYS_Y0 = (Y_IN - KEYS_H) / 2

BAY_CX = UPS_X0 + UPS_L + BAY_W / 2


def carrier_xy(x, y):
    """Carrier board coordinates (KiCad, y down, y = 66 at the front wall) to box X, Y."""
    return CARRIER_X0 + x, CARRIER_Y0 + CARRIER_H - y


def header_pins(conn):
    """Board coordinates of the pins of a carrier header given as (x, y of pin 1, pins, direction)."""
    x, y1, n, d = conn
    return [(x, y1 + d * i * HDR_PITCH) for i in range(n)]


def tft_pin_xy(n):
    """Box X, Y of TFT header pin n (1 = VCC). The drawing puts pin 1 at 8.49 from the long edge that ends up
    at the front of the box (glass up, header toward the keys)."""
    return TFT_HDR_X, TFT_Y0 + TFT_HDR_SPAN[0] + (n - 1) * HDR_PITCH


def keys_xy(x, y):
    """Keys board coordinates (KiCad, y down, seen from the face) to box X, Y."""
    return KEYS_X0 + x, KEYS_Y0 + KEYS_H - y


def tft_xy(u, v):
    """TFT coordinates: u from the far short edge toward the header, v across the width from the front edge."""
    return TFT_X0 + u, TFT_Y0 + v


def ups_xy(u, v):
    """HW-465A coordinates: u from the USB-C end, v across the width from the front edge."""
    return UPS_X0 + u, UPS_Y0 + v


# key cap stem diameter follows the switch body, limited by the closest key pitch
_KEY_PTS = list(KEYS.values())
KEY_PITCH_MIN = min(
    ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for i, a in enumerate(_KEY_PTS) for b in _KEY_PTS[i + 1 :]
)
CAP_D = min(SW_BODY + 1.0, KEY_PITCH_MIN - 2 * CAP_LIP - 1.0)
CAP_FLANGE_D = CAP_D + 2 * CAP_LIP
CAP_HOLE_D = CAP_D + 2 * CAP_CLEAR

# lid screws: two in the bay (base pillars) and two through the carrier's right holes (clamp the carrier)
LID_SCREWS = [
    {"name": "bay front", "xy": (BAY_CX, 4.0), "kind": "bay"},
    {"name": "bay back", "xy": (BAY_CX, Y_IN - 4.0), "kind": "bay"},
    {"name": "carrier front-right", "xy": carrier_xy(*CARRIER_HOLES[3]), "kind": "carrier"},
    {"name": "carrier back-right", "xy": carrier_xy(*CARRIER_HOLES[1]), "kind": "carrier"},
]
CARRIER_INSERT_HOLES = [carrier_xy(*CARRIER_HOLES[0]), carrier_xy(*CARRIER_HOLES[2])]


def check():
    """Assert the layout invariants that the geometry relies on."""
    assert TFT_X0 >= 1.0, f"TFT does not fit at the left end (TFT_X0 = {TFT_X0:.2f})"
    assert TFT_X0 + TFT_L + 1.0 <= KEYS_X0, "TFT and keys board overlap"
    assert KEYS_X0 + KEYS_W <= X_IN - 0.5, "keys board does not fit"
    assert LID_SKIN_GLASS < LID_T, "glass pocket needs LID_SKIN_GLASS < LID_T"
    assert Z_SPLIT >= PWR_SW_Z + max(ROCKER_BEZEL[1], TOGGLE_BODY[1]) / 2 + 1.5, "seam cuts the power switch"
    assert Z_SPLIT >= GLYPH_USBC_ZC + USBC_CUT[1] / 2 + 2.0, "seam cuts the Glyph USB-C opening"
    assert Z_SPLIT - SNAP_TAB_L > UPS_PCB_Z + UPS_PCB_T, "snap tabs reach the HW-465A"
    assert CAP_D >= 5.0, "key pitch too small for a printable cap"
    assert KEYS_PCB_Z - KEYS_LEADS > CARRIER_TOP_Z + CARRIER_PARTS_H + MIN_CLEAR, "keys board meets carrier plugs"
    assert KEYS_PCB_Z - KEYS_LEADS >= CARRIER_TOP_Z + JUMPER_ENVELOPE_H + MIN_CLEAR, "keys board meets the jumpers"
    return True


if __name__ == "__main__":
    check()
    for k in [
        "X_IN", "Y_IN", "L_OUT", "W_OUT", "FACE_Z", "Z_SPLIT", "UPS_PCB_Z", "UPS_TOP_Z", "TFT_PCB_BACK_Z",
        "TFT_PCB_FRONT_Z", "LID_UNDER_Z", "KEYS_PCB_TOP_Z", "CARRIER_TOP_Z", "GLYPH_PCB_Z", "GLYPH_USBC_ZC",
        "UPS_USBC_ZC", "TFT_X0", "TFT_Y0", "TFT_HDR_X", "KEYS_X0", "KEYS_Y0", "CAP_D", "CAP_HOLE_D",
    ]:
        print(f"{k:16s} {globals()[k]:8.2f}")
