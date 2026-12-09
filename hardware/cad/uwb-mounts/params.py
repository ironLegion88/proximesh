"""Parameters for the fixed UWB kit boxes and their printed stands. Units: mm, grams.

Every value marked MEASURE is a starting value that has not been measured on the real part. Check it with
calipers before printing (README, measurement table), change it here and run `build_all.py`.

Board coordinates follow the shared inputs: origin at the top-left corner of the PCB seen from the component
side, u to the right, v down, with the antenna edge at the top (v = 0). In the box the board stands vertical
with its antenna up.

Box frame (assembly): x to the right, y from the back wall towards the lid, z up. The interior starts at
(0, 0, 0); the walls lie outside it.
"""

# --- Printer and material ----------------------------------------------------------------------------------
BED_X = 220.0  # Creality K1C build plate
BED_Y = 220.0
BED_Z = 250.0
PRINT_MARGIN = 5.0  # kept free at the plate edge and under the gantry when sizing parts
PETG_DENSITY = 1.27  # g/cm3, eSUN PETG+

# --- General fits (0.4 mm nozzle, PETG) ---------------------------------------------------------------------
FIT = 0.25  # sliding clearance per side (spigot in socket, key in recess)
PCB_CLEAR = 0.5  # clearance around a PCB outline inside its fence

# --- Fasteners and inserts ----------------------------------------------------------------------------------
M2_PILOT_D = 1.7  # M2 screw self-taps into PETG
M2_CLEAR_D = 2.4
M3_CLEAR_D = 3.4
M3_HEAD_D = 5.5  # socket head
M3_INSERT_HOLE_D = 3.8  # hole for the M3 brass inserts on hand: 4.3 mm knurl diameter (measured) minus 0.5
M3_INSERT_L = 4.0
M3_INSERT_HOLE_DEPTH = 5.5  # mount pads: M3 x 10 through the 5 mm head plate ends 5.0 into the box
EAR_HOLE_DEPTH = 10.0  # lid ears: M3 x 8 (or x 10) through the 1.2 mm lid
M4_CLEAR_D = 4.5
M4_HEAD_D = 7.0
M4_INSERT_HOLE_D = 4.6  # hole for the M4 brass inserts on hand: 5.1 mm knurl diameter (measured) minus 0.5
M4_INSERT_L = 6.0
M4_INSERT_HOLE_DEPTH = 11.0  # takes M4 x 10 or x 12 through the 1.26 mm socket wall
INSERT_OD_M3 = 4.3  # brass insert outer diameter (measured), used only for the RF metal check
INSERT_OD_M4 = 5.1  # measured

# --- Box walls -----------------------------------------------------------------------------------------------
WALL = 1.26  # side walls: 3 extrusion lines, prints solid
BACK_WALL = 1.2  # back wall (printed on the build plate): 5 layers of 0.24
TOP_WALL = 1.26  # wall over the antenna: plain PETG, no metal or copper
LID_T = 1.2  # 5 layers; the lip and four screws keep it flat
LID_LIP_W = 1.2  # locating lip inside the tray opening
LID_LIP_H = 3.0
EAR_R = 4.2  # lid screw columns outside the left and right walls
EAR_OFFSET = 3.4  # column axis distance outside the inner wall plane
EAR_Z_MARGIN = 6.0  # column axis distance from the inner top/bottom planes
LID_SCREW = "M3 x 8 socket head"
EAR_INSERT = "M3 x 4 brass insert"
LIGHT_WINDOW_SKIN = 0.44  # lid thickness left over the LEDs (2 layers; white PETG passes the light)
LABEL_DEPTH = 0.44
LABEL_HEIGHT = 11.0  # cap height of the engraved label
LABEL_FONT = "Arial"

BACK_WINDOW_MARGIN = 6.0  # back-wall windows behind each PCB, this far inside its outline (air for the UPS)
BACK_WINDOW_RIB = 6.0

# --- Board retention -----------------------------------------------------------------------------------------
CORNER_PAD = 5.0  # square support pad under each PCB corner (corners carry the mounting holes, so no parts)
FENCE_T = 1.5  # L-shaped corner fence just outside the PCB outline
FENCE_LEN = 5.0
FENCE_ABOVE_PCB = 1.2  # fence height above the PCB component face
CLAMP_POST_D = 5.0  # post beside a PCB edge, M2 screw self-taps into it
CLAMP_TAB_T = 2.0  # printed tab, M2 x 8 screw
CLAMP_TAB_W = 7.0
CLAMP_OVERLAP = 2.5  # tab overlap onto the PCB edge: keep parts out of this strip at the tab positions
CLAMP_SCREW = "M2 x 8 socket head"
# Boards with hold="standoffs": columns from the back wall to the PCB back face under the mounting holes
STANDOFF_D = 5.5
STANDOFF_MARGIN = 0.5  # least gap from a standoff to the header plastic and the Dupont keep-out
STANDOFF_SCREW = "M2 x 8 socket head"  # from the front through the PCB hole, self-taps into the pilot
STANDOFF_SCREW_L = 8.0
M2_HEAD_D = 3.8  # socket head on the PCB component face
M2_HEAD_H = 2.0

# --- HW-465A UPS (one 18650 fitted, second holder empty) ----------------------------------------------------
UPS = dict(
    l=88.8,  # measured (caliper): PCB length (along the cells)
    w=42.0,  # measured (caliper): PCB width
    t=1.6,  # measured (caliper)
    front_h=22.0,  # measured: holder/cell top above the PCB component face
    holder_l=78.5,  # from the measured bare PCB at each end (6.3 + 78.5 + 4.0 = 88.8)
    holder_w=42.0,  # MEASURE: width of both holders together
    holder_gap_at_usb_end=6.3,  # measured (caliper): PCB length left free by the holders at the USB-C end (4.0 at the other end)
    back_h=10.0,  # tallest part under the PCB (capacitors): 8.0 measured, 10.0 allowed for other boards
    back_inset=4.0,  # assumed free strip at the PCB edges under the board (unused by the model; holes are 3.4 / 3.5 mm in, inside the 5 mm corner pads)
    usbc_u=21.0,  # measured (caliper): USB-C centre from the PCB left edge (centred on the 42 mm width)
    usbc_side="back",  # measured: on the capacitor side ("front" = same side as the holders)
)
UPS_WALL_GAP = 2.0  # UPS PCB edge to the left wall (room for the lid lip beside the holders)
UPS_LID_GAP = 1.0  # holder top to the lid: the lid captures the UPS
UPS_END_GAP = 0.5  # UPS PCB end to the top wall (the USB-C plug must reach the port)
CELL = dict(d=18.5, l=65.5)

# USB-C plug (charging cable) envelope, used for the cut-out and the access check
USBC_RECEPTACLE = (9.0, 3.3, 7.4)  # width, height, depth
USBC_OVERMOLD = (12.0, 8.0, 28.0)  # width, thickness (measured on the cables in use), length of the moulded body
USB_CUTOUT_MARGIN = 1.0  # cut-out bigger than the overmold by this much per side

# Micro-USB plug envelope (DWM3001CDK J9/J20)
MICROUSB_RECEPTACLE = (7.5, 2.6, 5.7)
MICROUSB_OVERMOLD = (12.0, 8.0, 25.0)  # width, thickness (cable housing in use), length

# --- UWB boards ----------------------------------------------------------------------------------------------
# u/v positions are in board coordinates (top-left origin, antenna edge up, component side towards you).
DWM = dict(
    name="DWM3001CDK",
    w=43.0,  # measured (caliper): the PCB edge that carries the antenna
    h=55.0,
    t=1.6,
    ant_w=20.0,  # measured: width of the module part that overhangs the PCB
    ant_len=9.0,  # measured: antenna overhang beyond the PCB edge
    ant_u=4.5,  # measured (caliper): left end of the overhang from the PCB left edge (the USB edge); None = centred
    ant_t=3.0,  # measured: module thickness at the overhang
    back_clear=5.0,  # measured (caliper): tallest part or solder joint on the back of the PCB (no header is fitted)
    front_clear=22.0,  # room for power leads on J10 pins 2 and 6: soldered in (no header fitted) or Dupont on a 3-pin header
    usb_kind="micro",
    usb_edge="left",  # measured: J9 and J20 are on the left edge seen with the antenna up and components towards you
    usb_pos=(30.0, 41.0),  # measured (caliper): centre of each port along that edge, from the antenna edge (v)
    usb_y=1.5,  # measured (caliper): port centre above the PCB component face
    hold="clamps",  # corner pads, L fences and four clamp tabs on posts beside the side edges
    clamp_v=(10.0, 51.5),  # tab positions along the left and right edges; keep clear of the USB ports (edges checked clear)
    led_window=(27.0, 18.0, 8.0, 15.0),  # u, v, width, height of the light window: LED group at (28.5, 19.5), 5 wide x 12 high (measured), plus 1.5 per side
)
BU03 = dict(
    name="BU03-Kit",
    w=35.56,  # measured (caliper): the antenna edge
    h=64.5,  # measured (caliper)
    t=1.6,  # measured (caliper)
    ant_w=13.0,  # measured
    ant_len=9.0,  # measured
    ant_u=None,  # centred
    ant_t=3.0,  # measured
    back_clear=22.0,  # = dupont_back: Dupont housings on the back header pins plus the wire bend
    front_clear=11.0,  # tallest front part about 9 (jumper caps on the BT0/BT1 header; not in the spec) plus 2 air; nothing plugs in on the front
    usb_kind="c",
    usb_edge="bottom",  # USB edge opposite the antenna
    usb_pos=(6.0, 29.8),  # spec drawing (Figure 4), scaled: TTL and USB Type-C centres along the bottom edge (u); good to about 1 mm
    usb_pos_tol=1.0,  # slots widened by this much per side along the edge for the scaled port centres
    usb_proud=0.7,  # receptacle mouths beyond the PCB edge: 0.3 in the spec drawing, 0.7 in photos; the larger kept
    usb_y=1.65,  # top-mount USB-C receptacle (3.26 shell): centre above the component face
    # Held by two M2 screws from the front through its mounting holes into standoffs, plus a pad at the antenna end
    hold="standoffs",
    holes=((5.9, 49.3), (29.66, 49.3)),  # measured (caliper): 15.2 from the USB edge, 5.9 in from each long edge; M2.5 holes, M2 screws
    support_pad=(6.0, 0.0, 23.5, 2.5),  # u, v, width, height: rest behind the antenna end, between the header rows
    # Soldered 2 x 20 header (2.54 pitch), per the spec: first pin 3.47 from the antenna edge, 48.26 to the last, rows 33.02 apart
    header_u=(1.27, 34.29),
    header_v=(3.47, 3.47 + 19 * 2.54),
    header_pitch=2.54,
    header_back=2.5,  # header plastic on the back
    pins_back=8.5,  # pins beyond the PCB back face
    pins_front=2.5,  # pin ends and solder joints on the front
    dupont_back=22.0,  # keep-out on both full rows: 16.5 housing on the header plastic plus the wire bend
    usb_tabs=(4.0, 1.0),  # USB-C shell tabs on the back: within 4 of the USB edge (taken over the full width), 1 proud
    led_window=(2.9, -0.8, 29.8, 5.6),  # spec drawing, scaled: LED groups at u 4.4-8.6 and 26.9-31.2, v 0.7-3.3, plus 1.5 per side
)
UWB_TOP_AIR = 3.0  # air between the antenna tip and the top wall
UWB_SIDE_MARGIN = 5.5  # PCB side edge to the column edge: room for the clamp posts
RF_KEEPOUT = 15.0  # no battery, metal or copper this close to the antenna (sideways, forwards, up)

# --- Power switch (in series with the HW-465A 5 V output) ---------------------------------------------------
SWITCH_TYPES = ("rocker", "toggle")
SWITCH = dict(
    rocker_cut=(13.0, 19.2),  # MEASURE: panel cut-out (along y, along z) of the snap-in rocker
    rocker_bezel=(15.0, 21.0),
    rocker_depth=24.0,  # MEASURE: body depth behind the panel incl. soldered lugs
    toggle_hole_d=6.3,  # bushing hole of the flick switch: 6.0 collar (measured) plus 0.3
    toggle_body=(8.0, 13.5, 22.0),  # measured (caliper): body (along y, along z, depth behind the panel incl. lugs)
)

# --- Box-to-stand mount ----------------------------------------------------------------------------------------
MOUNT_SCREW_DX = 16.5  # two M3 x 10 screws from below, this far either side of the mast axis (box bottom is flat)
MOUNT_PAD_H = 5.0  # pads inside the bottom wall that hold the M3 x 4 inserts
MOUNT_PAD_W = 10.0

# --- Stand ---------------------------------------------------------------------------------------------------
ANCHOR_ANTENNA_HEIGHT = 500.0  # shared: Qorvo anchors, antenna centre above the floor
LANE_ANTENNA_HEIGHT = 160.0  # shared: same height as the car BU03 antenna

MAST_A = 20.0  # square mast tube, outer (about 2 mm deflection per newton of side push at 0.4 m)
MAST_WALL = 1.26  # 3 extrusion lines
SPIGOT_LEN = 30.0
SPIGOT_CHAMFER = 1.5
JOINT_INSERT_Z = (9.0, 21.0)  # insert depths below the shoulder: on the +x face and on the -y face
JOINT_SCREW = "M4 x 10 socket head + washer"
JOINT_INSERT = "M4 x 6 brass insert"
SEGMENT_MAX_H = BED_Z - PRINT_MARGIN  # tallest printable segment incl. its spigot
MIN_SEGMENT_BODY = 60.0  # shorter remainders go into the head neck instead of an extra segment

BASE_LEG_R = 144.0  # leg tip radius; legs lie on the build plate diagonals
BASE_LEG_W = 6.0
BASE_LEG_H_ROOT = 9.0
BASE_LEG_H_TIP = 4.5
BASE_CUP_D = 90.0  # ballast cup, outer
BASE_CUP_H = 24.0
BASE_CUP_WALL = 1.26
BASE_FLOOR = 0.72  # 3 layers; the legs under it carry the ballast
BASE_SHOULDER_Z = SPIGOT_LEN + 1.0 + 1.2  # pedestal top (socket rim): the first segment or the head sits here

HEAD_PLATE = (41.0, 30.0, 5.0)  # x, y, thickness
HEAD_MIN_NECK = 0.0

# --- Estimated masses for the stability check (grams) ---------------------------------------------------------
MASS = dict(
    cell=47.0,  # 18650
    ups=30.0,  # HW-465A board with holders, MEASURE
    dwm=15.0,  # MEASURE
    bu03=10.0,  # MEASURE
    switch=5.0,
    screws_inserts=12.0,
)
BALLAST_G = 400.0  # e.g. a bag of coins or nuts in the base cup; the README gives the margins without it too
