# Glyph node box

A 3D-printed enclosure for one ProxiMesh mesh node. The body is landscape with rounded corners. The 2.8 in touch
TFT sits on the left. Four keys (UP, OK, DOWN, BACK) and a status LED window sit on the right. Each lid carries an
engraved role label. The base holds:

- the HW-465A UPS board with one 18650 cell, under the screen;
- the node carrier rev B with the Glyph S3, under the keys.

Five boxes are planned: COORDINATOR, GATEWAY, RELAY 1, RELAY 2 and FAR NODE. Issue #52.

The model is parametric build123d code. Every dimension is in [`params.py`](params.py). Dimensions not yet measured
on our parts are tagged `MEASURE`, `PHOTO` or `DRAWING` (see [Measure before printing](#measure-before-printing)).
Fit is **checked in CAD** with boolean intersections of simple stand-in solids. It has not been verified on printed
parts.

![Closed box](out/preview/assembly.png)

| | |
|---|---|
| ![Lid face](out/preview/lid_face.png) | ![Lid underside](out/preview/lid_underside.png) |
| ![Base with boards](out/preview/base_with_boards.png) | ![Exploded](out/preview/assembly_exploded.png) |
| ![Base left wall](out/preview/base_back_left.png) | ![Section](out/preview/section_y34.png) |

There is also a 1:1 line drawing (top, front and left views): [`out/preview/drawing.svg`](out/preview/drawing.svg).
Main dimensions and part volumes are in [`out/dimensions.md`](out/dimensions.md). The outer size is
150.9 x 71.6 x 47.1 mm.

## Files

| File | What it is |
|---|---|
| `params.py` | Every dimension, with its source tag. Run it to print the derived Z stack |
| `common.py` | Geometry helpers (boxes, cylinders, rounded rectangles, prisms) |
| `components.py` | Stand-in solids: TFT, keys board, HW-465A with cells, carrier rev B with Glyph and connectors, the three jumper bundles, switch, USB-C plugs, screws |
| `base.py` | Base tray. `python base.py [rocker\|toggle]` |
| `lid.py` | Lid with the role label. `python lid.py "RELAY 1"` |
| `keycaps.py` | The four key caps |
| `assembly.py` | Fit check: interference, clearance, antenna keep-out. Writes `out/checks.md` and `out/assembly.step` |
| `render.py` | Shaded PNG previews (matplotlib) |
| `slice_estimate.py` | Print time and filament from the OrcaSlicer command line (K1C profile) |
| `build_all.py` | Rebuilds everything in `out/`. Exits non-zero if the fit check fails |
| `out/` | Generated STEP, STL, previews and reports (committed) |

STEP files are in the assembly frame, face up. STL files are already in print orientation.

```
# Python 3.13 with build123d 0.14 and matplotlib
python build_all.py                                              # about 2 minutes
python build_all.py --orca <path to orca-slicer>                 # plus print estimates
```

## Parts to print

| Part | File | Per node | For 5 nodes | Orientation | Time (each) | Filament (each) |
|---|---|---|---|---|---|---|
| Base, mini toggle (flick) switch (default) | `out/base_toggle.stl` | 1 | 5 | floor on the bed, as exported | 1 h 45 min | 51.2 g |
| Base, rocker switch (alternative) | `out/base_rocker.stl` | (instead of the toggle base) | | floor on the bed, as exported | 1 h 45 min | 50.7 g |
| Lid with role label | `out/lid_coordinator.stl`, `lid_gateway.stl`, `lid_relay1.stl`, `lid_relay2.stl`, `lid_farnode.stl` | 1 | 1 of each | face down, as exported | 1 h 28 min | 33.2 g |
| Key caps, one set (UP, OK, DOWN, BACK) | `out/keycaps_set.stl` | 1 set | | flange down, as exported | 5 min | 0.9 g |
| Key caps, five sets on one plate | `out/keycaps_x5.stl` | | 1 plate | flange down, as exported | 18 min | 4.6 g |

The times are OrcaSlicer estimates from the command line, not timed prints. The method and settings are in
[`out/print_estimates.md`](out/print_estimates.md). Totals:

- One node (toggle base + lid + caps): about 3 h 19 min and 85 g.
- Five nodes, with all the caps on one plate: about 16 h 25 min and 427 g, plus heating and bed levelling for
  each plate.

A base and a lid fit side by side on the 220 x 220 bed (2 x 71.6 mm plus a gap), so one plate per node works.
Print one complete node first and test-fit it before printing the other four. Most board dimensions are still
defaults to measure.

## Print settings (Creality K1C, eSUN PETG+)

| Setting | Value | Why |
|---|---|---|
| Nozzle | 0.4 mm (stock) | |
| Layer height | 0.20 mm, first layer 0.20 mm | Skins and engravings are whole layers: LED window 0.6 mm = 3 layers, label 0.6 mm deep |
| Walls | 4 loops | Walls are 1.8 mm (0.42 + 3 x 0.45), so 4 loops make them solid with no gap fill |
| Top / bottom shells | 4 / 4 layers | Base floor 1.6 mm and lid plate 2.0 mm |
| Infill | 15 % grid | Only the thick bosses and pillars get any infill |
| Supports | none | Every overhang is 45 degrees or a short bridge (see below) |
| Brim | none | Add one only if the lid's tall columns lift |
| Nozzle temperature | 240 C, 245 C first layer | Recommended start. Use the range on your spool label if it differs |
| Bed temperature | 75 C | |
| Cooling, speeds | stock "Creality Generic PETG" and "0.20mm Standard @Creality K1C" profiles | The estimates use this filament profile (9 mm3/s max flow) |
| Elephant-foot compensation | 0.1 to 0.2 mm | The base has a 0.8 mm bottom chamfer, but the lid's face and the label are on the bed |

Notes:

- The lid prints face down. The bed surface texture ends up on the face, the label is engraved into the first
  three layers, and the LED light window is the 0.6 mm skin left over the LED pocket. With white PETG the LED shows
  through it.
- PETG can bond too well to smooth PEI. Use the plate's usual release agent (glue stick) on smooth plates.
- Bridges that print without support:
  - the tops of the wall openings (14 mm for USB-C, 13.2 mm for the rocker);
  - the screw-pocket ceilings in the base (6.2 mm);
  - the letters of the label.
- The face edge has a 2 mm chamfer and no fillet, so it prints face down with no overhang.

## Hardware per node

| Item | Qty | Where |
|---|---|---|
| M3 x 12 socket head screw | 4 | Lid screws, driven from below: 2 through the bay pillars, 2 through the right carrier posts and the carrier's right holes |
| M3 x 8 socket head screw + M3 washer | 2 | Carrier left holes into the base inserts, from the top |
| M3 x 6 brass heat-set insert | 4 | Lid: 2 bay bosses, 2 columns |
| M3 x 4 brass heat-set insert | 2 | Base: the two left carrier posts |
| M2 x 5 socket screw + M2 washer (x 6 at most) | 4 | TFT corner holes into the lid bosses; the screw cuts its own thread in the 1.8 mm pilot |
| M2 x 6 socket screw + M2 washer (x 8 at most) | 4 | Keys board holes into the lid bosses, same way |
| Power switch | 1 | Mini toggle (flick) switch with a 6 mm threaded collar and nut (MTS-102 type, 6.4 mm hole; the default) or snap-in rocker (KCD1 type, cut-out 13.2 x 19.2). Build the matching base |
| Female-female Dupont jumpers, 10 cm | 14 | TFT header: pins 1 to 9 to carrier J2, pins 10 to 14 (touch) to J5. The longest needs about 76 mm of wire between the housings |
| Keys lead: 4 wires with a female Dupont housing on one end | 1 | Soldered to the keys board pads J1, plugged onto carrier J4. About 50 mm between pad and housing |
| 18650 cell | 1 | In the HW-465A holder nearer the front (the second holder stays empty but still fits a cell) |

The M2 lengths are capped so that the tip stays inside the pilot hole and does not push through the face.

## Measure before printing

These values feed the geometry. Set them in `params.py`, run `python build_all.py`, and check that the fit check
still reports 0 failures. The sources are:

- `MEASURE`: not measured on our parts.
- `PHOTO`: estimated from product photos.
- `DRAWING`: from the vendor outline drawing of the MSP2807 2.8 in module, still to be confirmed on our module.

Calipers are enough for all of them.

| Parameter | Source | What and how to measure | Default | What it affects |
|---|---|---|---|---|
| `UPS_L` | measured (caliper) | HW-465A PCB length, USB-C end to output end | 88.8 | Position of the bay and carrier, box length, hook position |
| `UPS_W` | measured (caliper) | HW-465A PCB width | 42.0 | Side fences and hooks. Too large leaves the board loose front to back |
| `UPS_PCB_T` | measured (caliper) | HW-465A PCB thickness | 1.6 | Lip and hook heights, box height |
| `UPS_UNDER_PARTS` | measured (caliper) | Height of the tallest part under the HW-465A (capacitors): 8.0 measured, 10.0 allowed for other boards | 10.0 | Model only (the stand-in capacitors) |
| `UPS_UNDER` | measured (caliper) | Support post height: `UPS_UNDER_PARTS` (10 mm allowance) plus 1 mm, which also keeps the box height so the keys board clears the jumpers | 11.0 | Support post height, so the whole Z stack and the box height |
| `UPS_HOLDER_H` | measured (caliper) | Top of the 18650 holder (with a cell) above the PCB top | 22.0 | TFT height, so the box height |
| `CELL_PITCH` | MEASURE | Centre distance of the two cells in the holder | 20.6 | Model only (cell positions) |
| `UPS_HOLDER_GAP_USB`, `UPS_HOLDER_GAP_OUT` | measured (caliper) | PCB edge to holder at the USB-C end and at the output end | 6.3, 4.0 | Room for the wedge lips and hooks over the PCB edge (need at least 1.4 and 1.1 of bare PCB) |
| `UPS_USBC_V` | measured (caliper) | HW-465A USB-C centre from the front PCB edge (across the width) | 21.0 (centred) | Left-wall USB-C opening |
| `UPS_USBC_OVERHANG` | measured | How far the USB-C receptacle face sticks out past the PCB edge | 1.0 | Board-to-wall gap at the left end |
| `UPS_HOLE_INSET`, `UPS_HOLE_D` | measured (caliper) | Corner hole centres from the edges (82.0 x 36.0 mm apart: 3.4 from the short edges, 3.5 from the long edges; the model takes one value, so 3.45), hole diameter | 3.45, 4.0 | Support posts only (the board is held by its outline, not screws) |
| `GLYPH_SOCKET_H` | measured (caliper) | Height of the female sockets soldered on the carrier | 8.5 | Glyph height and the front USB-C opening |
| `GLYPH_PIN_PLASTIC` | measured (caliper) | Plastic spacer on the Glyph's male pins | 2.5 | Same |
| `GLYPH_TOP_PARTS` | measured (caliper) | Tallest part on the Glyph above its PCB | 6.5 | Clearance to the keys board |
| `GLYPH_USBC_ZOFF` | measured (caliper) | Glyph USB-C centre above the Glyph PCB top | 1.63 | Front USB-C opening height |
| `GLYPH_USBC_OVERHANG` | MEASURE | Glyph USB-C face past the module edge | 0.5 | Model only |
| `USBC_PLUG` | measured (caliper) | Width x height of the overmould of the USB-C cables in use | 12.0 x 8.0 | Both USB-C openings are cut 1.0 per side larger (`USBC_CUT` 14.0 x 10.0) |
| `TFT_L`, `TFT_W` | measured (caliper) | TFT PCB outline | 85.5 x 50.0 | TFT position, glass pocket |
| `TFT_HOLE_FAR`, `TFT_HOLE_PITCH_L`, `TFT_HOLE_SIDE` | measured (caliper) | Hole centres: from the far short edge, pitch along the length (75.0 x 43.6 centre to centre, holes 3.4), from the long edges (3.0 measured; the model centres the 43.6 pitch, inside the holes' play) | 3.0, 75.0, 3.2 | Lid TFT bosses |
| `TFT_GLASS_L`, `TFT_GLASS_FAR`, `TFT_GLASS_T` | measured (caliper) | Glass length, its edge from the far short edge, and the glass top above the PCB. The length is 69.5, the span of the edge readings (6.0 from the far edge, 10.0 from the header edge), not the 68.5 measured outline | 69.5, 6.0, 4.3 | Glass pocket (`GLASS_CLEAR` 0.5 all round; the TFT bosses are trimmed back to it), box height |
| `TFT_VA_L`, `TFT_VA_W`, `TFT_VA_FAR` | measured (caliper) | Viewing window: 8.5 from the far short edge, 17.0 from the header edge, 2.5 from each long edge (the lit area measures 58.5 x 43.5) | 60.0 x 45.0, 8.5 | Window in the lid |
| `TFT_BACK_H` | measured (caliper) | Tallest part on the TFT back, header excluded | 3.0 | Gap between TFT and cell holder, box height |
| `TFT_DUPONT_DROP` | measured (caliper) | How far the jumper housings on the TFT header reach below the TFT PCB (16.5 measured) | 16.8 | Jumper route |
| `SW_BODY` | measured (caliper) | Push-button body side | 6.0 | Key cap diameter (`CAP_D`), keep-outs around the lid bosses |
| `SW_BODY_H` | MEASURE | Push-button body height above the PCB | 3.5 | Keep-outs |
| `SW_H` | measured (caliper) | Actuator top above the keys board | 5.0 | Keys board height under the lid (the cap flange rests 0.2 above the actuator) |
| `SW_ACT_D` | MEASURE | Actuator diameter | 3.5 | Model only (cap must cover it) |
| `LED_H` | MEASURE | LED dome top above the keys board as soldered. The pocket takes up to 7.6; seat the LED flat on the board (about 5.5) | 6.0 | LED pocket under the light window |
| `KEYS_LEADS` | MEASURE | THT leads and solder below the keys board | 2.0 | Clearance to the carrier connectors |
| `PWR_SW` | MEASURE | Which switch you fit: `"rocker"` or `"toggle"` | toggle | Which base goes into `assembly.step` (both bases are built) |
| `ROCKER_CUT` | MEASURE | Rocker panel cut-out width (along the wall) x height | 13.2 x 19.2 | Left-wall opening |
| `ROCKER_BEZEL`, `ROCKER_DEPTH` | MEASURE | Bezel width, height, thickness; body + terminals + bent wires behind the wall | 15 x 21 x 2.5, 24 | Fit checks around the switch |
| `TOGGLE_HOLE_D`, `TOGGLE_BODY` | measured (caliper) | Bushing hole for the 6.0 collar; body width x height x depth with wires (8 x 13.5 x 22 measured, plus margin) | 6.4; 8.5 x 14.0 x 23.0 | Toggle base opening and fit checks |
| `INSERT_M3_D` | measured | Hole for the M3 heat-set inserts: knurl diameter (4.3 measured) minus 0.5 | 3.8 | All insert holes |
| `M2_PILOT_D` | MEASURE | Pilot for M2 self-tapping into PETG. Try a test hole if unsure (1.6 to 1.9) | 1.8 | TFT and keys bosses |

Fixed by the board layouts (`FIXED` in `params.py`):

- Carrier rev B (final): 46 x 66 with holes at (4, 4), (42, 4), (4, 62), (42, 62).
  - Glyph upright at x 11.55 to 34.45, y 15.2 to 66.
  - J2 (TFT pins 1 to 9) at x 38.5, y 54.57 to 34.25. J5 (touch) at x 9.0, y 29.2 to 39.36.
  - J4 (keys lead) at x 4.5, y 21.58 to 29.2. J3 (UPS input) and J1 (UWB) are vertical JST-XH.
  - D2 lies flat at y 47.8.
- Keys board: 46 x 46 with holes at (4, 4), (42, 4), (4, 42), (42, 42).
  - Key centres UP (20, 11), OK (20, 23), DOWN (20, 35), BACK (34, 33); LED (34, 10).
  - Lead pads J1 at x 42.5, y 17.62 (pin 1) to 10.0.
- Antenna keep-out: 10 mm.

## Assembly

1. **Clean the prints.** Remove stringing from the cap holes and the openings. Each cap should slide freely in its
   hole.
2. **Inserts.** Press the M3 heat-set inserts in with the soldering iron, straight and flush with the boss face:
   - 4 x M3 x 6 in the lid (the two bosses near the middle, the two long columns on the right);
   - 2 x M3 x 4 in the base (the two short posts under the carrier's left holes).
3. **Key caps and keys board.**
   - Drop the four caps into their holes from inside the lid. UP, DOWN and BACK have a flat that fits the D-shaped
     hole one way only. OK is round.
   - Screw the keys board onto its four bosses, switches toward the lid, with M2 screws and washers. Tighten gently:
     they cut their own thread.
   - Check that every key clicks and springs back.
4. **TFT.**
   - Lay the glass into the pocket behind the window, header toward the keys.
   - Screw the TFT PCB to its four bosses with M2 x 5 and washers, gently.
   - Push the 14 jumpers onto the TFT header.
   - Solder the 4-wire keys lead to the keys board pads J1 (1 KEYS_REF, 2 LED, 3 GND, 4 KEYS).
5. **HW-465A.**
   - Fit the 18650 cell.
   - Slide the board's USB-C end under the two wedge lips on the left wall, USB-C into its opening.
   - Press the other end down past the two snap hooks. The side fences stop it sliding.
   - No screws are used here: the board's holes are not measured and sit about 1 mm from the holder.
6. **Power switch.** Fit the toggle (default) through its hole and tighten its nut, or snap the rocker into its cut-out from outside.
7. **Carrier.**
   - Fit the Glyph on its sockets.
   - Set the carrier on its four posts, Glyph USB-C to the front opening.
   - Screw the two left holes down with M3 x 8 and washers into the base inserts. The right holes stay free for the
     lid screws.
8. **Wiring** (routes in `out/preview/base_with_boards.png` and `section_y22.png`):
   - HW-465A 5 V output, through the switch, to carrier J3 (front left of the carrier; the plug goes in from above).
     Check the polarity.
   - **TFT pins 1 to 9 to J2**, pin for pin.
     - The wires drop from the TFT header into the bay, turn up beside the carrier's left edge, and pass between J3
       and J5.
     - They then cross the front half of the Glyph, just under the keys board, and drop into J2 on the right of the
       Glyph.
     - Both ends have pin 1 at the front, so the wires run straight.
   - **TFT pins 10 to 14 (touch) to J5**, TFT pin 10 to J5 pin 1.
     - Same path through the bay, but the run stays in front of J4 and drops into J5 on the left of the Glyph.
     - J5 pin 1 is at its back end, so these five wires cross once.
   - **Keys lead to J4.**
     - It rises from J4, runs under the keys board to the pads at its right edge, and goes up into them.
     - J4 pin 1 is at the back and pad 1 is at the front, so these four wires cross once too.
9. **Close.**
   - Lower the lid, folding the jumpers' slack down into the bay between the HW-465A and the carrier.
   - The shortest routes are 70 mm (TFT to J2) and 56 mm (touch to J5). The rest of each 10 cm jumper goes into the
     bay below the U-turn.
   - The two snap tabs on the left click into the grooves in the left wall.
   - From below, drive the 4 x M3 x 12 into the lid inserts. Two go through the bay pillars. Two go through the
     right posts and the carrier's right holes, which clamps the carrier between the posts and the lid columns.
   - Do not overtighten.

To open the box, remove the four screws underneath and lift the right end of the lid first. The left end is held
by the snap tabs.

## How the design works

- **Layout** (X left to right, Y front to back, Z up; origin at the inner left-front corner, Z = 0 on the bed):
  - HW-465A along the left, USB-C in the left wall.
  - A 10 mm bay for the TFT header, the jumpers' U-turn and slack, and two lid pillars.
  - Carrier on the right, Glyph USB-C in the front wall, antenna toward the back.
  - Jumper bundles run just under the keys board (0.7 mm clear of its lead envelope), above the Glyph and the
    housings on J2, J4 and J5.
  - The Dupont housings are modelled seated on the header plastic, with their tops 16.5 mm above the carrier. The
    carrier's 22.5 mm envelope (header, housings, wires turning over) is checked against the keys board in
    `params.check()`.
  - The TFT hangs from the lid over the HW-465A. The keys board hangs from the lid over the carrier.
- **Z stack.** The HW-465A sets the height: floor 1.6, supports 11, PCB 1.6, holder 22. Then 1 mm clearance, the
  TFT back parts, PCB and glass, and a 1 mm skin over the glass border. Face at Z = 46.3, seam at Z = 31.
- **Joint.** A 2 mm tongue on the base walls fits a rabbet in the lid skirt with 0.15 mm clearance. Four M3 screws
  from below go into heat-set inserts in the lid. Two snap tabs hold the screwless left end.
- **Fit check** (`assembly.py`, report in [`out/checks.md`](out/checks.md)):
  - Every printed part is intersected with every stand-in, and every stand-in with every other.
  - Zero overlap is required for all pairs. Pairs that must not touch also need 0.5 mm clearance, tested by
    growing the stand-ins by 0.5 mm.
  - Designed contacts (bosses on boards, screws in holes, switch in its cut-out) are listed in the report and only
    checked for overlap.
  - The jumpers are three bundles. Each has a fan of wires at each connector and a bunched route of
    axis-aligned segments. They are checked against each other and against everything else.
  - Both switch variants are checked (411 and 429 pairs): 0 failures at the default parameters.
- **Antenna keep-out.** Every metal, copper or battery item placed by the enclosure is at least 12.5 mm from the
  Glyph's PCB antenna (board y 15.2 to 28): keys board 14.7, its leads 12.7, screws 12.5 or more, HW-465A 22.4.
  The connectors of carrier rev B are closer, and so are the jumpers where they meet them (see below).

### Open points with carrier rev B

- **Lid columns.** The columns land on the carrier around (42, 4) and (42, 62). The nearest parts are J1's courtyard
  (from y 13.5) and J2's (to y 56.2), both clear.
- **Antenna keep-out.** Distances from the antenna, from `out/checks.md` (inputs ask for 10 mm):

  | Item | Distance |
  |---|---|
  | J1 (UWB, with plug) | 1.1 mm |
  | J5 housings | 1.3 mm |
  | J2 housings | 5.7 mm |
  | J4 housings | 5.8 mm |
  | Touch jumpers | 4.3 mm, at J5 |
  | TFT jumpers | 7.3 mm, at J2 |
  | Keys lead | 7.5 mm, at J4 |

  - The TFT bundle crosses the Glyph at least 13 mm in front of the antenna.
  - The keys lead has to pass over the antenna, about 8.4 mm above it, because J4 and the keys pads both sit level
    with the antenna's end of the module.
  - These follow from the final carrier layout and are flagged in the report.
- **Crossovers.** The touch wires (J5 pin 1 at its back end) and the keys lead (J4 pin 1 at the back, pad 1 at the
  front) each cross once. The TFT-to-J2 wires run straight.
- **Keys with 12 x 12 switches.** Set `SW_BODY`, `SW_BODY_H`, `SW_H` and `SW_ACT_D`. The caps grow to the largest
  size the 12 mm key pitch allows (9.2 mm stem). The keys board moves up or down with `SW_H`, and the fit check
  reports any clash with the carrier connectors.
