# Demo car chassis and wheels

Printed 4WD skid-steer chassis for the ProxiMesh demo car: four N20 12 V 120 rpm encoder
motors, a 3S 2600 mAh pack (optional TDT 3S BMS on top), the 100 x 70 mm car controller
board, main-power and motor-kill toggle switches, and a BU03 UWB mast with the antenna 160 mm above the
floor. Adapted from gokux's 4x4 rover (CC BY-NC-SA 4.0, see [LICENSE.md](LICENSE.md)).

Status: modelled in build123d and checked in CAD at the default parameters (no
interference, clearances below). The wheels and motor clamps have been printed; nothing has
been fitted yet, and every value marked MEASURE is a starting value until the real part is
measured.

![Demo car](out/preview-assembly-front-left.png)

## Layout

Vehicle frame: X forward, Y to the left, Z up, origin on the floor midway between the
axles. Body 130 x 92 mm, wheelbase 88 mm, track 110.4 mm, overall about 168 x 126 mm
including the wheels, the mast and the BU03-Kit; mast top 159 mm, BU03 antenna tip about
164 mm above the floor.

| Z (mm) | What |
|---|---|
| 0 | floor |
| 12.0 | body underside (ground clearance 12 mm) |
| 13.6 | floor top, battery underside |
| 25.0 to 35.0 | motors, axle at 30.0 (60 mm wheels) |
| 37.2 | top of the motor clamps |
| 38.6 / 43.6 | top of the pack / top of the optional BMS on the pack |
| 46.6 | top of the body rim |
| 46.6 to 51.6 | deck spacer (room above the motors for the encoder boards and plugs) |
| 51.6 to 53.6 | deck |
| 59.6 to 61.2 | car controller board on 6 mm standoffs, components to 81.2 |
| 81.7 to 83.7 | optional cover roof |
| 91.0 to 155.5 | BU03-Kit PCB on the mast standoffs; antenna centre at 160.0 |

- The **body** is an open tub. Each motor's gearbox sits in a pocket in the side wall
  behind a 0.8 mm skin with a 6.5 mm hole for the bearing boss and shaft; the skin stops
  the motor outwards and puts the gearbox face 0.8 mm inside the wall. Cradles hold the
  motor at axle height and an M2 saddle clamp over the gearbox presses it down. The two
  motors of an axle sit back to back with their encoders towards the centreline and a
  12.4 mm gap between the encoder plugs.
- The **battery bay** between the axles holds the measured 70 x 50 x 25 mm pack across the
  car (70 mm along Y, 50 mm along X) on the floor, located by four corner guides and held
  by a strap through two floor slots. The leads leave one 70 x 25 mm face at a corner, so
  the front and rear faces have only a 16 mm stop in the middle and their corners stay open
  for the leads. A 5 mm BMS fits on top of the pack with 3 mm left under the body rim (8 mm under the
  deck) for the strap.
- The **front bay** (ahead of the front motors) takes the switch bodies hanging from the
  deck. The **rear bay** has two piers that carry the rear deck screws and the four
  horizontal mast inserts.
- The **deck spacer** is a 5 mm frame on the body rim that repeats the rim, the front screw
  columns and the rear piers. It lifts the deck so the encoder boards, their plugs and cables
  have 21.6 mm above the motor axis; the deck screws pass through it. `DECK_SPACER_H` sets its
  height (0 puts the deck straight on the body).
- The **deck** closes the tub with four M3 screws. It carries the board on four standoffs
  with inserts (board left edge, the Glyph USB-C side, faces forward), the two toggle
  switches in the front margin (main power front right, motor kill front left), four corner slots for the motor leads
  just outside the board corners, and a balance-lead port on each side.
- The **mast** is a U-channel bolted to the rear wall. The BU03-Kit stands antenna up with
  its header side towards the plate and its components facing rearward, on two 5.5 mm
  standoffs at its mounting holes; an M2 x 8 socket screw goes through each hole from the
  outside into a 1.7 mm pilot in the standoff. A pad at the standoff height supports the
  antenna end of the PCB between the header rows. The side ribs and a fence over the top
  edge (notched around the antenna overhang) locate the PCB from outside its outline, clear
  of the header rows; the USB-C edge at the bottom is left open, and below it the ribs are cut
  back so a USB-C cable plug passes them. The 22 mm gap between the
  plate and the PCB takes the soldered header pins and the Dupont plugs on them (5V, GND
  and PA2). The three leads bend at the plate, run down the channel behind snap lips (all
  below the PCB) and leave through a slot just above the deck. Only plastic is near the
  antenna; the nearest metal, the two M2 screws, is 47.7 mm from the antenna block.
- The **wheels** have the web on the inner face and an open outer face. The D bore is a
  press fit; an M2 x 6 socket screw through a captive M2 nut presses on the shaft flat and
  is reached with a 1.5 mm L key from the open side. Two grooves take rubber bands.
- The optional **cover** is a lattice roof on four posts over the board, clamped by the
  board screws (M3 x 25 instead of M3 x 8). Its sides are open for the leads and the USB-C
  plug; a 12 mm hole over the ARM button (`ARM_BUTTON`, the car controller's SW1) lets a
  finger tip or a pen reach it. The car runs without it.

## Files

| File | Purpose |
|---|---|
| `params.py` | every dimension; MEASURE values first, derived values at the end; `python params.py` prints the key heights and runs consistency checks |
| `body.py`, `deck.py`, `deck_spacer.py`, `motor_clamp.py`, `wheel.py`, `mast.py`, `cover.py` | one script per printed part; each runs on its own and writes its STEP and STL |
| `refs.py` | bought parts as simple solids (motors, pack, BMS, board with a 20 mm component envelope, BU03-Kit with a keep-out for its header pins and Dupont plugs, switches, USB-C plug) |
| `assembly.py` | places everything and runs the interference and clearance checks |
| `build_all.py` | builds all parts, writes `out/`, the assembly STEP, previews and `out/checks.txt` |
| `slice_estimate.py` | slices the STLs with the OrcaSlicer command line and writes `out/print-estimates.md` |
| `render.py` | small z-buffer renderer for the preview images; can also write transparent PNGs and a pixel anchor per named part |
| `render_exploded.py` | exploded view for presentations (`assembly.exploded_parts()`): `car-exploded.png`, `car-exploded-front.png` and a `.json` per image with each component's description and arrow-tip pixel; the Glyph, DRV8833, MP1584 and socket solids are stand-ins from `refs.py` (APPROX heights in `params.py`) |
| `out/stl/*.stl` | parts in print orientation, ready to slice |
| `out/step/*.step` | parts in vehicle coordinates, for editing or other CAD |
| `out/demo-car-assembly.step` | printed and bought parts at the default parameters |
| `out/preview-*.png` | assembly views and the parts in print orientation |

Rebuild (Python 3.13 with build123d 0.14):

```
python build_all.py                      # parts, assembly, checks, previews (2-4 min)
python build_all.py --slice <orca-slicer>  # also print estimates; or set ORCA_SLICER
```

`build_all.py` exits non-zero if any parameter check or interference check fails.

## Parts and print estimates

Estimated with the OrcaSlicer command line and its bundled Creality K1C profiles (see
print settings below), by `slice_estimate.py`; the full output is in
[out/print-estimates.md](out/print-estimates.md). Identical parts share a plate because the
PETG minimum layer time makes small parts slow when printed one at a time.

| Plate (suggested order) | Parts | Print orientation | Time | Filament |
|---|---|---|---|---|
| 1 | `body.stl` x1 (59.2 cm3) | floor on the bed | 2 h 29 min | 62 g |
| 2 | `wheel.stl` x4 (8.5 cm3 each), `motor_clamp.stl` x4 (0.8 cm3 each) | wheels inner face down, clamps on their side | 1 h 42 min | 42 g |
| 3 | `deck.stl` x1 (19.3 cm3) | top face up, standoffs up | 43 min | 18 g |
| 3a | `deck_spacer.stl` x1 (5.8 cm3) | flat | 15 min | 6 g |
| 4 | `mast.stl` x1 (34.6 cm3) | lying on the face that bears on the rear wall | 1 h 12 min | 37 g |
| | **car total** | | **6 h 20 min** | **165 g** |
| optional | `cover.stl` x1 (12.9 cm3) | roof down, posts up | 45 min | 14 g |

Every part fits the K1C bed (largest: mast 146 x 41 x 27 mm, body 130 x 92 x 35 mm) and
prints without supports.

## Print settings (eSUN PETG+ on the Creality K1C)

- OrcaSlicer, printer `Creality K1C 0.4 nozzle`, process `0.20mm Standard @Creality K1C`
  (0.2 mm layers, 3 walls, 3 top and 3 bottom layers, 15 % crosshatch infill), filament
  `Creality Generic PETG @K1-all` (nozzle 250 C, bed 70 C, max 9 mm3/s). eSUN gives
  230-250 C and a 70-80 C bed for PETG+; stay at 245-250 C for layer strength.
- No supports on any part. Load the STLs as exported: they are already in print
  orientation. Brim only if the mast lifts at its ends.
- Textured PEI plate, or smooth PEI with glue stick as a release layer (PETG can bond too
  well to bare smooth PEI).
- Print order for the fastest path to a rolling chassis: body, then wheels and clamps,
  then deck, then mast; the cover last if wanted.
- The K1C is limited more by acceleration than by flow on these parts: the body sliced
  with the `0.24mm Draft @Creality K1C` process and 12 mm3/s takes about 15 % less time
  than with the standard process (2 h 29 min). The standard process is recommended for the inserts and the skin.

## Hardware

| Item | Qty | Where |
|---|---|---|
| M3 x 4 brass heat-set insert | 12 | 4 deck standoffs (board), 4 body deck supports (2 front columns, 2 rear piers, from above), 4 rear face of the body (mast, horizontal) |
| M3 x 8 socket screw | 8 | 4 board to standoffs, 4 mast to body |
| M3 x 12 socket screw | 4 | deck through the deck spacer to the body |
| M3 x 25 socket screw | 4 | only with the optional cover, instead of the 4 board screws |
| M2 x 10 socket screw | 8 | motor clamps, tapped straight into the 1.7 mm pilots in the cradle bosses |
| M2 x 6 socket screw | 4 | wheel set screws |
| M2 x 8 socket screw | 2 | BU03-Kit to the mast standoffs, tapped into the 1.7 mm pilots (10 mm deep, so an M2 x 10 also fits) |
| M2 washer (optional) | 2 | under the BU03-Kit screw heads |
| 1N5819 Schottky diode (or a 1N4740A to 1N4756A Zener) and heat-shrink | 1 | inline in the BU03-Kit's 5 V lead |
| M2 hex nut | 4 | captive in the wheel hubs |
| Hook-and-loop strap 20 mm wide, about 250 mm long (or two cable ties up to 3 mm wide) | 1 | battery, through the floor slots |
| Rubber bands, about 150 mm unstretched circumference, up to 4 mm wide (for example size 32) | 8 | two per wheel, in the grooves |
| Toggle (flick) switch with a 6 mm threaded collar and nut | 2 | main power (deck front right) and motor kill (deck front left) |
| Double-sided foam tape (optional) | | under the pack and the BMS |

Heat-set inserts: hole diameter is `INSERT_OD - 0.5` (3.8 mm for the 4.3 mm inserts), depth 7.5 mm,
so an M3 x 12 through the deck and its spacer, or an M3 x 8 through the board, stops short of the bottom of the hole.
Set them with the soldering iron before any other assembly.

## Assembly

1. Clean the prints: clear strings from the gearbox pockets, the 6.5 mm shaft holes and the
   mast pilots. Try a motor in a pocket and the BU03-Kit on the mast standoffs before going on.
2. Inserts: 4 into the deck standoffs; 4 into the body from above (2 front corner columns,
   2 rear piers); 4 into the rear face of the body (horizontal, into the piers).
3. Motors: from inside the body, put each gearbox into its wall pocket until the gearbox
   face meets the skin and the shaft comes through the hole, encoder towards the centre.
   Turn each motor so its encoder plug points towards the middle of the car (forward on
   the rear motors, rearward on the front ones): the plug stands about 6 mm proud, and the
   rear piers are 2 mm behind the rear motors.
   Lay the clamp over the gearbox (ears on the bosses) and drive two M2 x 10 screws until
   the ears just seat; PETG threads strip if forced.
4. Wheels: drop an M2 nut into each hub slot and start an M2 x 6 screw. Align the bore flat
   with the shaft flat and push the wheel on while backing the motor from inside, leaving
   about 1.2 mm to the wall (a folded business card). Tighten the set screw with a 1.5 mm L
   key through the open outer face. Stretch two rubber bands into the grooves.
5. Battery: optional foam tape on the floor, pack in the bay with its main leads towards
   the rear, strap through the floor slots and over the pack (and the BMS if fitted). Take
   the leads to the rear, over the rear motor, up through the rear deck slot (`REAR_SLOT`)
   and into the board's battery terminal J1 from behind (J1 sits at the rear of the board
   with its wire entry facing the rear).
6. Switches: fit both toggle switches from below with their nuts on top (main power front
   right, motor kill front left). Wire both before closing the body.
7. Deck: feed each motor lead up through the nearest corner slot and the balance lead up
   through a side port (it stays there for charging), lay the deck spacer on the body rim and
   fit the deck over it with 4 M3 x 12 through both.
8. Board: 4 M3 x 8 into the standoffs (M3 x 25 if the cover goes on now), plug the motor
   leads into the corner connectors.
9. Mast: solder a 1N5819 into the 5V lead, band (cathode) toward the BU03-Kit's end, and cover
   it with heat-shrink (a 1N4740A to 1N4756A Zener fitted the same way round also works, with
   about 0.9 V drop instead of 0.3 V; not 1N4728A to 1N4734A, which break down at or below 5 V); it stops the kit's USB-C from feeding back into the board's 5 V rail.
   Plug the three Dupont leads onto the BU03-Kit's back pins (5V, PA2, and GND on the
   fifth pin from the antenna end or lower). Set the PCB on the standoffs, header side
   towards the plate and antenna up, between the side ribs and under the top fence, and
   drive an M2 x 8 through each mounting hole into its standoff until the head just seats;
   PETG threads strip if forced. Press the leads down the channel behind the snap lips and
   out through the slot above the deck, then bolt the mast to the rear wall with 4 M3 x 8.
10. Cover (optional): place it on the board and fit 4 M3 x 25 through it, the board and
    into the standoff inserts.

## Measurements before printing

Measure with calipers and change `params.py`; then run `python build_all.py` and check
that `out/checks.txt` still reports no interference.

| Parameter | What to measure and how | Default | What it affects |
|---|---|---|---|
| `GB_W`, `GB_H` | N20 gearbox width and height across the side plates | 12.0, 10.0 | wall pockets, cradle cheeks, clamp pocket (0.15-0.2 mm clearance) |
| `GB_LEN`, `CAN_LEN`, `ENC_LEN` | gearbox face to can, can length, encoder board and magnet beyond the can; their sum is the motor body length (32) | 9, 15, 8 | body width (`HALF_W`), clamp and cradle positions |
| `CONN_LEN` | encoder plug plus the cable bend beyond the encoder board | 7 | body width; the two plugs of one axle must fit in `CENTER_GAP` |
| `ENC_D` | encoder board outline | 12 | clearance check only |
| `SHAFT_D`, `SHAFT_FLAT` | shaft diameter and the size across the D flat | 3.0, 2.5 | wheel bore |
| `SHAFT_LEN` | shaft length from the gearbox face (including the bearing boss) | 10 | hub engagement (8 mm at defaults) |
| `GB_FACE_HOLE` | bearing boss diameter on the gearbox face, plus 1 mm or more | 6.5 | skin hole; the boss must protrude less than `SKIN_T + WHEEL_GAP` (2.0 mm) |
| `BAT_ALONG_Y`, `BAT_ALONG_X`, `BAT_H` | 3S pack length, width, thickness including shrink wrap and lead exits | 70, 50, 25 (measured) | battery bay guides, strap slots, wheelbase check, deck height |
| `BMS_X`, `BMS_Y`, `BMS_H` | TDT 3S BMS outline and thickness with wires | 45, 45, 5 | deck height (BMS rests on the pack) |
| `KILL_SW_HOLE`, `KILL_SW_BODY` | threaded collar of the toggle switches (measured 6 mm; the hole is used for both switches), body size below the panel | 6.4 (measured collar), 8.5 x 13 x 16 | deck holes, front bay clearance |
| `MAIN_SW_TYPE`, `MAIN_SW_RECT`, `MAIN_SW_BODY`, `MAIN_SW_PANEL_T` | `"toggle"` by default; set `"rocker"` for a snap-in rocker, then measure its cut-out, body size below the bezel and the panel thickness its clips need | toggle; rocker 19.2 x 13.0, 12.6 x 18.6 x 18, 1.6 | main-switch deck cut-out and local thinning, front bay clearance |
| `BU03_W`, `BU03_L`, `BU03_T` | BU03-Kit PCB width (the antenna edge), length without the antenna overhang, thickness | 35.56, 64.5, 1.6 (measured) | rib spacing, PCB height on the mast |
| `BU03_ANT_OVER`, `BU03_ANT_W`, `BU03_MOD_T` | how far the module's antenna part overhangs the top edge, its width, module thickness | 9, 13, 3 (measured) | antenna centre height (`BU03_ANTENNA_Z` is the centre of the overhang), top fence notch |
| `BU03_HOLES`, `BU03_HOLE_D` | mounting hole centres (u, v) and diameter; board frame seen from the component side, antenna edge up, u from the left long edge, v down from the antenna edge | (5.9, 49.3), (29.66, 49.3) (measured: 15.2 from the USB-C edge, 5.9 in from each long edge); 2.7 (M2.5 holes, M2 screws) | standoff positions |
| `BU03_ROWS_U`, `BU03_PIN_V`, `BU03_ROW_V`, `BU03_HEADER_W` | soldered header rows (2 x 20 pins, 2.54 mm pitch, 33.02 apart; spec), first and last pin centres, and the header plastic along (plus 0.3) and across each row | 1.27, 34.29; 3.47, 51.73; 1.9 to 53.3; 2.54 | header and Dupont keep-out the standoffs, pad and fences must clear |
| `BU03_PLUG_DEPTH`, `BU03_BACK_GAP` | Dupont plug depth behind the PCB back (2.5 mm header plastic, 16.5 mm housing, wire bend; pins reach about 8.5) and the plate to PCB gap | 22, 22 | standoff length, mast depth |
| `BU03_LEADS` | back pins carrying the 5V and PA2 leads (GND is the third lead) | 5V (1.27, 51.73), PA2 (34.29, 28.87) | antenna distance check |
| `BU03_FRONT_H`, `BU03_PIN_FRONT` | tallest part on the component side (jumper caps on the BT0/BT1 header; nothing sits in front of it on the car); pin ends and solder joints on the component side | about 9; about 2.5 | clearance check, overall length |
| `BU03_USB_U`, `BU03_USB_TOL`, `BU03_USB_PROUD`, `BU03_USB_Y` | USB-C port centres (scaled from the spec drawing) and their allowance either way; how far they stand beyond the USB edge; port centre above the component face | 6.0, 29.8; 1.0; 0.7; 1.65 | USB-C plug stand-ins, rib cut-back |
| `BU03_USB_PLUG`, `BU03_USB_CLEAR` | cable overmould width, thickness, length (measured); rib cut-back beyond it | 12 x 8 x 28; 1.0 | rib cut-back below the USB edge |
| `BU03_TAB_H`, `BU03_TAB_V` | USB-C shell tabs on the back near the USB edge | about 1 within about 4 | clearance checks only |
| `INSERT_OD` | outside diameter of the M3 x 4 inserts over the knurl | 4.3 (measured) | all insert holes (`INSERT_OD - 0.5`) |
| `M2_PILOT` | try an M2 screw in a test print; 1.6-1.8 mm usually taps PETG | 1.7 | clamp boss and BU03 standoff pilots |
| `SHAFT_FIT` | print one wheel first; if the press fit is too tight or loose, change by 0.05 | 0.10 | wheel bore |
| `GROOVE_W` | width of the rubber bands used | 4.0 | wheel grooves |
| `USB_ABOVE_BOARD` | Glyph USB-C centre above the board top on its sockets | 14.2 | USB-C plug keep-out check only |

The car controller board outline, holes and USB-C position are fixed inputs, not
measurements. The board layout must keep components out of an 8.6 mm circle around each
M3 hole on the top side (screw head and cover post) and below 20 mm, keep the underside
clear of anything but clipped leads (1.5 mm) outside a 10 mm circle around each hole (the
8 mm standoffs), and should place the four motor connectors near the corners, next to the
deck slots.

## Checks at the default parameters

From `out/checks.txt` (all printed parts, the motors, the pack, the BMS, the board with its
20 mm component envelope and 1.5 mm lead envelope, the USB-C plug keep-out, the BU03-Kit
with a keep-out for its header pins and Dupont plugs, and both switches, as solids):

- Interference between any two solids: none (threshold 0.01 mm3). The motor clamps are
  modelled resting on the motors; the 0.3 mm gap left under their ears is the preload.
- Wheel to body gap: 1.2 mm on all four wheels; nothing but its own wheel and motor inside
  any wheel's spin envelope.
- Ground clearance 12.0 mm (brief: at least 10). Shaft engaged in the hub 8.0 mm.
- Deck underside 8.0 mm above a 5 mm BMS on the pack, 14.1 mm above the motor clamps and
  21.6 mm above the motor axis (5.0 of it from the deck spacer).
- BU03 antenna centre 160.0 mm above the floor. Nearest metal: the two M2 screws holding
  the BU03-Kit, 47.7 mm from the antenna block (at least 15 required); the 5V and PA2 Dupont
  plugs are 51.2 and 29.0 mm from it, and the M3 mast screws 122 mm below the antenna edge.
- BU03 standoffs 0.61 mm clear of the header and Dupont keep-out (at least 0.5 required). The
  USB-C cable plugs (12 x 8 overmould, each port allowed 1 mm either way) clear the mast by 0.70 mm;
  the ribs are cut back below the USB edge for them.
- Turn in place: the car sweeps a circle of about 197 mm diameter about its centre.

With skid steering the wheels are fixed to the body, so their clearance to the body does not
change in a turn. The spin envelope used above is a solid cylinder 3 mm larger in diameter
than the tread (allowance for rubber bands) over the wheel width.

## Risks before printing

- Motor length sets the body width. If a motor with its encoder plug is longer than about
  39 mm from the gearbox face, the two plugs of an axle collide; measure one motor and
  rebuild before printing the body.
- The 0.8 mm wall skin in front of each gearbox is two extrusion lines; check in the slicer
  preview that it is not dropped. If it is, set `SKIN_T = 0.9`.
- The clamps rely on M2 screws tapped into PETG; over-tightening strips the pilots. If one
  strips, drill the boss through to 2.4 mm and use an M2 x 25 with a nut under the floor.
- The wheel press fit depends on the printer; print one wheel first and adjust `SHAFT_FIT`.
- The BU03-Kit's PCB outline and mounting holes are measured and its header rows follow the
  spec, but the heights of its parts, pin ends and shell tabs are estimates and the USB-C
  ports are scaled from the spec drawing; the
  standoffs clear the header plastic by only 0.61 mm, so offer the board up to the printed
  mast before driving the screws.
- The M2 screw head (3.8 mm) bears on a ring only about 0.55 mm wide around the M2.5
  hole (about 2.7 mm); put an M2 washer under each head if a head starts to pull into the hole.
- The Dupont plug on any of the first four header pins from the antenna end comes within
  15 mm of the antenna block; take GND from the fifth pin or lower.
- The toggle switch hole is 6.4 mm for the measured 6 mm collar; the switch body sizes
  (`MAIN_SW_BODY`, `KILL_SW_BODY`) are still estimates, so check them against the switches
  in hand before printing the deck.
- The mast is a 120 mm cantilever above its top screw. Its stiffness has not been tested; if
  it sways, a second bracket from the mast to the deck rear edge is the next step.
- Print times are OrcaSlicer estimates with a generic PETG profile; the real time on the K1C
  depends on its firmware motion settings.

## Licence and credit

Adapted from "ESP32-Powered 4x4 RC Rover Fully 3D Printed and Wi-Fi Controlled" by gokux
(Instructables, 2025), CC BY-NC-SA 4.0. This folder is CC BY-NC-SA 4.0; see
[LICENSE.md](LICENSE.md) for the credit and the list of changes.
