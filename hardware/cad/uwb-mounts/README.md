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
| Tray, DWM3001CDK, flick (toggle) switch (default) | `tray_dwm_toggle.stl` | 3 | back wall down | 1 h 34 min | 38.5 g |
| Tray, BU03-Kit, flick (toggle) switch (default) | `tray_bu03_toggle.stl` | 1 | back wall down | 1 h 32 min | 37.1 g |
| Tray variants for a snap-in rocker switch | `tray_dwm_rocker.stl`, `tray_bu03_rocker.stl` | instead of the above | back wall down | 1 h 34 min, 1 h 32 min | 38.2 g, 36.8 g |
| Lid A1 / A2 / A3 (engraved label) | `lid_dwm_A1.stl` ... `lid_dwm_A3.stl` | 1 each | outer face down | 27 min | 15.7 g |
| Lid LANE | `lid_bu03_LANE.stl` | 1 | outer face down | 26 min | 14.6 g |
| Clamp tab (holds the UWB PCB edge) | `clamp_tab.stl` | 4 per box, 16 | flat | 1 min | 0.1 g |
| Stand base (legs, ballast cup, socket) | `stand_base.stl` | 4 | legs down | 1 h 06 min | 31.5 g |
| Mast segment, anchors | `mast_segment_anchor.stl` | 2 per anchor, 6 | socket down | 3 h 09 min alone | 25.3 g |
| Stand head, anchors (plate, spigot) | `stand_head_anchor.stl` | 3 | plate down | 33 min | 7.1 g |
| Stand head, lane (plate, 34.0 mm neck, spigot) | `stand_head_lane.stl` | 1 | plate down | 1 h 03 min | 11.9 g |

### Print plan

Thin, tall parts (mast segments, heads) are held back by the 12 s minimum layer time when printed alone, so
print them together. Suggested plates in the order that gets the boxes running first:

| # | Plate | Contents | Time | Mass |
|---|---|---|---|---|
| 1 | `plate_trays_dwm_x2` | 2 DWM trays | 3 h 08 min | 76.5 g |
| 2 | `plate_trays_dwm_bu03` | 1 DWM tray, 1 BU03 tray | 3 h 05 min | 75.0 g |
| 3 | `plate_lids_A1_A2` | lids A1, A2 | 55 min | 31.4 g |
| 4 | `plate_lids_A3_LANE` | lids A3, LANE | 54 min | 30.3 g |
| 5 | `plate_heads_and_tabs` | 3 anchor heads, lane head, 16 clamp tabs | 1 h 38 min | 35.2 g |
| 6 | single parts | lane stand base (lane station complete after this) | 1 h 06 min | 31.5 g |
| 7 | `plate_mast_segments_x6` | 6 mast segments with brim (overnight) | 6 h 31 min | 151.8 g |
| 8 | single parts | 3 anchor stand bases, one at a time | 3 x 1 h 06 min | 3 x 31.5 g |

The plates were sliced as laid out by `slice_estimate.py` (OrcaSlicer arranges them); place the parts the same
way in the slicer, with the print-pose orientation from the STL.

Total for the full set (3 anchors + lane): about 20.6 h and 526 g of PETG. Most of the time is spent at the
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
| M2 x 8 socket head (clamp tabs, self-tapping into the posts) | 4 | 4 | | | 16 |
| M4 x 6 brass insert (in each spigot) | | | 6 | 2 | 20 |
| M4 x 10 (or x 12) socket head + M4 washer (joints) | | | 6 | 2 | 20 |
| Switch: flick toggle with a 6 mm threaded collar (6.3 hole; the default) or snap-in rocker (cut-out 13 x 19.2) | 1 | 1 | | | 4 |
| HW-465A UPS + one 18650 cell | 1 | 1 | | | 4 |
| Female Dupont jumper (cut, one end soldered), about 15 cm | 2 | 2 | | | 8 |
| Ballast, e.g. 400 g of coins or nuts in a bag | | | 1 | 1 | 4 |

## Assembly

1. Remove brims. Press the heat-set inserts with the soldering iron (about 230 C for PETG, straight, let
   them cool before loading): four M3 x 4 into the tray's lid ears (from the open front), two M3 x 4 into the
   tray's bottom from below (they sit in the pads inside the bottom wall), two M4 x 6 into each spigot (segments and heads).
2. Switch: fit the toggle (default) through its hole in the side wall under the UWB board and tighten its nut outside, or snap the rocker into its cut-out from outside.
3. Power wiring (HW-465A 5 V output through the switch):
   - HW-465A OUT+ to one switch terminal (toggle: the middle lug and one outer lug); the other switch terminal
     to a female Dupont lead for 5 V. HW-465A OUT- (GND) to a second female Dupont lead.
   - DWM3001CDK: the boards have no header fitted. Solder the 5 V lead into J10 pin 2 and the GND lead into J10
     pin 6, or solder a 3-pin header onto pins 2, 4 and 6 and push the Dupont leads onto pins 2 and 6 (J10 follows
     pins 1 to 26 of the Raspberry Pi header: pins 2, 4 and 6 are 5 V, 5 V and GND along one row, pin 1 is the
     square pad next to pin 2). The box has room for either.
   - BU03-Kit: 5 V lead onto the kit's 5V pin, GND onto GND.
   - Before plugging the leads onto the board, switch on and check 5 V with the right polarity on a meter.
   - Reflashing over USB: switch the box off first. Whether the board's header 5 V and USB VBUS are joined has
     not been checked, so do not feed both at once.
4. Fit the 18650 in one holder (polarity as marked on the holder); the second holder stays empty.
5. Seat the HW-465A on its four corner pads (left column; the DWM box is mirrored, so there it is the right
   column), holders facing you and the USB-C end up, so the port lines up with the cut-out in the top wall.
6. Seat the UWB board on its four corner pads (right column), antenna up, components facing you, USB ports
   into their slot (DWM: side wall, left in the mirrored box; BU03: bottom wall). Fit the four clamp tabs with M2 x 8 screws, snug.
7. Route the leads under the UWB board and plug them on. Close the lid (lip inside the tray), four M3 x 8.
   The lid holds the UPS: it sits 1 mm above the holders.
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
- Box size (outside, incl. lid and screw ears, W x D x H): DWM 116.2 x 38.0 x 97.3 mm, BU03 108.8 x 38.0 x 97.3 mm.
  The height follows the HW-465A length (88.8 mm) with its USB-C end up. Every print-plan plate fits the 220 x 220 mm bed
  (widest plate: two trays stacked, about 116 x 198 mm).
- RF: nothing metallic, no battery and no PCB copper within 15 mm of the antenna block sideways, forwards or
  above it (`RF_KEEPOUT`; checked against the UPS, the cell, the switch, every insert and screw).
- Boards are held by their edges, not by their mounting holes (whose positions are unmeasured): corner pads,
  L-shaped corner fences 0.5 mm outside the outline, and clamp tabs that overlap the PCB edge by 2.5 mm. The
  lid captures the UPS.
- The lid is 0.44 mm thin over the UWB board's LEDs (`led_window`), so they show through the white PETG.
- The lid screws go into ears outside the side walls, so no screw boss takes room inside the box.
- Windows in the back wall behind both boards: air for the UPS while charging and less to print.
- The space under the UWB board takes the switch, the leads and, on the BU03 box, the USB-C plug path down
  through the bottom wall. The stand head is shifted left on the BU03 box so that plug path stays clear.
- DWM3001CDK USB: one slot in the side wall covers both micro-USB ports (J9 J-Link for reflashing, J20). They are
  on the left edge seen with the antenna up and the components towards you (`DWM["usb_edge"] = "left"`, positions
  scaled from a photo), so the whole box is mirrored: UWB board on the left, HW-465A on the right. If the ports
  turn out to be on the right edge, set `"right"`.
- Stand: base with four legs along the build-plate diagonals (tipping edges 102 mm from the mast axis) and a
  90 mm ballast cup; 20 mm square mast segments (1.26 mm walls); a head with the box plate. Every joint is a
  square spigot pointing down into the socket below, locked by two M4 screws into inserts on the +x and -y
  faces at different heights, which pulls the spigot into one corner: no play, no rotation.
- Heights (`layout.stand_stack`): the antenna centre is the reference. Anchors: two segments of 187.1 mm body
  (217.1 mm printed with the spigot) put it at 500.0 mm (box bottom 411.4 mm). Lane: no segment, a 34.2 mm
  head neck puts it at 160.0 mm (box bottom 71.4 mm). Changing
  `ANCHOR_ANTENNA_HEIGHT` or `LANE_ANTENNA_HEIGHT` recomputes segment count and length (max 245 mm printed).

### Stability (rough, static)

From `out/checks.txt` (slicer masses for the printed parts, `MASS` estimates for the electronics, level floor,
rigid stand):

| Station | Ballast | Total mass | Centre of mass height | Tips at a tilt of | Sideways push at the antenna to tip |
|---|---|---|---|---|---|
| Anchor, antenna at 500 mm | none | 252 g | 344 mm | 16 deg | 0.50 N (51 gf) |
| Anchor, antenna at 500 mm | 400 g in the cup | 652 g | 140 mm | 36 deg | 1.30 N (133 gf) |
| Lane, antenna at 160 mm | none | 199 g | 95 mm | 46 deg | 1.21 N (123 gf) |
| Lane, antenna at 160 mm | 400 g in the cup | 599 g | 39 mm | 69 deg | 3.70 N (378 gf) |

The tipping edges are the lines between neighbouring leg tips, 102 mm from the mast axis. An unballasted anchor
falls over from a light brush of a cable or a sleeve.

Use the ballast on the anchors. A strip of tape over each leg tip adds a lot of margin on a smooth floor.

## Measurement table

Measure with calipers; change the value in `params.py` and run `python build_all.py`.

| Parameter | What to measure and how | Default | What it affects |
|---|---|---|---|
| `UPS["l"]`, `UPS["w"]` | HW-465A PCB length (along the cells) and width, across the board edges | 88.8, 43.0 (caliper) | UPS fences and pads, box width and height |
| `UPS["front_h"]` | Top of the holders (cell fitted) above the PCB's component face | 22.0 (measured) | Box depth; the lid sits 1 mm above it |
| `UPS["back_h"]` | Tallest part under the PCB (capacitors, pin ends) | 10.0 (8.0 measured, 10.0 allowed for other boards) | Corner pad height (11), box depth |
| `UPS["holder_l"]`, `holder_w`, `holder_gap_at_usb_end` | Holder footprint and the PCB length left free at the USB-C end | 77, 42, 7 (photo) | Component model only |
| `UPS["usbc_u"]` | USB-C centre from the PCB's left edge, holders facing you, USB-C end up | 21.5 (photo) | Charging cut-out in the top wall |
| `UPS["usbc_side"]` | Is the USB-C on the holder side ("front") or the capacitor side ("back")? | front | Cut-out depth position |
| `DWM["w"]`, `DWM["h"]` | PCB outline; `w` is the edge the antenna overhangs (swap if the overhang is on the 55 mm edge) | 43, 55 | Fences, clamp posts, box width |
| `DWM["ant_w"]`, `ant_u`, `ant_len`, `ant_t` | Width and left offset of the module part beyond the PCB edge, overhang length, thickness | 20, 4 from the USB edge, 9, 3 (width, length and thickness measured; the offset is scaled from a photo) | RF keep-out, top clearance |
| `DWM["back_clear"]` | Tallest thing on the back of the PCB (solder joints; no header is fitted) | 5 | Corner pad height |
| `DWM["front_clear"]` | Room on the front for the power leads on J10 pins 2 and 6 (soldered in, or Dupont housings on a 3-pin header) and their bend | 22 | Box depth (checked) |
| `DWM["usb_edge"]`, `usb_pos`, `usb_y` | Edge carrying J9 and J20 (seen from the component side, antenna up), each port's centre from the antenna edge, port centre above the PCB | left, (31, 42), 1.5 (photo, scaled; confirm with calipers) | Side-wall slot (the box is mirrored for `left`) |
| `DWM["clamp_v"]` | Two spots on each side edge (distance from the antenna edge) with no parts within 2.5 mm of the edge | (10, 51.5) | Clamp posts and tabs |
| `DWM["led_window"]` | LED area from the PCB's top-left corner: u, v, width, height | (6, 36, 31, 12) | Light window in the lid |
| `BU03[...]` | Same keys for the BU03-Kit; `usb_pos` are the two Type-C port centres from the left edge along the bottom edge | see file | BU03 box |
| `SWITCH["rocker_cut"]`, `rocker_depth` | Rocker panel cut-out (along the box depth, along the height) and body depth behind the panel incl. soldered lugs | 13 x 19.2, 24 | Side-wall cut-out |
| `SWITCH["toggle_hole_d"]`, `toggle_body` | Toggle bushing diameter; body size behind the panel | 6.3; 8 x 13 x 22 | Side-wall hole (default switch) |
| `M3_INSERT_HOLE_D`, `M4_INSERT_HOLE_D` | Hole size the insert supplier gives (or the insert's knurl diameter minus about 0.2) | 4.0, 5.6 | Insert holes |
| `MASS[...]` | Weigh the boards, the UPS and the cell | see file | Stability estimate only |

Unmeasured but not in the table: `FIT` (0.25 per side) and `PCB_CLEAR` (0.5) are usual PETG values on a
tuned K1C; if the first joint is tight, sand the spigot rather than reprinting.

## Risks before printing

- The HW-465A outline (88.8 x 43.0) and its component heights (22.0 above the PCB, 8.0 below it with 10.0 allowed) are measured by caliper;
  they decide whether the UPS seats and whether the lid closes. Test-fit the first tray before printing the rest.
- J9/J20 edge and positions on the DWM3001CDK are scaled from a photo (left edge, 31 and 42 mm from the
  antenna edge) and still to be confirmed with calipers. If wrong, the USB slot misses the ports; the board
  still fits and powers from the UPS.
- The DWM3001CDK antenna overhang starts about 4 mm from the USB edge (scaled from a photo). The corner fence on
  that side of the antenna edge is cut short to clear it; if the offset is smaller, the fence touches the overhang.
- The BU03-Kit has its header pins soldered and two mounting holes in the middle of the board, neither measured
  yet. Its box assumes a free back and free corners; don't print it before they are measured.
- The clamp tabs assume no parts within 2.5 mm of the PCB side edges at `clamp_v`, and the corner pads assume
  free corners on the back of each board.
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
