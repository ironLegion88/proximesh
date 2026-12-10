# UWB kit boxes and printed stands

Enclosures and stands for the fixed UWB boards of the demo (issue #52): three Qorvo DWM3001CDK anchors
(A1, A2, A3) with the antenna 500 mm above the floor, and the Ai-Thinker BU03-Kit lane reference at 160 mm.
Each box holds one UWB board and one HW-465A UPS with a single 18650, with a power switch in the UPS's 5 V
output, and sits on a fully printed stand (no pipes, dowels or tripods).

Status: designed and checked in CAD at the default parameters (`out/checks.txt`: interference, RF keep-out,
plug access, joint fits, build volume). Nothing has been printed or fitted yet. Every dimension marked
MEASURE in [`params.py`](params.py) is an unmeasured starting value; the [measurement table](#measurement-table)
lists them. The boards and the UPS are modelled as simple blocks, so a passing check means "clear in CAD at
these numbers", not a fit test.

## Parts and quantities

All STL files in `out/stl/` are already in their print pose (no rotation needed, no supports). Times and
masses come from slicing each STL with the OrcaSlicer command line (see [Print settings](#print-settings)).

| Part | STL | Qty | Print pose | Time (one) | Mass (one) |
|---|---|---|---|---|---|
| Tray, DWM3001CDK, flick (toggle) switch (default) | `tray_dwm_toggle.stl` | 3 | back wall down | 1 h 34 min | 38.4 g |
| Tray, BU03-Kit, flick (toggle) switch (default) | `tray_bu03_toggle.stl` | 1 | back wall down | 1 h 37 min | 39.7 g |
| Tray variants for a snap-in rocker switch | `tray_dwm_rocker.stl`, `tray_bu03_rocker.stl` | instead of the above | back wall down | 1 h 33 min, 1 h 36 min | 38.0 g, 39.4 g |
| Lid A1 / A2 / A3 (engraved label) | `lid_dwm_A1.stl` ... `lid_dwm_A3.stl` | 1 each | outer face down | 27 min | 15.7 g |
| Lid LANE | `lid_bu03_LANE.stl` | 1 | outer face down | 27 min | 14.9 g |
| Clamp tab (holds the DWM3001CDK PCB edge) | `clamp_tab.stl` | 4 per DWM box, 12 | flat | 1 min | 0.1 g |
| Stand base (legs, ballast cup, socket) | `stand_base.stl` | 4 | legs down | 1 h 06 min | 31.5 g |
| Mast segment, anchors | `mast_segment_anchor.stl` | 2 per anchor, 6 | socket down | 3 h 09 min alone | 25.3 g |
| Stand head, anchors (plate, spigot) | `stand_head_anchor.stl` | 3 | plate down | 33 min | 7.1 g |
| Stand head, lane (plate, 31.8 mm neck, spigot) | `stand_head_lane.stl` | 1 | plate down | 1 h 01 min | 11.6 g |

### Print plan

Thin, tall parts (mast segments, heads) are held back by the 12 s minimum layer time when printed alone, so
print them together. Suggested plates in the order that gets the boxes running first:

| # | Plate | Contents | Time | Mass |
|---|---|---|---|---|
| 1 | `plate_trays_dwm_x2` | 2 DWM trays | 3 h 07 min | 76.1 g |
| 2 | `plate_trays_dwm_bu03` | 1 DWM tray, 1 BU03 tray | 3 h 11 min | 77.5 g |
| 3 | `plate_lids_A1_A2` | lids A1, A2 | 55 min | 31.4 g |
| 4 | `plate_lids_A3_LANE` | lids A3, LANE | 54 min | 30.7 g |
| 5 | `plate_heads_and_tabs` | 3 anchor heads, lane head, 12 clamp tabs | 1 h 34 min | 34.4 g |
| 6 | single parts | lane stand base (lane station complete after this) | 1 h 06 min | 31.5 g |
| 7 | `plate_mast_segments_x6` | 6 mast segments with brim (overnight) | 6 h 30 min | 151.8 g |
| 8 | single parts | 3 anchor stand bases, one at a time | 3 x 1 h 06 min | 3 x 31.5 g |

The plates were sliced as laid out by `slice_estimate.py` (OrcaSlicer arranges them); place the parts the same
way in the slicer, with the print-pose orientation from the STL.

Total for the full set (3 anchors + lane): about 20.6 h and 528 g of PETG. Most of the time is spent at the
stock profile's 9 mm3/s flow limit; with a filament profile validated at 15 mm3/s the same plates slice to
about 17.2 h (`out/print_estimates_flow15.csv`). If a stand is not ready in time, the box has a flat bottom and
can stand on a table or shelf with the head plate removed.

## Print settings

eSUN PETG+ (white) on the Creality K1C, stock 0.4 mm nozzle:

- OrcaSlicer system profiles: printer "Creality K1C 0.4 nozzle", process "0.24mm Draft @Creality K1C",
  filament "Creality Generic PETG @K1-all" (250 C nozzle, 70 C bed, 9 mm3/s max flow, 12 s minimum layer time).
- Changes to the process: wall loops 2, sparse infill 15 % crosshatch, supports off, no brim except on the mast
  segments (outer brim 5 mm: they stand on a 1.26 mm square rim). Filament density 1.27 g/cm3 for the masses.
- Walls are 1.26 mm (3 lines) and the back wall 1.2 mm (5 layers), so they print solid.
- Bridges: only the tops of the wall cut-outs (switch, USB slots), all under 30 mm. No overhang steeper than
  45 degrees: the mast and the lane head close their bores with a 45 degree roof.
- Textured PEI, or glue stick on smooth PEI (PETG can bond too well to smooth PEI).
- Estimates: `python slice_estimate.py <path to orca-slicer.exe>` slices every STL and the plates above
  (OrcaSlicer command line; it reports version 01.10.01.50) and writes `out/print_estimates.csv`. The CLI does not resolve profile inheritance,
  so the script merges each system profile's chain into one file first.

## Hardware

| Item | Per anchor box | Lane box | Per anchor stand | Lane stand | Total (3 + 1) |
|---|---|---|---|---|---|
| M3 x 4 brass insert (4 lid ears, 2 mount pads) | 6 | 6 | | | 24 |
| M3 x 8 socket head (lid) | 4 | 4 | | | 16 |
| M3 x 10 socket head (box to stand head) | 2 | 2 | | | 8 |
| M2 x 8 socket head, self-tapping (anchor box: clamp tabs into the posts; lane box: through the BU03-Kit's mounting holes into the standoffs) | 4 | 2 | | | 14 |
| M4 x 6 brass insert (in each spigot) | | | 6 | 2 | 20 |
| M4 x 10 (or x 12) socket head + M4 washer (joints) | | | 6 | 2 | 20 |
| Switch: flick toggle with a 6 mm threaded collar (6.3 hole; the default) or snap-in rocker (cut-out 13 x 19.2) | 1 | 1 | | | 4 |
| HW-465A UPS + one 18650 cell | 1 | 1 | | | 4 |
| Female Dupont jumper (cut, one end soldered), about 15 cm | 2 | 2 | | | 8 |
| 1N5819 Schottky diode (or a 1N4740A to 1N4756A Zener, see step 3), inline in the 5 V lead, with heat-shrink over it | 1 | 1 | | | 4 |
| Ballast, e.g. 400 g of coins or nuts in a bag | | | 1 | 1 | 4 |

## Assembly

| Anchor box (DWM3001CDK), exploded | Lane box (BU03-Kit), exploded |
|---|---|
| ![Anchor box exploded](out/preview/kit_box_dwm_exploded.png) | ![Lane box exploded](out/preview/kit_box_bu03_exploded.png) |

Whole stations: [`anchor_A1_exploded.png`](out/preview/anchor_A1_exploded.png) and
[`lane_LANE_exploded.png`](out/preview/lane_LANE_exploded.png); assembled: `anchor_A1_assembly.png`, `lane_LANE_assembly.png`.

1. Remove brims. Press the heat-set inserts with the soldering iron (about 230 C for PETG, straight, let
   them cool before loading): four M3 x 4 into the tray's lid ears (from the open front), two M3 x 4 into the
   tray's bottom from below (they sit in the pads inside the bottom wall), two M4 x 6 into each spigot (segments and heads).
2. Switch: fit the toggle (default) through its hole in the side wall under the UWB board and tighten its nut outside, or snap the rocker into its cut-out from outside.
3. Power wiring (HW-465A 5 V output through the switch):
   - HW-465A OUT+ to one switch terminal (toggle: the middle lug and one outer lug); the other switch terminal
     to a 1N5819 diode, band (cathode) away from the switch, and the diode's band end to a female Dupont lead
     for 5 V. Slide heat-shrink over the diode and both joints. HW-465A OUT- (GND) to a second female Dupont
     lead.
   - The diode stops the UWB board's USB from feeding back into the switch and the HW-465A. A 1N5819 drops
     about 0.3 V (about 4.7 V at the board). Without a 1N5819, fit a 1N4740A to 1N4756A Zener the same way
     round: used forward it is a plain silicon diode, about 0.9 V drop (about 4.1 V at the board). Not 1N4728A
     to 1N4734A: they break down at 3.3 to 5.6 V and would let USB power through backwards.
   - DWM3001CDK: the boards have no header fitted. Solder the 5 V lead into J10 pin 2 and the GND lead into J10
     pin 6, or solder a 3-pin header onto pins 2, 4 and 6 and push the Dupont leads onto pins 2 and 6 (J10 follows
     pins 1 to 26 of the Raspberry Pi header: pins 2, 4 and 6 are 5 V, 5 V and GND along one row, pin 1 is the
     square pad next to pin 2). The box has room for either.
   - BU03-Kit: the leads go onto the header pins on the back of the board, both in the left row (seen from the
     component side, antenna up): 5 V onto 5V, the last pin at the USB-C end; GND onto GND, the fifth pin from
     that end. Push them on before the board goes into the box (step 6).
   - Before plugging the leads onto the board, switch on and check about 4.7 V (1N5819) or 4.1 V (1N47xx)
     with the right polarity on a meter at the Dupont end.
   - First run on the box's power: check that the board starts and ranges. If it resets or does not start,
     replace the diode with a wire and switch the box off before plugging in USB.
   - Reflashing over USB: the diode keeps USB power out of the HW-465A, so the box may stay switched on.
4. Fit the 18650 in one holder (polarity as marked on the holder); the second holder stays empty.
5. Seat the HW-465A on its four corner pads (left column; the DWM box is mirrored, so there it is the right
   column), holders facing you and the USB-C end up, so the port lines up with the cut-out in the top wall.
6. Seat the UWB board, antenna up, components facing you:
   - DWM3001CDK: on its four corner pads (the left column of the mirrored box), J9 and J20 at the slot in the
     side wall. Fit the four clamp tabs with M2 x 8 screws, snug.
   - BU03-Kit: leads already on the back pins (step 3), let them hang down behind the board. Set the board
     between the fences onto its two standoffs and the pad at the antenna end, USB-C ports over the two slots in
     the bottom wall, and fit two M2 x 8 from the front through its mounting holes into the standoffs. Snug only:
     they self-tap into PETG.
7. Route the leads under the UWB board (DWM3001CDK: plug them on now). Close the lid (lip inside the tray), four
   M3 x 8. The lid holds the UPS: it sits 1 mm above the holders.
8. Bolt the stand head to the box: plate against the flat bottom, two M3 x 10 up through the plate into the
   bottom inserts. Do this before the head goes onto the mast.
9. Stand: base on the floor. Push the first segment's spigot into the base socket, turn it until both socket
   holes show an insert, and fit two M4 x 10 with washers. Same for the second segment and then the head with
   the box. The lane stand has no segment: its head goes straight into the base.
10. Put the ballast bag into the cup around the pedestal (after the base joint screws, which sit inside the
    cup). Measure the antenna height for the survey (floor to the centre of the antenna overhang).
11. Charging: USB-C into the top of the box. The 18650 charges through the HW-465A.

## Layout and design notes

- Box frame: x right and z up seen from the front (lid), y towards the back. HW-465A on the left with its
  USB-C end up; UWB board on the right, antenna up, 3 mm of air and the 1.26 mm top wall above it.
- Box size (outside, incl. lid and screw ears, W x D x H): DWM 115.2 x 38.0 x 97.3 mm, BU03 107.8 x 38.0 x 99.7 mm.
  The height follows the HW-465A length (88.8 mm) with its USB-C end up; the BU03 box is 2.4 mm taller so the
  switch still fits under the 64.5 mm board (the HW-465A moves up with the top wall). Every print-plan plate fits
  the 220 x 220 mm bed (widest plate: two trays stacked, about 115 x 198 mm).
- RF: nothing metallic, no battery and no PCB copper within 15 mm of the antenna block sideways, forwards or
  above it (`RF_KEEPOUT`; checked against the UPS, the cell, the switch, every insert and screw).
- DWM3001CDK (`hold="clamps"`): held by its edges, not by its mounting holes (whose positions are unmeasured):
  corner pads, L-shaped corner fences 0.5 mm outside the outline, and clamp tabs that overlap the PCB edge by
  2.5 mm.
- BU03-Kit (`hold="standoffs"`): its corners and side edges carry the header rows and the USB-C shell tabs, so it
  has no corner pads or clamp tabs. Two 5.5 mm standoffs rise 22 mm from the back wall to the PCB under its
  mounting holes (measured: 15.2 mm from the USB edge, 5.9 mm in from each long edge), 0.61 mm clear of the header
  rows, with an M2 pilot for an M2 x 8 from the front; a pad behind the antenna end (between the rows, at the
  standoff height) stops the board tipping back. L fences outside the outline locate it at the top corners and
  along the long edges, none along the USB edge. The 22 mm behind the board is the Dupont keep-out: the header
  plastic, the pins and the housings on any back pin are modelled and checked against the printed parts.
- The HW-465A has no screws. It sits on four 5 mm corner pads on the back wall, with L fences 0.5 mm outside its
  outline at each corner that stop it sliding sideways or along its length (USB-C plug in or out). The lid's
  inner face is 1 mm above the 18650 holders, so once the lid is on, the board cannot leave the pads.
- The lid is 0.44 mm thin over the UWB board's LEDs (`led_window`), so they show through the white PETG.
- The lid screws go into ears outside the side walls, so no screw boss takes room inside the box.
- Windows in the back wall behind both boards: air for the UPS while charging and less to print.
- The space under the UWB board takes the switch, the leads and, on the BU03 box, the USB-C plug paths down
  through two slots in the bottom wall (one per port). There the switch sits behind the plug paths, nearer the
  back wall, and the stand head is shifted left so the plug paths stay clear.
- DWM3001CDK USB: one slot in the side wall covers both micro-USB ports (J9 J-Link for reflashing, J20). They are
  on the left edge seen with the antenna up and the components towards you (`DWM["usb_edge"] = "left"`, positions
  measured by caliper), so the whole box is mirrored: UWB board on the left, HW-465A on the right. If the ports
  turn out to be on the right edge, set `"right"`.
- Stand: base with four legs along the build-plate diagonals (tipping edges 102 mm from the mast axis) and a
  90 mm ballast cup; 20 mm square mast segments (1.26 mm walls); a head with the box plate. Every joint is a
  square spigot pointing down into the socket below, locked by two M4 screws into inserts on the +x and -y
  faces at different heights, which pulls the spigot into one corner: no play, no rotation.
- Heights (`layout.stand_stack`): the antenna centre is the reference. Anchors: two segments of 187.1 mm body
  (217.1 mm printed with the spigot) put it at 500.0 mm (box bottom 411.4 mm). Lane: no segment, a 31.8 mm
  head neck puts it at 160.0 mm (box bottom 69.0 mm). Changing
  `ANCHOR_ANTENNA_HEIGHT` or `LANE_ANTENNA_HEIGHT` recomputes segment count and length (max 245 mm printed).

### Stability (rough, static)

From `out/checks.txt` (slicer masses for the printed parts, `MASS` estimates for the electronics, level floor,
rigid stand):

| Station | Ballast | Total mass | Centre of mass height | Tips at a tilt of | Sideways push at the antenna to tip |
|---|---|---|---|---|---|
| Anchor, antenna at 500 mm | none | 252 g | 344 mm | 16 deg | 0.50 N (51 gf) |
| Anchor, antenna at 500 mm | 400 g in the cup | 652 g | 140 mm | 36 deg | 1.30 N (133 gf) |
| Lane, antenna at 160 mm | none | 202 g | 95 mm | 45 deg | 1.17 N (119 gf) |
| Lane, antenna at 160 mm | 400 g in the cup | 602 g | 39 mm | 69 deg | 3.67 N (374 gf) |

The tipping edges are the lines between neighbouring leg tips, 102 mm from the mast axis. An unballasted anchor
falls over from a light brush of a cable or a sleeve.

Use the ballast on the anchors. A strip of tape over each leg tip adds a lot of margin on a smooth floor.

## Measurement table

Measure with calipers; change the value in `params.py` and run `python build_all.py`.

| Parameter | What to measure and how | Default | What it affects |
|---|---|---|---|
| `UPS["l"]`, `UPS["w"]`, `UPS["t"]` | HW-465A PCB length (along the cells), width and thickness | 88.8, 42.0, 1.6 (caliper) | UPS fences and pads, box width and height |
| `UPS["front_h"]` | Top of the holders (cell fitted) above the PCB's component face | 22.0 (measured) | Box depth; the lid sits 1 mm above it |
| `UPS["back_h"]` | Tallest part under the PCB (capacitors, pin ends) | 10.0 (8.0 measured, 10.0 allowed for other boards) | Corner pad height (11), box depth |
| `UPS["holder_l"]`, `holder_w`, `holder_gap_at_usb_end` | Holder footprint and the PCB length left free at the USB-C end | 78.5 (from the measured ends), 42 (photo), 6.3 (caliper; 4.0 at the other end) | Component model only |
| `UPS["usbc_u"]` | USB-C centre from the PCB's left edge, holders facing you, USB-C end up | 21.0 (caliper: centred on the width) | Charging cut-out in the top wall |
| `UPS["usbc_side"]` | Is the USB-C on the holder side ("front") or the capacitor side ("back")? | back (measured) | Cut-out depth position |
| `DWM["w"]`, `DWM["h"]` | PCB outline; `w` is the edge the antenna overhangs (swap if the overhang is on the 55 mm edge) | 43, 55 (caliper; the overhang is on the 43 mm edge) | Fences, clamp posts, box width |
| `DWM["ant_w"]`, `ant_u`, `ant_len`, `ant_t` | Width and left offset of the module part beyond the PCB edge, overhang length, thickness | 20, 4.5 from the USB edge, 9, 3 (measured) | RF keep-out, top clearance |
| `DWM["back_clear"]` | Tallest thing on the back of the PCB (solder joints; no header is fitted) | 5 (measured) | Corner pad height |
| `DWM["front_clear"]` | Room on the front for the power leads on J10 pins 2 and 6 (soldered in, or Dupont housings on a 3-pin header) and their bend | 22 | Box depth (checked) |
| `DWM["usb_edge"]`, `usb_pos`, `usb_y` | Edge carrying J9 and J20 (seen from the component side, antenna up), each port's centre from the antenna edge, port centre above the PCB | left, (30, 41), 1.5 (caliper); cable housing 12 x 8 (`MICROUSB_OVERMOLD`) | Side-wall slot, 25 x 10 over both ports (the box is mirrored for `left`) |
| `DWM["clamp_v"]` | Two spots on each side edge (distance from the antenna edge) with no parts within 2.5 mm of the edge | (10, 51.5) (checked clear) | Clamp posts and tabs |
| `DWM["led_window"]` | LED area from the PCB's top-left corner: u, v, width, height | (27, 18, 8, 15): the LED group at (28.5, 19.5), 5 wide and 12 high (caliper), plus 1.5 per side | Light window in the lid |
| `BU03["w"]`, `h`, `t` | BU03-Kit PCB outline (`w` is the antenna edge) and thickness | 35.56 x 64.5 x 1.6 (caliper) | Fences, standoffs, box height |
| `BU03["ant_w"]`, `ant_len`, `ant_t` | Module overhang beyond the antenna edge (centred) | 13, 9, 3 (measured) | RF keep-out, top clearance |
| `BU03["holes"]` | Mounting-hole centres (u, v) from the PCB's top-left corner | (5.9, 49.3), (29.66, 49.3) (caliper: 15.2 from the USB edge, 5.9 in from each long edge); M2.5 holes, M2 screws | Standoffs and their screws |
| `BU03["header_u"]`, `header_v` | Soldered 2 x 20 header (2.54 pitch): row centres, first and last pin from the antenna edge | rows at 1.27 and 34.29 (33.02 apart), pins 3.47 to 51.73 (spec: first pin 3.47 from the antenna edge, 48.26 to the last) | Header and Dupont stand-ins, standoff clearance (0.61) |
| `BU03["header_back"]`, `pins_back`, `pins_front`, `dupont_back` | Header plastic on the back, pins behind the back face, pin ends and solder on the front, Dupont housing (16.5 on the plastic) plus the wire bend | 2.5, 8.5, 2.5, 22 | `back_clear` (22), checks |
| `BU03["front_clear"]` | Tallest part on the front (jumper caps on the BT0/BT1 header: about 9; not in the spec) plus 2 mm air; nothing plugs in on the front | 11 | Box depth (checked) |
| `BU03["usb_pos"]`, `usb_pos_tol`, `usb_proud`, `usb_y` | Type-C centres along the bottom edge from the left edge (TTL, USB), scaled from the spec drawing (good to about 1 mm, so each slot is `usb_pos_tol` wider per side); how far they stand proud of the edge (0.3 in the drawing, 0.7 in photos); port centre above the PCB (top-mount receptacle) | (6.0, 29.8), 1.0, 0.7, 1.65 | Bottom-wall slots, stand-head offset |
| `BU03["usb_tabs"]` | USB-C shell tabs on the back: reach from the USB edge, height | 4, 1 | Checks (no corner pads there) |
| `BU03["support_pad"]` | Free strip on the back at the antenna end, between the header rows: u, v, width, height | (6, 0, 23.5, 2.5) | Pad behind the antenna end |
| `BU03["led_window"]` | Both groups of three LEDs beside the module: u, v, width, height. Spec drawing, scaled: u 4.4 to 8.6 and 26.9 to 31.2, v 0.7 to 3.3, plus 1.5 per side | (2.9, -0.8, 29.8, 5.6) | Light window in the lid |
| `SWITCH["rocker_cut"]`, `rocker_depth` | Rocker panel cut-out (along the box depth, along the height) and body depth behind the panel incl. soldered lugs | 13 x 19.2, 24 | Side-wall cut-out |
| `SWITCH["toggle_hole_d"]`, `toggle_body` | Toggle bushing diameter; body size behind the panel | 6.3 (6.0 collar measured); 8 x 13.5 x 22 (measured) | Side-wall hole (default switch) |
| `M3_INSERT_HOLE_D`, `M4_INSERT_HOLE_D` | The insert's knurl diameter minus 0.5 (knurl measured: M3 4.3, M4 5.1) | 3.8, 4.6 | Insert holes |
| `MASS[...]` | Weigh the boards, the UPS and the cell | see file | Stability estimate only |

Unmeasured but not in the table: `FIT` (0.25 per side) and `PCB_CLEAR` (0.5) are usual PETG values on a
tuned K1C; if the first joint is tight, sand the spigot rather than reprinting.

## Risks before printing

- The HW-465A outline (88.8 x 42.0 x 1.6) and its component heights (22.0 above the PCB, 8.0 below it with 10.0 allowed) are measured by caliper;
  they decide whether the UPS seats and whether the lid closes. Test-fit the first tray before printing the rest.
- The DWM3001CDK antenna overhang starts 4.5 mm from the USB edge (measured). The corner fence on that side of
  the antenna edge is cut short to clear it.
- BU03-Kit: the outline and the mounting holes are measured by caliper and the header rows follow the Ai-Thinker
  spec. The USB-C port positions and the LED window are scaled from the spec's outline drawing, whose holes land
  within 0.7 mm of the caliper values, so the slots and the window carry 1.0 and 1.5 mm extra per side. The port
  height above the PCB (`usb_y`) is the usual top-mount receptacle; check that the plugs pass the bottom-wall slots. The standoffs clear the
  header rows by only 0.61 mm: a hole further out than measured puts a standoff against the header plastic. The
  screw heads (3.8 mm) leave about 0.8 mm to the regulator pad nearest one of the holes (about 2.7 mm from its
  centre, photo estimate).
- The DWM3001CDK side edges are checked clear at `clamp_v`; its corner pads (and the HW-465A's) assume free
  corners on the back of the board.
- Stability without ballast is low on the anchors (see above).
- The mast segments are tall and thin: use the brim and check first-layer adhesion.
- The two joint screws only line up in one of the four ways a square spigot fits; turn the part until both
  inserts show through the socket holes.

## Files

| Path | Content |
|---|---|
| `params.py` | Every dimension; MEASURE marks the unmeasured ones |
| `layout.py` | Derived box layout, component blocks, stand height stack |
| `tray.py`, `lid.py`, `clamp_tab.py` | Kit box parts |
| `joint.py`, `stand_base.py`, `mast_segment.py`, `stand_head.py` | Stand parts |
| `assembly.py`, `checks.py`, `render.py` | Assemblies, design checks, preview images |
| `build_all.py` | Rebuilds everything into `out/` |
| `slice_estimate.py` | Print-time and mass estimates with OrcaSlicer |
| `out/stl/` | Print-ready STL per part and variant (print pose) |
| `out/step/` | STEP per part (use pose) |
| `out/assembly/` | STEP assemblies: kit boxes with contents, anchor and lane stands with boxes |
| `out/preview/` | PNG previews (shaded; previews only) |
| `out/checks.txt` | Check results, box sizes, height stack, stability |
| `out/print_estimates*.csv` | Slicer estimates per part and per plate |

Rebuild: `python build_all.py` (Python 3.13, build123d 0.14, matplotlib for the previews; about a minute),
then `python slice_estimate.py <path to orca-slicer.exe>` for new estimates.
