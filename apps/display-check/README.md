# Display check

Bench bring-up for the node's 2.8 in SPI TFT (ILI9341) with its XPT2046 touch controller on a Glyph S3, and for the
keys board on the rev B node carrier. It is a test app, not node firmware.

## What it does

1. Probes three wirings and keeps the first whose display answers (power-mode readback 0x9C after display-on):
   the [node carrier rev B](../../hardware/pcb/node-carrier/PINS.md), then the jumper bench wiring, then the jumper
   wiring with SCK and MOSI swapped. The carrier wiring is tried first because it never drives a pin that the
   jumper wiring uses as an output.
2. Runs the display at 40 MHz, logs the time for a full-screen fill and draws colour bars, the board's MAC and the
   wiring found.
3. Reads the touch controller by bit-banged SPI and shows the raw values; a press draws a dot (uncalibrated).
4. Drives KEYS_REF high, reads the keys ladder on GPIO10 and names the key, and blinks the status LED. This is only
   meaningful on the carrier with the keys board fitted.

Logs go to the Glyph's native USB port.

## Wiring

| TFT pin | Carrier rev B | Jumper bench test |
|---|---|---|
| 1 VCC, 2 GND | 3V3, GND | 3V3, GND |
| 3 CS, 4 RESET, 5 DC | D13, D14, D15 | D13, D14, D15 |
| 6 SDI | D16 | MO (GPIO36) |
| 7 SCK | D17 | SCK (GPIO35) |
| 8 LED | D18 | D16 |
| 9 SDO | SCK (GPIO35) | MI (GPIO37) |
| 10-14 T_CLK, T_CS, T_DIN, T_DO, T_IRQ | A2, A6, A7, A8, A9 | A2, A6, A7, A8, A9 |

## Build and flash

```
idf.py -C apps/display-check build
idf.py -C apps/display-check -p <port> flash monitor
```

## Bench result (jumper wiring)

On a Glyph S3 wired with jumpers: the jumper wiring was found (SCK GPIO35, MOSI GPIO36), the power-mode register
read 0x9C, a full-screen fill took 37 ms at 40 MHz, and the touch controller answered with idle values (x 4095,
z1 0). RDID4 reads 0 on this module, so the check does not rely on it. A touch press, the carrier wiring and the
keys board have not been tested yet.
