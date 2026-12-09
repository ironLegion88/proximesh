# Node carrier rev B pin map

Glyph pins are the vendor header positions used in IF-HARDWARE: pins 1-12 are the left row (antenna end first),
pins 13-28 the right row (pin 13 at the USB end). Pad labels are as printed on the Glyph.

## Glyph S3 pins used

| GPIO | Glyph pin | Pad label | Signal | Goes to |
|---|---|---|---|---|
| 5 | 1 | SCL | KEYS_REF | J4 pin 1. Driven high by firmware; supplies the keys ladder's 10 k pull-up |
| 4 | 2 | SDA | STATUS_LED | J4 pin 2, the keys board LED (active high, 330 R on the keys board) |
| 2 | 4 | A2 | T_CLK | J5 pin 1, TFT pin 10 |
| 6 | 5 | A6 | T_CS | J5 pin 2, TFT pin 11 |
| 7 | 6 | A7 | T_DIN | J5 pin 3, TFT pin 12 |
| 8 | 7 | A8 | T_DO | J5 pin 4, TFT pin 13 |
| 9 | 8 | A9 | T_IRQ | J5 pin 5, TFT pin 14 (active low) |
| 10 | 9 | A10 | KEYS | J4 pin 4, the keys ladder (ADC1 channel 9) |
| 13 | 17 | D13 | TFT_CS | J2 pin 3 |
| 14 | 18 | D14 | TFT_RST | J2 pin 4 |
| 15 | 19 | D15 | TFT_DC | J2 pin 5 |
| 16 | 20 | D16 | TFT_MOSI | J2 pin 6 (TFT SDI) |
| 17 | 21 | D17 | TFT_SCK | J2 pin 7 |
| 18 | 22 | D18 | TFT_BL | J2 pin 8 (TFT LED, backlight) |
| 35 | 23 | SCK | TFT_MISO | J2 pin 9 (TFT SDO) |
| 37 | 25 | MI | UWB_RST | J1 pin 6 |
| 44 | 26 | RX | UWB_RX | J1 pin 5 (from the UWB kit's TX) |
| 43 | 27 | TX | UWB_TX | J1 pin 4 (to the UWB kit's RX) |

Power: VB (pin 10) is the 5 V rail, fed from the UPS through D2 or from USB-C. 3V3 (pins 14, 15) feeds J2 pin 1 and
J1 pin 3. GND (pins 16, 28) is the pour.

Free: GPIO36 (pin 24, "MO"). Never connected: GPIO1 (pin 3, A1, the Glyph's own battery sense). No pad: EN, BAT,
RST (pins 11-13).

## Firmware notes

- The display SPI runs through the GPIO matrix: SCK 17, MOSI 16, MISO 35, CS 13, DC 15, RST 14, backlight 18. The
  ILI9341 ran at 40 MHz this way on the bench (on other pins).
- The touch controller (XPT2046) is on its own pins and is read by bit-banged SPI, as in `apps/display-check`.
- Drive KEYS_REF (GPIO5) high before reading KEYS. With it low, every read looks like OK pressed.
- KEYS volts with KEYS_REF at 3.3 V: OK 0, UP 0.60, DOWN 1.06, BACK 1.65, none 3.3.
- The UWB port uses GPIO43/44, which are UART0's default pins. A node that uses J1 must keep its console on
  USB-Serial-JTAG and use UART1 on 43/44. The ROM bootloader still prints its banner on GPIO43 at every reset.

## Differences from the jumper bench test

The jumper test (Glyph AD:F0, `apps/display-check`) wired the TFT for easy jumpering. Rev B moves four lines so each
header pin faces the Glyph pin that drives it:

| Signal | Jumper test | Rev B |
|---|---|---|
| TFT SCK | GPIO35 (SCK) | GPIO17 (D17) |
| TFT MOSI | GPIO36 (MO) | GPIO16 (D16) |
| TFT MISO | GPIO37 (MI) | GPIO35 (SCK) |
| TFT backlight | GPIO16 (D16) | GPIO18 (D18) |
| Status LED | GPIO17 (D17) | GPIO4 (SDA) |
| UWB reset | GPIO18 (D18) | GPIO37 (MI) |
| Keys ladder supply | 3V3 | GPIO5 (SCL) |

CS, RESET, DC, the five touch lines and KEYS are unchanged.
