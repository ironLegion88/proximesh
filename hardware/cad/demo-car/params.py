"""Parameters of the ProxiMesh demo car chassis (units: mm).

Vehicle frame used by every script: X forward, Y to the left, Z up. The origin is on
the floor plane, midway between the front and rear axles, on the centreline.

Values marked MEASURE are starting values taken from datasheets or estimates; measure
the real part and change them here before printing (see the measurement table in
README.md). Derived values below the "derived" line are computed; do not edit them.
"""

# --------------------------------------------------------------------------- printer
BED_X, BED_Y, BED_Z = 220.0, 220.0, 250.0   # Creality K1C build volume
NOZZLE = 0.4

# --------------------------------------------------------------------------- fasteners
M3_CLEAR = 3.4            # M3 clearance hole
M3_HEAD_D = 5.5           # M3 socket head diameter
INSERT_OD = 4.3           # measured: knurl (largest) diameter of the M3 x 4 brass heat-set inserts on hand
INSERT_HOLE = INSERT_OD - 0.5   # hole for the insert (3.8 for the 4.3 mm inserts)
INSERT_LEN = 4.0          # M3 x 4 inserts everywhere
INSERT_DEPTH = INSERT_LEN + 3.5  # hole depth: an M3 x 12 through the deck and its spacer stops 2.5 short of the bottom, an M3 x 8 through the 1.6 mm board 1.1
M2_PILOT = 1.7            # pilot for an M2 machine screw tapped directly into PETG
M2_CLEAR = 2.4            # M2 clearance hole
M2_HEAD_D = 3.8           # M2 socket head diameter
M2_NUT_AF = 4.0           # M2 nut across flats
M2_NUT_T = 1.6            # M2 nut thickness

# --------------------------------------------------------------------------- N20 encoder motor
GB_W = 12.0               # MEASURE gearbox width (lies horizontal, along X)
GB_H = 10.0               # MEASURE gearbox height (vertical)
GB_LEN = 9.0              # MEASURE gearbox length along the shaft
CAN_LEN = 15.0            # MEASURE motor can length
ENC_LEN = 8.0             # MEASURE encoder board and magnet beyond the can
ENC_D = 12.0              # MEASURE encoder board outline (treated as round)
CONN_LEN = 7.0            # MEASURE encoder PH2.0 plug plus cable bend beyond the encoder
SHAFT_D = 3.0             # MEASURE output shaft diameter
SHAFT_FLAT = 2.5          # MEASURE shaft size across the D flat
SHAFT_LEN = 10.0          # MEASURE shaft length beyond the gearbox face
GB_FACE_HOLE = 6.5        # hole in the wall skin for the gearbox bearing boss and shaft
MOTOR_LEN = GB_LEN + CAN_LEN + ENC_LEN   # 32 by default (MEASURE the total)

# --------------------------------------------------------------------------- battery, BMS
BAT_ALONG_Y = 70.0        # measured 3S pack length (lies across the car), leads out of one 70 x 25 face
BAT_ALONG_X = 50.0        # measured 3S pack width (along the car)
BAT_H = 25.0              # measured 3S pack thickness
BAT_CLEAR = 0.75          # clearance per side in the battery bay
BMS_X, BMS_Y, BMS_H = 45.0, 45.0, 5.0   # MEASURE optional TDT 3S BMS, rests on the pack
STRAP_W = 22.0            # strap slot length (20 mm hook-and-loop strap or two zip ties)
STRAP_T = 3.5             # strap slot width

# --------------------------------------------------------------------------- wheels
WHEEL_D = 60.0            # wheel diameter (tread surface, without rubber bands)
WHEEL_W = 16.0            # wheel width
RIM_T = 2.4               # rim wall thickness
WEB_T = 1.6               # web (inner face) thickness
HUB_D = 12.0              # hub outside diameter
HUB_LEN = 9.5             # hub length from the inner face
WHEEL_GAP = 1.2           # gap between the body side wall and the wheel inner face
SHAFT_FIT = 0.10          # diametral allowance added to the D bore (press fit after printing)
SET_SCREW = True          # radial M2 set screw with a captive nut in the hub
GROOVE_W = 4.0            # MEASURE rubber band width (two grooves per wheel)
GROOVE_D = 1.0            # groove depth
GROOVE_CENTRES = (4.5, 11.5)   # groove centres measured from the wheel inner face
SPOKE_HOLES = 5           # lightening holes in the web
SPOKE_HOLE_D = 15.0

# --------------------------------------------------------------------------- body
GROUND_CLEAR = 12.0       # floor underside above the ground (brief: at least 10)
FLOOR_T = 1.6
WALL_T = 2.0
CORNER_CHAMFER = 8.0      # vertical corner chamfer (look of the reference rover)
SKIN_T = 0.8              # wall skin in front of the gearbox (outward stop for the motor)
CENTER_GAP = 12.4         # gap between the two encoder plugs on one axle
WHEELBASE = 88.0
FRONT_BAY = 16.8          # front bay depth (switch bodies) beyond the front motor clamps
REAR_BAY = 8.8            # rear bay depth (mast piers) beyond the rear motors
REAR_PIER_D = 7.0         # rear pier depth from the rear wall's inner face: 2 mm of pier inside the rear deck inserts
MOTOR_FIT = 0.2           # clearance around the gearbox in its pocket and cradle

# Motor clamp (one per motor, two M2 screws tapped into the cradle bosses)
CLAMP_W = 11.0            # clamp width along the motor axis
CLAMP_EAR_T = 3.0         # ear thickness under the screw heads
CLAMP_ROOF_T = 2.5        # roof thickness over the motor
CLAMP_SIDE_T = 2.0        # hump side wall thickness
CLAMP_SQUEEZE = 0.3       # preload: ears stop this far above the bosses before tightening
CLAMP_SCREW_DX = 9.5      # screw offset from the motor axis
CLAMP_BOSS_D = 5.5
CLAMP_BOSS_LIFT = 0.5     # boss top above the motor axis
CLAMP_CORNER = 5.0        # plan-view chamfer on the ear corners (clears the body corner chamfers)

# --------------------------------------------------------------------------- deck and board
DECK_T = 2.0
DECK_SPACER_H = 5.0       # frame between the body rim and the deck: room above the motors for the encoder boards, plugs and cables (0 = deck on the body)
DECK_CLEAR = 3.0          # gap under the deck over the BMS on the pack (room for the strap)
STANDOFF_D = 8.0          # board standoffs (M3 x 4 inserts)
DECK_COLUMN_D = 8.0       # body columns under the front deck screws (M3 x 4 inserts)
STANDOFF_H = 6.0          # deck top to board underside
BOARD_L, BOARD_W, BOARD_T = 100.0, 70.0, 1.6   # car controller board (fixed outline)
BOARD_R = 3.0
BOARD_HOLES = ((4.5, 4.5), (95.5, 4.5), (4.5, 65.5), (95.5, 65.5))   # board coordinates
BOARD_HOLE_D = 3.2
BOARD_PARTS_H = 20.0      # component envelope above the board
BOARD_LEADS_H = 1.5       # clipped THT leads under the board
BOARD_USB_Y = 35.0        # Glyph USB-C centre on the board's left edge (x = 0)
USB_ABOVE_BOARD = 14.2    # USB-C centre above the board top (Glyph on female sockets)
BOARD_FRONT_X = 50.0      # car X of the board's left edge (the USB-C edge faces forward)

# Corner pass-throughs for the motor leads (deck, outside the board outline)
FRONT_SLOT = (51.0, 58.0, 28.0, 42.0)    # x0, x1, |y|0, |y|1
REAR_SLOT = (-57.0, -51.0, 26.0, 38.0)
BAL_SLOT = (-8.0, 8.0, 36.5, 43.5)       # balance lead port, both sides of the deck

# Switches (deck front margin, bodies hang into the front bay). Both are flick (toggle) switches with a 6 mm
# threaded collar; MAIN_SW_TYPE = "rocker" brings back a snap-in rocker for main power.
MAIN_SW_TYPE = "toggle"
MAIN_SW_RECT = (19.2, 13.0)   # MEASURE rocker cut-out (along Y, along X)
MAIN_SW_POS = (59.5, -18.0)
MAIN_SW_PANEL_T = 1.6         # MEASURE panel thickness the rocker's snap clips need
MAIN_SW_BODY = (12.6, 18.6, 18.0)   # MEASURE rocker body below the panel top (X, Y, depth)
KILL_SW_HOLE = 6.4            # toggle (flick) switch hole for the measured 6 mm threaded collar (both switches)
KILL_SW_POS = (59.5, 16.0)
KILL_SW_BODY = (8.5, 13.0, 16.0)    # MEASURE toggle body below the panel (X, Y, depth)

# Optional top cover: lattice roof on four posts, clamped by the board screws (M3 x 25)
COVER_GAP = 0.5           # roof underside above the board component envelope
COVER_T = 2.0             # roof thickness
COVER_POST_D = 8.0        # posts land on the board top around its M3 holes
COVER_SCREW = 25.0        # M3 screw length through roof, post and board into the insert
ARM_BUTTON = (8.75, 14.25)   # board (x, y) of the ARM button (car controller SW1); None leaves the lattice open
ARM_HOLE_D = 12.0         # roof opening over the ARM button when ARM_BUTTON is set

# Stand-in modules on the car controller board, drawn only for the exploded presentation view (refs.py).
# Positions come from hardware/pcb/car-controller/build.py (board coordinates, mm); outlines and the Glyph heights
# from the same repository (tools/make_footprints.py, hardware/cad/node-box/params.py). The heights marked APPROX
# are not documented anywhere: they are plain boxes for the picture, not fit data.
GLYPH_BOARD_XY = (0.0, 50.8, 35.0 - 22.9 / 2, 35.0 + 22.9 / 2)   # x0, x1, y0, y1: USB-C edge at x = 0, 50.8 x 22.9
GLYPH_PCB_T = 1.6
GLYPH_ROW_Y = (24.84, 45.16)                                     # socket rows; top row pins 1-10, bottom row pins 14-28
GLYPH_TOP_ROW_X = (44.42 - 9 * 2.54, 44.42)                      # 1x10 socket, pin 10 .. pin 1 (antenna end)
GLYPH_BOT_ROW_X = (6.35 + 1 * 2.54, 6.35 + 15 * 2.54)            # 1x15 socket, pin 14 .. pin 28
GLYPH_SOCKET_H = 8.5      # female socket height (caliper, node box)
GLYPH_PIN_PLASTIC = 2.5   # male header plastic under the module (caliper, node box)
GLYPH_TOP_PARTS = 6.5     # tallest part above the module PCB (caliper, node box)
GLYPH_ANT_L = 12.8        # PCB antenna at the end opposite the USB-C
GLYPH_USBC = (8.94, 3.26, 7.35, 0.5)   # receptacle width, height, depth, overhang beyond the PCB edge
DRV_BODY = (21.0, 18.0)   # DRV8833 module along the pin rows, across them (caliper); rows 15.0 apart, 2.54 pitch
DRV_ROW = 15.0
DRV_PCB_T = 1.6           # APPROX standard PCB
DRV_PARTS_H = 2.0         # APPROX: driver IC and capacitors above the module PCB
DRV_RIGHT = (24.1, 20.6, 5.6)       # right driver U2: first pin x, input row y, output row y (rows run along board x)
DRV_LEFT = (49.0, 49.4, 64.0)       # left driver U3: input row x, first pin y, output row x (rows run along board y)
BUCK_BODY = (22.2, 17.0)  # MP1584 module outline along board x, y (caliper)
BUCK_CENTRES = ((77.5, 11.5), (77.5, 29.5), (77.5, 57.5))   # U4 5 V, U5 right motor rail, U6 left motor rail
BUCK_PCB_T = 1.6          # APPROX standard PCB
BUCK_GAP = 2.5            # APPROX: module PCB above the carrier board on its terminal pins
BUCK_COIL = (7.0, 7.0, 4.5)   # APPROX: inductor block on the module (x, y, height)

# Deck screw positions (into inserts in the body)
DECK_SCREWS = ((62.5, 39.0), (62.5, -39.0), (-56.0, 21.0), (-56.0, -21.0))

# --------------------------------------------------------------------------- mast and BU03
# BU03-Kit board frame: seen from the component side with the antenna edge at the top, u from the
# left long edge, v down from the antenna edge. On the mast the component side faces rearward, so
# u = 0 is the edge on the car's left (+Y); see bu03_to_car().
BU03_W = 35.56            # measured BU03-Kit PCB width (the antenna edge)
BU03_L = 64.5             # measured BU03-Kit PCB length
BU03_T = 1.6              # measured PCB thickness
BU03_ANT_OVER = 9.0       # measured antenna overhang beyond the top short edge
BU03_ANT_W = 13.0         # measured width of the overhanging antenna part
BU03_MOD_T = 3.0          # measured module thickness above the PCB
BU03_FRONT_H = 9.0        # tallest part on the component side: jumper caps on the BT0/BT1 header (not in the spec); stand-in only, nothing sits in front of it
BU03_HOLES = ((5.9, 49.3), (29.66, 49.3))   # measured mounting hole centres (u, v)
BU03_HOLE_D = 2.7         # M2.5 mounting holes (M2 screws used)
BU03_ROWS_U = (1.27, 34.29)   # soldered headers: two rows of 20 pins, 2.54 pitch, 33.02 apart (spec)
BU03_PIN_V = (3.47, 3.47 + 19 * 2.54)   # first and last pin centres from the antenna edge (spec: 3.47, then 48.26)
BU03_ROW_V = (BU03_PIN_V[0] - 1.27 - 0.3, BU03_PIN_V[1] + 1.27 + 0.3)   # header plastic along each row, plus 0.3
BU03_HEADER_W = 2.54      # header plastic width across a row (2.5 tall on the back, pins about 8.5)
BU03_PIN_FRONT = 2.5      # MEASURE pin ends and solder joints on the component side (about 2.5)
BU03_PLUG_DEPTH = 22.0    # Dupont keep-out behind the PCB: header plastic, 16.5 housing and the wire bend
BU03_LEADS = (("5V", 1.27, BU03_PIN_V[1]), ("PA2", 34.29, BU03_PIN_V[0] + 10 * 2.54))   # Dupont leads on back pins (u, v), plus GND
BU03_USB_U = (6.0, 29.8)  # USB-C port centres (TTL, USB) on the USB edge: spec drawing, scaled (good to about 1 mm)
BU03_USB_TOL = 1.0        # allowance either way along the edge for the scaled port centres
BU03_USB_PROUD = 0.7      # ports beyond the USB edge: 0.3 in the spec drawing, 0.7 in photos; the larger kept
BU03_USB_Y = 1.65         # top-mount USB-C receptacle centre above the component face
BU03_USB_PLUG = (12.0, 8.0, 28.0)   # measured cable overmould: width, thickness, length
BU03_USB_CLEAR = 1.0      # ribs cut back this far beyond the plug overmould below the USB edge
BU03_TAB_H = 1.0          # MEASURE USB-C shell tabs on the back (about 1 proud) ...
BU03_TAB_V = 4.0          # ... within about this distance of the USB edge
BU03_BACK_GAP = 22.0      # mast plate to PCB back: the Dupont keep-out depth
BU03_STANDOFF_D = 5.5     # standoffs at the mounting holes
BU03_SCREW_LEN = 8.0      # M2 x 8 socket screw through each hole into the standoff pilot
BU03_PILOT_DEPTH = 10.0   # M2 pilot depth in each standoff (an M2 x 10 also fits)
BU03_PAD = (6.0, 29.5, 0.0, 2.5)   # support pad behind the antenna end (u0, u1, v0, v1)
BU03_FIT = 0.25           # gap between the PCB outline and the side and top fences
BU03_ANTENNA_Z = 160.0    # centre of the antenna overhang above the floor
MAST_PLATE_T = 2.4
MAST_RIB_T = 2.6          # side rib (fence) thickness
MAST_W = 40.0
MAST_SCREWS_Y = 12.0      # mast screws at +/- this Y
MAST_SCREWS_Z = (19.0, 33.0)
MAST_LEAD_POCKET = 12.0   # snap lips this far behind the plate; the leads run between them and the plate

# ============================================================================ derived
AXLE_Z = WHEEL_D / 2.0
FLOOR_Z0 = GROUND_CLEAR
FLOOR_Z1 = GROUND_CLEAR + FLOOR_T
HALF_W = SKIN_T + MOTOR_LEN + CONN_LEN + CENTER_GAP / 2.0     # outer half width of the body
BODY_W = 2.0 * HALF_W
AXLE_X = WHEELBASE / 2.0
MOTOR_Z0 = AXLE_Z - GB_H / 2.0
MOTOR_Z1 = AXLE_Z + GB_H / 2.0
GB_FACE_Y = HALF_W - SKIN_T                 # gearbox face (inside the skin)
CLAMP_Y = HALF_W - WALL_T - 0.5 - CLAMP_W / 2.0   # clamp centre along the motor axis
BOSS_TOP = AXLE_Z + CLAMP_BOSS_LIFT
CLAMP_POCKET_TOP = MOTOR_Z1 - CLAMP_SQUEEZE      # with the ears seated on the bosses
CLAMP_TOP = CLAMP_POCKET_TOP + CLAMP_ROOF_T
BAT_Z0 = FLOOR_Z1
BAT_Z1 = FLOOR_Z1 + BAT_H
BODY_Z1 = max(CLAMP_TOP + 2.0, BAT_Z1 + BMS_H + DECK_CLEAR)   # body rim top
DECK_Z0 = BODY_Z1 + DECK_SPACER_H
DECK_Z1 = DECK_Z0 + DECK_T
BOARD_Z0 = DECK_Z1 + STANDOFF_H
BOARD_Z1 = BOARD_Z0 + BOARD_T
BODY_X1 = AXLE_X + GB_W / 2.0 + MOTOR_FIT + FRONT_BAY + WALL_T      # front outer face
BODY_X0 = -(AXLE_X + GB_W / 2.0 + MOTOR_FIT + REAR_BAY + WALL_T)    # rear outer face
BODY_L = BODY_X1 - BODY_X0
WHEEL_Y0 = HALF_W + WHEEL_GAP                # wheel inner face
TRACK = 2.0 * (WHEEL_Y0 + WHEEL_W / 2.0)
BU03_PCB_TOP = BU03_ANTENNA_Z - BU03_ANT_OVER / 2.0
BU03_PCB_BOT = BU03_PCB_TOP - BU03_L
MAST_X0 = BODY_X0                            # mast plate front face on the rear wall
BU03_X_BACK = MAST_X0 - MAST_PLATE_T - BU03_BACK_GAP   # PCB face towards the mast plate
MAST_DEPTH = BU03_BACK_GAP + BU03_T + 1.0              # rib depth behind the plate (1 mm past the PCB front)
MAST_Z0 = FLOOR_Z0 + 1.0
MAST_Z1 = BU03_PCB_TOP + 3.0
COVER_Z0 = BOARD_Z1 + BOARD_PARTS_H + COVER_GAP
COVER_Z1 = COVER_Z0 + COVER_T
# counterbore depth so that the cover screw ends 0.1 mm short of the insert bottom
COVER_CBORE = COVER_Z1 - (BOARD_Z0 - INSERT_LEN + 0.1 + COVER_SCREW)


def board_to_car(xb, yb):
    """Car controller board coordinates (origin top-left, X right, Y down) to car X, Y.

    The board's left edge (USB-C) faces forward; board Y down maps to car +Y (left).
    """
    return BOARD_FRONT_X - xb, yb - BOARD_W / 2.0


def bu03_to_car(u, v):
    """BU03-Kit board coordinates (u from the left long edge, v down from the antenna edge, seen
    from the component side) to car Y, Z. The component side faces rearward, so u = 0 is at +Y."""
    return BU03_W / 2.0 - u, BU03_PCB_TOP - v


def check():
    """Assertions that keep the parameter set self-consistent."""
    errors = []
    bat_half_x = BAT_ALONG_X / 2.0 + BAT_CLEAR
    inner_boss_edge = AXLE_X - CLAMP_SCREW_DX - CLAMP_BOSS_D / 2.0
    if inner_boss_edge < bat_half_x + 1.6 + 0.3:
        errors.append("wheelbase too short: motor clamp bosses enter the battery bay")
    if BAT_ALONG_Y / 2.0 + BAT_CLEAR > HALF_W - WALL_T:
        errors.append("battery wider than the body interior")
    if GROUND_CLEAR < 10.0:
        errors.append("ground clearance below 10 mm")
    if WHEEL_D / 2.0 + 0.5 > AXLE_X:
        errors.append("front and rear wheels overlap")
    if SHAFT_LEN - SKIN_T - WHEEL_GAP < 6.0:
        errors.append("less than 6 mm of shaft engages the wheel hub")
    if BOARD_FRONT_X > BODY_X1 - WALL_T or BOARD_FRONT_X - BOARD_L < BODY_X0 + WALL_T:
        errors.append("board overhangs the deck")
    for u, v in BU03_HOLES:
        gap = min(abs(u - r) for r in BU03_ROWS_U) - BU03_HEADER_W / 2.0 - BU03_STANDOFF_D / 2.0
        if gap < 0.5:
            errors.append("BU03 standoff closer than 0.5 mm to a header row")
    if BU03_BACK_GAP < BU03_PLUG_DEPTH:
        errors.append("BU03 back gap shorter than the Dupont plugs")
    return errors


if __name__ == "__main__":
    for name in ("BODY_L", "BODY_W", "BODY_X0", "BODY_X1", "TRACK", "BODY_Z1", "DECK_Z0", "DECK_Z1",
                 "BOARD_Z0", "BOARD_Z1", "CLAMP_TOP", "BU03_PCB_BOT", "BU03_PCB_TOP", "MAST_Z1",
                 "MAST_DEPTH", "HALF_W"):
        print(f"{name:14s} {globals()[name]:8.2f}")
    print("checks:", check() or "ok")
