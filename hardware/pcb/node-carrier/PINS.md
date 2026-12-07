# Node carrier pin map

Source: the standalone-node pin budget in
[`IF-HARDWARE.md` section 4.1](../../../docs/engineering/plan/interfaces/IF-HARDWARE.md) (IF-12, status PROPOSED).
The carrier wires exactly the GPIOs that table assigns to the carrier's peripherals. Nothing here is a new
proposal except where a row says so. The firmware lanes must adopt this map before the board is built; if the
interface table changes, this file and the schematic change with it.

Strapping pins GPIO0, 3, 45 and 46 and the USB pins GPIO19 and 20 are not used. GPIO0, 3, 45 and 46 are not
exposed on the Glyph S3 header at all.

## Glyph S3 pins used

"Glyph pin" is the vendor header position (IF-HARDWARE numbering): pins 1 to 12 are the 1x12 row, pins 13 to 28 are
the 1x16 row. The carrier footprint uses the same pad names.

| GPIO | Glyph pin | Carrier signal | Dir | Goes to | Notes |
|---|---|---|---|---|---|
| 2 | 4 | BTN_A | in | SW1 to GND | Active low, internal pull-up. RTC-capable, so it can wake from deep sleep |
| 6 | 5 | BTN_B | in | SW2 to GND | Active low, internal pull-up. RTC-capable |
| 7 | 6 | TFT_BL | out | TFT header pin 8 (LED) | LEDC PWM into the module's backlight transistor. Confirm the base drive in ELEC-06 |
| 8 | 7 | UWB_RST | out | UWB port pin 6 | Open drain, active low. Optional: leave unwired on the kit side if its reset pin is not reachable |
| 9 | 8 | STATUS_LED | out | R1 (330 R) then D1 to GND | The one status LED. Active high |
| 13 | 17 | TFT_CS | out | TFT header pin 3 | |
| 14 | 18 | TFT_DC | out | TFT header pin 5 | |
| 15 | 19 | TFT_RST | out | TFT header pin 4 | |
| 17 | 21 | UART1 TX | out | UWB port pin 4 (to the UWB RX) | No ROM boot output on this pin |
| 18 | 22 | UART1 RX | in | UWB port pin 5 (from the UWB TX) | Confirm the UWB TX direction on the bench (UWB-04, ELEC-04) |
| 35 | 23 | SPI MOSI | out | TFT header pin 6 | Changed from the interface table's labels, see "Decisions for the firmware lanes" |
| 36 | 24 | SPI SCK | out | TFT header pin 7 | Changed from the interface table's labels, see "Decisions for the firmware lanes" |
| 37 | 25 | SPI MISO | in | TFT header pin 9 | TFT SDO. The SD socket on the TFT module is not wired |

Power and ground pins used: 3V3 (pins 14 and 15, same net), GND (pins 16 and 28), 5V (pin 10). Not used: RST
(13), EN (11), BAT (12). Pin 12 (BAT) stays free because the Glyph's own charger owns the cell; the UPS board
feeds the 5V pin instead (see below).

## Glyph pins left free

| GPIO | Glyph pin | Why free |
|---|---|---|
| 1 | 3 | VBAT_SENSE through the Glyph's own divider (MSR). Nothing on the carrier may drive it |
| 4, 5 | 2, 1 | Reserved for GLINK I2C (IF-HARDWARE) |
| 10 | 9 | Spare ADC (UWB rail or external battery sense) |
| 16 | 20 | SD_CS. The TFT module's SD socket is not wired in this revision |
| 43, 44 | 27, 26 | UART0 debug. Left free on the Glyph header; no carrier header in this revision |
| 19, 20 | (USB-C) | Native USB, not on the header |

## Connectors

| Ref | Connector | Pin | Signal |
|---|---|---|---|
| J1 | UWB port, JST-XH 6P (IF-HARDWARE 4.5) | 1 | GND |
| | | 2 | VUWB: the +5V rail after D2 (UPS or USB). The BU03-Kit 5V pin and the DWM3001CDK J10 5V can use it; 3V3 kits ignore it |
| | | 3 | 3V3 |
| | | 4 | UART1 TX (ESP32 to UWB RX), 3.3 V |
| | | 5 | UART1 RX (UWB TX to ESP32), 3.3 V |
| | | 6 | UWB_RST |
| J2 | TFT header, 1x14 female 2.54 mm | 1 VCC (3V3), 2 GND, 3 CS, 4 RESET, 5 DC, 6 MOSI, 7 SCK, 8 LED, 9 MISO, 10 to 14 not connected | module silkscreen order of the 2.4 in 240x320 SPI TFT V1.3; the touch pins are not wired |
| J3 | UPS input, JST-XH 2P | 1 | UPS+ (about 5 V) |
| | | 2 | GND |

D2 (1N5819 Schottky) joins UPS+ to the Glyph 5V pin, so the Glyph's USB-C cannot back-feed the UPS board and either
source can power the node. The UWB kit uses the same UART header for the BU03-Kit (3.3 V logic, VCC from pin 2 or
3, GND) and, through the B02 harness, for the DWM3001CDK's J10 UART; the DWM3001CDK has its own USB, so the
carrier gives it a harness connection only, not a mounting position.

## Decisions for the firmware lanes

- GPIO35 is MOSI and GPIO36 is SCK. IF-HARDWARE lists them the other way round (the Glyph's silkscreen labels) and
  notes that the ESP32-S3 IOMUX-native assignment is swapped ("decide before PCB freeze"). The carrier takes the
  IOMUX-direct assignment, which also lets the TFT header's MOSI, SCK order match the Glyph's pad order on a
  single copper layer. Firmware sets SPI MOSI = 35, SCK = 36, MISO = 37. Update the interface table to match.
- UWB_RST (GPIO8) and the TFT backlight (GPIO7) are optional; the carrier wires them so no board change is
  needed if they are used.
- TFT_DC (GPIO14) and TFT_RST (GPIO15) cross on the TFT header. On one copper layer that crossing is a wire link
  (W1), which is why the interface pin numbers are kept as they are.
