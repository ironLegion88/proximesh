# Node carrier PCB (rev A)

Single-sided carrier for one ProxiMesh node, made in the lab with the same laser-etch process as the UGV controller
board. It carries a Glyph S3 on female headers, a UART port for a UWB kit, a header for the 2.4 in SPI TFT, two
buttons, one status LED and a power input from the HW-465 UPS board. USB power comes in through the Glyph's own
USB-C port.

Tasks: ELEC-08 (schematic), ELEC-09 and ELEC-11 (board), scope item B01. Interface: IF-12 in
[`IF-HARDWARE.md`](../../../docs/engineering/plan/interfaces/IF-HARDWARE.md). Pin map: [`PINS.md`](PINS.md).

## Board

- 100 x 70 mm, 1.6 mm FR4, 6 mm corner radius. All parts on the top side, copper on the back (B.Cu) only.
- Four M3 holes (3.2 mm, not plated) at (4.5, 4.5), (95.5, 4.5), (4.5, 65.5) and (95.5, 65.5), origin at the top-left
  corner, Y down. Same pattern as the UGV controller. No copper except the GND pour within 4 mm of a hole.
- Glyph S3 module: 50.8 x 22.9 mm, centred at (26.0, 42.0), USB-C at the left edge. The enclosure needs an
  opening there, centred on Y = 42.0.
- Dimensioned drawing with hole coordinates and part positions: [`docs/outline.svg`](docs/outline.svg) (1:1).
  Board model: [`docs/node-carrier.step`](docs/node-carrier.step) (the Glyph, TFT socket and wire links have no 3D model).

## What is on it

| Ref | Part | Footprint | Notes |
|---|---|---|---|
| U1 | Glyph S3 (ESP32-S3) | `NodeCarrier:Glyph_S3_Sockets` | On a 1x16 and a 1x12 female header, 2.54 mm pitch, rows 20.32 mm apart. Solder the sockets, not the module |
| J1 | UWB port, JST-XH 6P | `JST_XH_B6B-XH-A` | GND, +5V, 3V3, TX (ESP32 to UWB), RX (UWB to ESP32), UWB_RST. For the BU03-Kit (3.3 V UART) and, through the B02 harness, the DWM3001CDK J10 UART |
| J2 | TFT header, 1x14 female | `NodeCarrier:Socket_1x14_P2.54mm_2mm_Pads` | 3V3, GND, CS, RESET, DC, MOSI, SCK, LED, MISO; pins 10 to 14 (touch) not connected |
| J3 | UPS input, JST-XH 2P | `JST_XH_B2B-XH-A` | Pin 1 UPS+ (about 5 V), pin 2 GND |
| D2 | 1N5819 Schottky | `D_DO-41_P7.62mm_Horizontal` | UPS+ to the Glyph 5V pin; stops the Glyph's USB-C from back-feeding the UPS board. Band (cathode) toward the Glyph |
| SW1, SW2 | 6 mm tactile switch | `SW_PUSH_6mm` | BTN_A and BTN_B to GND, internal pull-ups |
| R1, D1 | 330 R, 3 mm LED | `R_Axial_DIN0207`, `LED_D3.0mm` | Status LED on GPIO9. LED flat side (cathode) to the square pad |
| W1 | Wire link, 5.08 mm | `NodeCarrier:WireLink_P5.08mm` | Solid wire. Carries TFT_DC over TFT_RST |
| W2 | Wire link, 7.62 mm | `NodeCarrier:WireLink_GND_P7.62mm` | Solid wire. Joins two GND pour regions that the TFT_BL track separates |

The DWM3001CDK is a full dev-kit with its own USB, so the carrier gives it a harness connection on J1 and no
mounting position. The BU03-Kit (35.56 x 55 mm) also connects by harness. Neither kit is mounted on this board.

Power: either source works. The UWB port's +5V comes from the same rail (after D2), so a kit that needs 5 V gets it
from the UPS board or from USB. 3.3 V kits use the 3V3 pin.

## In-house process rules

Taken from the UGV Glyph controller board (`UGV_Controller_Glyph`, same laser-etch process) and IF-HARDWARE B06.

- Copper on B.Cu only, every part on the top side. GND pour with 0.4 mm clearance and 0.5 mm thermal spokes.
- Tracks 1.0 mm, clearance 0.3 mm, every bend 45 degrees or less. Rule floor in the project: 0.5 mm track, 0.25 mm clearance.
- Header pads 2.0 mm with 1.0 mm drill. Stock JST, switch, LED, diode and resistor footprints keep their own pads.
- Drills: 0.8, 0.9, 0.95, 1.0 and 1.1 mm for the pads, 3.2 mm for the M3 holes (see the drill map).
- Two wire links (W1, W2), the only places a crossing or a split pour could not be avoided. W1 is needed because the
  interface keeps TFT_DC on GPIO14 and TFT_RST on GPIO15, which cross on the TFT header's pin order.

## Fabrication files

| File | Use |
|---|---|
| `fab/node-carrier-copper-mirrored.pdf`, `.svg` | Mirrored copper, black on white, 1:1. For toner or laser transfer |
| `fab/node-carrier-engrave.svg` | Mirrored laser engrave file: black is copper to remove, white is copper to keep. Same convention as the UGV `*_engrave.svg` |
| `fab/node-carrier-cut.svg` | Mirrored laser cut file: outline and every hole as red hairlines. Same convention as the UGV `*_cut.svg` |
| `fab/node-carrier-silkscreen-1to1.pdf` | Component-side silkscreen at 1:1, to lay the Glyph and the TFT header on before etching |
| `fab/gerbers/` | B.Cu, B.Mask, F.Silkscreen, Edge.Cuts, Excellon drill (`node-carrier.drl`) and drill map |
| `fab/node-carrier-gerbers.zip` | The same Gerbers and drill file, zipped, as a backup for an outside fab |

Check before etching: print the silkscreen PDF at 100 % scale and lay the Glyph and the TFT module on it.

## Build order

1. Fit W1 and W2 first, with solid wire of about 0.8 mm. Both lie on the top side between their two pads.
2. Resistor, diode and LED, then the JST connectors and switches.
3. Female headers last: 1x16 + 1x12 for the Glyph, 1x14 for the TFT.
4. Check the UPS plug polarity (J3 pin 1 is +) before connecting a battery.

## Checks

- ERC: 0 errors, 0 warnings ([`erc.txt`](erc.txt)).
- DRC: 0 violations, 0 unconnected pads, 0 footprint errors, 0 schematic parity issues with zones refilled
  ([`drc.txt`](drc.txt)). Silkscreen, courtyard and text-size checks are ignored, as in the UGV project.
- Not covered by DRC and checked by script: no non-GND copper within 4 mm of an M3 hole, no copper within 1.3 mm of
  the board edge for tracks.

## Antenna keep-out

A rule area on B.Cu (no pour, no tracks, no vias) covers X 46.2 to 52.0, Y 30.0 to 54.0 mm: the Glyph's antenna end
(right end, opposite the USB-C) plus a 0.6 mm margin past the module edge at X = 51.4, across the full module
width. Pads stay allowed. The board edge is 48 mm away, so the area does not extend to it. Source: the "ANTENNA" label
on the UGV Glyph controller board, which marks the end opposite the USB-C. The PCBcupid pinout page gives no antenna
dimensions, so the area size is my estimate of the MINI-1 antenna region, not a vendor figure. No track crossed it.

## Provenance

- The Glyph S3 symbol and footprint are written from the module's dimensions (1x16 + 1x12 headers, 2.54 mm pitch,
  rows 20.32 mm apart, 50.8 x 22.9 mm) and pin names as published by PCBcupid
  (<https://learn.pcbcupid.com/boards/glyph-s3/pinouts>), checked against the UGV Glyph controller project's footprint: all 28 pads
  match within 0.01 mm, with 1.0 mm drills and the same GPIO on each pad (a comparison with that project, not with a
  physical board). The UGV repository has no licence file, so no file was copied from it. Pad names are the vendor
  header positions used in IF-HARDWARE.
- Other symbols and footprints come from the KiCad standard libraries.

## Not verified

- No hardware was available. The Glyph footprint matches the UGV project but was not tried on a physical board. The TFT module pin order (1 VCC, 2 GND, 3 CS,
  4 RESET, 5 DC, 6 SDI, 7 SCK, 8 LED, 9 SDO, 10 to 14 touch) and the HW-465 output polarity are from documents, not
  measured. ELEC-02, ELEC-04 and ELEC-06 should confirm them on the bench.
- The laser-etch process on this layout (1.0 mm tracks, 2.0 mm pads) follows the UGV board but has not been run on
  a coupon here (G20).
- Part heights against the enclosure.
