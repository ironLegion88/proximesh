# Node and car-controller pin budgets, power trees, current budget, connector standard, UWB kit interface

Status: **PROPOSED — not approved.** Interface index IDs: IF-12. Defining tasks: ELEC-08, VEH-03.

This contract is a planning proposal consolidated from the design investigations for the master implementation plan. It becomes binding only when its defining task is reviewed and merged, and the governing decisions in [registers/decisions.json](../registers/decisions.json) are approved. Field sizes are sizing estimates until golden vectors exist. Decision references (ED-xx) point to the consolidated engineering decisions; the decision register is authoritative. Words such as VERIFIED, REPORTED, DERIVED and RECOMMENDATION keep their evidence meaning from the investigation notes. Nothing here is implemented.

## 4. PROPOSED interface tables

### 4.1 Standalone node pin budget (PROPOSED — not UGV wiring; do not transpose UGV `pins.h`)
Header position uses the vendor PDF numbering. Needs verification on the actual board revision before any wiring.

| GPIO | Vendor pin | PROPOSED function | Dir | Notes / verification |
|---|---|---|---|---|
| 1 | 3 (A1) | VBAT_SENSE (MSR divider) | AI | ADC1. Internal divider when MSR closed; don't drive; ratio to calibrate. If option (B), leave MSR open and use GPIO10. |
| 2 | 4 (A2) | BTN_A (active low, internal pull-up, optional 100 nF) | I | RTC-capable → deep-sleep wake. |
| 4 | 2 | I2C SDA (GLINK) – optional | I/O | Reserve; GLINK pin mapping to verify. Usable as ADC if I2C unused. |
| 5 | 1 | I2C SCL (GLINK) – optional | O | as above |
| 6 | 5 (A6) | BTN_B | I | RTC-capable. |
| 7 | 6 (A7) | TFT_BL (PWM → module LED/Q1) | O | LEDC PWM; confirm Q1 base drive current. Tie to 3V3 if PWM not needed. |
| 8 | 7 (A8) | UWB_RST (open-drain, active low) – optional | O | CDK reset on J10? / BU03-Kit NRST pin 24 — verify reset pin access and level. |
| 9 | 8 (A9) | STATUS_LED_EXT (via resistor) – optional | O | Onboard LED21 may be hidden in enclosure; or light-pipe GPIO21. |
| 10 | 9 (A10) | SPARE_ADC (ext. VBAT sense in option B / UWB rail monitor) | AI | ADC1. |
| 13 | 17 | TFT_CS | O | Pull-up 10 k so TFT deselected at boot (optional). |
| 14 | 18 | TFT_DC | O | |
| 15 | 19 | TFT_RST | O | Could tie to EN/RC to save a pin. |
| 16 | 20 | SD_CS – optional | O | 10 k pull-up to 3V3 mandatory if SD socket fitted with card; else NC. |
| 17 | 21 | UART1 TX → UWB RX | O | No ROM boot output on this pin. |
| 18 | 22 | UART1 RX ← UWB TX | I | Confirm UWB TX direction (J10 pin 8/10 ambiguity; BU03 PA2). |
| 35 | 23 | SPI MOSI (IOMUX-direct) | O | DECIDED for the node carrier PCB (hardware/pcb/node-carrier/PINS.md): GPIO35 = MOSI. The Glyph silkscreen labels GPIO35 as SCK, so firmware follows PINS.md, not the silkscreen. |
| 36 | 24 | SPI SCK (IOMUX-direct) | O | DECIDED for the node carrier PCB: GPIO36 = SCK. The Glyph silkscreen labels GPIO36 as MOSI; firmware follows PINS.md. Route the clock and data through the GPIO matrix or IOMUX as the SPI driver requires. |
| 37 | 25 | SPI MISO (decided with 35/36 for the PCB) (TFT SDO + SD MISO) | I | Needed to read TFT ID and for SD; check ILI9341 SDO tri-state when CS high. |
| 43 | 27 | UART0 TX – debug/expansion header only | O | Emits ROM boot log at reset; nothing safety-related. |
| 44 | 26 | UART0 RX – debug/expansion | I | |
| 21 | (internal) | Onboard LED | O | Not on header. |
| 19/20 | (USB-C) | Native USB CDC/JTAG (console, flashing) | — | Not on header. |
| 0/3/45/46 | (not exposed) | Strapping | — | No carrier risk. |

Headline: minimum need 11 GPIO (UART 2, SPI 3, CS/DC/RST 3, buttons 2, battery 1); full proposal 17 of 20 used, 3 spare (10, 43, 44) plus optional I2C. Conflicts/verification: GPIO1 owned by MSR; SPI label/IOMUX mismatch; TFT/SD MISO sharing; EN (pin 11) semantics (regulator enable vs reset — vendor text says reset); GPIO35–37 free only on quad-SPI module variants (confirm MINI-1-N8 marking/revision on each board); ADC2 (GPIO11–20) unusable for analogue with Wi-Fi active → all analogue on GPIO1–10.

### 4.2 Car controller pin budget (PROPOSED; 2WD, one TB6612)
| GPIO | Function | Notes |
|---|---|---|
| 13 | TB6612 PWMA | 10 k pull-down |
| 14 | AIN1 | pull-down |
| 15 | AIN2 | pull-down |
| 16 | PWMB | pull-down |
| 17 | BIN1 | pull-down |
| 18 | BIN2 | pull-down |
| 8 | STBY | 10 k pull-down; default off |
| 4/5 | Encoder L A/B (PCNT) | 3.3 V encoder supply so outputs are 3.3 V-safe (verify encoder works at 3.3 V) |
| 6/7 | Encoder R A/B (PCNT) | |
| 2 | E-STOP_SENSE / ARM button | pull-up |
| 1 | VBAT (controller cell, MSR) | ADC1 |
| 10 | VMOTOR_SENSE (divider) | ADC1; size divider for ≤ 5.5 V (car power option CP2) or ≤ 13 V (CP1) |
| 9 | Status LED / buzzer | optional |
| 35/36/37 | free (optional small display) | |
| 43/44 | debug UART0 (no motor signals) | |
4WD variant: drive the second TB6612's inputs in parallel with the first (same 7 lines), keep encoders on one wheel per side.

### 4.3 Power trees (PROPOSED)
**Node option A (preferred, gated by G07)**
```
USB-C (Glyph; charge + program) ─► Glyph charger IC (unknown) ─► BAT net
18650 MJ1 ─► 1S protection board ─► node switch (inventory) ─► Glyph BAT header pin 12 (or JST)
                                                     ├─► DWM3001CDK battery connector VBAT ─► CDK DCDC ─► 3V3 (Qorvo nodes)
Glyph power path ─► Glyph 3V3 regulator (900 mA peak) ─► ESP32-S3, TFT VCC (J1 per ELEC-06), BU03-Kit 3V3 pins 19/21 (BU03 nodes)
BAT net ─► MSR divider ─► GPIO1
Rules: UWB-kit USB ports unplugged while on node cell unless back-feed/charger checks pass; Glyph slide switch left ON, carrier switch is the operator power switch (verify topology).
```
**Node option B (fallback for UWB nodes)**
```
USB-C (HW-465A, input only, 5 V) ─► HW-465A charger ─► 2× MJ1 in parallel (matched) ─► (protection?) ─► boost ─► diode-OR ─► UPS+ ≈ 5 V (measure)
UPS+ ─► series diode ─► Glyph USB/5V pin 10 ─► Glyph 3V3 ─► ESP32-S3, TFT
UPS+ ─► series diode ─► DWM3001CDK J10 5 V (VRPI) or micro-USB  |  BU03-Kit 5V pin 20
Cell+ ─► divider ─► GPIO10
Rules: Glyph JST/BAT empty; do not plug Glyph USB-C while on UPS unless back-feed test passes.
Series diode (DECISION 2026-12-09): 1N5819 Schottky, about 0.3 V drop. None is in the lab, so the build fits a 1N4740A–1N4756A (10–47 V Zener) forward-biased, band toward the load, as a plain silicon diode: about 0.9 V drop, so the load sees about 4.1 V. Never 1N4728A–1N4734A: their 3.3–5.6 V breakdown is at or below the 5 V rail and would pass USB power backwards.
```
**Car (power option CP2, provisional)**
```
Motor domain:  HW-465A (2× MJ1) UPS+ 5 V ─► fuse (TBD) ─► latching E-stop ─► VM bus (470 µF 25 V + 100 nF at driver) ─► TB6612 VM ─► 2× N20
Logic domain:  controller Glyph + own 18650 (option A) ─► 3V3 ─► TB6612 VCC, encoder VCC
Ground:        joined once at the TB6612 module (star)
Spatial node:  standard node on the car, own cell, no wired connection
CP1 alternative: 3S pack ─► (TDT BMS if pack has none) ─► fuse ─► E-stop ─► VM (≤12.6 V); LM2596 5 V ─► series diode (as node option B) ─► Glyph 5V pin; requires 3S charger.
```

### 4.4 Per-node current budget (at 3.3 V unless noted; ranges reflect uncertainty)
| Load | Average | Peak | Basis |
|---|---|---|---|
| ESP32-S3 (ESP-NOW receive-listening, CPU active 160–240 MHz) | 110–160 mA | 355 mA (TX burst) | VERIFIED peaks (ESP32-S3 datasheet current table: 355 mA TX at 802.11b 1 Mbps, 95 mA RX); average ASSUMPTION (95 mA RX at idle CPU + CPU load) |
| DWM3001CDK (module + nRF52833 + J-Link OB + LEDs) | 40–90 mA | ~150–180 mA start-up | ASSUMPTION using the BU03 module datasheet currents (same DW3000 family) + REPORTED 10–15 mA for the J-Link OB (Qorvo community forum) |
| BU03-Kit (BU03 + STM32 + LEDs + bridges idle) | 60–110 mA | ~200 mA | VERIFIED module currents (BU03 module datasheet, p. 7); kit overhead ASSUMPTION |
| TFT logic + backlight | 30–90 mA | ~100 mA | ASSUMPTION (measure in ELEC-06) |
| Glyph LEDs, divider, quiescent | 2–5 mA | — | ASSUMPTION |
| **Qorvo node total** | **≈180–345 mA** | ≈ 600 mA coincident | Glyph 3V3 sees ≈ 450 mA peak if CDK on VBAT |
| **BU03 node total** | **≈200–365 mA** | ≈ 650 mA | all via Glyph 3V3 in option A → check regulator |
| **Relay node (Glyph + TFT)** | **≈140–255 mA** | ≈ 460 mA | |

Runtime (option A, single MJ1): usable ≈ 2400–2900 mAh (70–85 % of 3400 mAh nominal, cut-off ≈ 3.4–3.5 V for regulator headroom; ASSUMPTION) → **≈ 7–16 h**; pessimistic 50 % capacity (unknown cell history) at 365 mA → ≈ 4.7 h. Option B (2 cells, boost η ≈ 0.85 ASSUMPTION, battery current ≈ 1.6 × 5 V-rail current) → ≈ 10–17 h. Both exceed the 30 min target by ≥ ~9×; **runtime is not the binding constraint — peak current, brown-out, protection and charging behaviour are.** Charge time with the Glyph charger is unknown (e.g., 7–8 h at 500 mA, ~17 h at 200 mA: ASSUMPTION) → plan overnight charging.

### 4.5 Connector and mounting standard (B06, PROPOSED)
| Interface | Connector | Pinout |
|---|---|---|
| Cell → carrier | 18650 holder leads → protection board → 2-pin keyed (JST-XH if lab kit has it) or 5.08 mm screw terminal | 1 BAT+, 2 BAT− ; polarity silkscreened |
| UWB port (carrier side) | 1×6 keyed, 2.54 mm (JST-XH 6P preferred) | 1 GND, 2 VUWB (jumper: node VBAT or 5 V_UPS), 3 3V3, 4 TX (ESP→UWB), 5 RX (UWB→ESP), 6 UWB_RST (open-drain) |
| B02 harness CDK | 2×13 female on J10 → UWB port; VBAT lead to CDK battery connector (option A) | pins from QSG after ELEC-04 |
| B02 harness BU03 | 2×20 DIP rows (33.02 mm) female → UWB port | 3V3 19/21, GND 16/22, PA2 30, PA3 31, NRST 24 (verify) |
| Display | 1×14 female 2.54 mm (module header) | as module silkscreen; touch pins NC |
| Glyph | 1×16 + 1×12 female 2.54 mm, rows 20.32 mm apart | vendor pin order |
| Debug/expansion | 1×4 2.54 mm | GND, 3V3, GPIO43 TX, GPIO44 RX |
| Vehicle power | 2-pin 5.08 mm screw terminals (inventory, "≥5 A") | VM+/VM−, E-stop loop |
| Motor + encoder | motor's own 6-pin lead → adapter to JST-XH 6P | M1, M2, ENC VCC, GND, A, B (identify by measurement; do not assume colours) |
| Mounting | M3 holes 4.5 mm from edges; no non-GND copper within 4 mm of holes (UGV precedent); same hole pattern on perfboard and PCB; enclosure base 1/4"-20 nut pocket | |

### 4.6 UWB kit physical interface summary
| Item | DWM3001CDK | BU03-Kit |
|---|---|---|
| Size | 55 × 43 mm PCB (VERIFIED by caliper; not published); module 27.1 × 19.13 mm; 3 mm holes REPORTED | 64.5 × 35.56 mm PCB without the antenna overhang; two mounting holes, centres 15.2 mm from the USB-C edge and 5.9 mm in from each long edge (VERIFIED by caliper; hole diameter about 3 mm, ASSUMPTION from a photo) |
| USB | 2× micro-USB (J-Link OB, nRF USB) | 2× USB-C; roles reported both ways: the vendor tutorial, FAQ and legacy README put AT commands and the bootloader on "TTL" (CH340) and CmdM ranging records on "USB" (STM32 VCP), the kit specification (p. 9) the reverse. UWB-04 identifies each port by USB identity before use |
| Host header | J10, 26-pin RPi-compatible; UART pins 8/10 (REPORTED, direction to verify); UART enable via CLI `UART 1` (REPORTED) | 2×20 DIP; UART1 TX1/RX1 pins 6/7; USART2 PA2/PA3 pins 30/31 (v0.4 used PA2 output) |
| Power in | USB, J10 5 V (VRPI), battery connector (VBAT) → DCDC; charger presence conflicting (Qorvo kit product page vs Zephyr board page) | USB-C, 5V pin 20, 3V3 pins 19/21; ≥500 mA supply |
| Logic | 3.3 V (ASSUMPTION; nRF52833 at 3V3) | 3.3 V (VIH 0.7·VDD) |
| Antenna | UWB + BLE antennas on module end; keep metal/components out from under antenna (REPORTED). The module overhangs a 43 mm edge by 9 mm, 20 mm wide and 3 mm thick (VERIFIED by caliper), starting about 4 mm from the micro-USB edge (ASSUMPTION from a scaled photo) | Ceramic UWB antenna overhangs the short edge opposite the USB-C ports by 9 mm, 13 mm wide and 3 mm thick (VERIFIED by caliper), centred (ASSUMPTION from a photo) |
| Debug | J-Link OB on board | STM32 SWDIO/SWCLK pins 17/18 (ST-Link usable) |
Universal carrier: one carrier with a common UWB port + per-kit harness/bracket (B02) is feasible; one PCB footprint accepting both kits is not recommended.

---
