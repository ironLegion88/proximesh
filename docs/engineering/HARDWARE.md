# Hardware, power, GPIO and storage

Current engineering context derived from the reviewed archive, 2026-12-06. Baseline `e768de90d778c6c234ebf7894ed15da9180b4a33`. Source IDs in PROVENANCE.md. Existing implementation facts refer to that baseline, not future code.

## Hardware authority and availability
Source S07 workbook, exact rows extracted into the private archive inventory register; user statements in S05/S12 supersede earlier estimates. Quantity is reported available, not independently counted. See S08 photographs (companion). Original S03 estimate ₹73,000.90, acquired workbook ₹55,544.90 (difference ₹17,456); both include two previously owned BU03 and exclude unpriced SWD probe/lab stock. Not verified expenditure. Alternative compatibility-reviewed `ProxiMesh_Complete_BoM.xlsx` located in prior retrieval but exact bytes not available; earlier ₹69,124.33 estimate is not authoritative. Do not order from obsolete BoM blindly.

| Component | Qty | Constraint |
|---|---:|---|
| Glyph S3 Standard | 11 | 8 MB flash, no PSRAM, 512 KB nominal SRAM and 20 exposed GPIO per prior vendor review S15; verify exact revision |
| Qorvo DWM3001CDK / BU03-Kit | 4 / 2 | Mixed ranging unverified; Qorvo nRF52833 / DW3110, not bare SPI radio |
| LG INR18650MJ1 3400 mAh | 18 | Check condition, protection, appropriate topology/charger |
| HW-465A 5 V UPS | 6 | Validate load, charging, protection, switchover, 5 V rail and thermal behavior |
| TFT/OLED | 9 | TFT 2.4 in SPI 240×320, actual controller, variant distribution and touch unknown |
| TDT 3S 11.1 V 10 A BMS | 2 | Candidate vehicle protection; not approved wiring |
| TB6612FNG | 4 | Check battery maximum and stall current against limits |
| N20 12 V 200 RPM encoder | 4 | DB21 geared motor alternative; ratings/count unresolved |
| 3S1P pack | 2 | Workbook 2600 mAh vs linked 2500 mAh/no-BMS description; verify actual |
| XL6009 modules / LM2596 fixed 5 V | 4 / 2 | Actual topology and load suitability unverified |
| 22 AWG wire / PETG+ white | 1 kit / 2 spools | Lab tools and printer available as reported |
| Perfboards / breadboards | 10 / 3 | 15×20 cm listed for perfboard |
| Female / male 40-pin headers | 24 / 10 | 2.54 mm |
| 2-pin screw terminals | 30 | 5.08 mm |
| 470 µF capacitor packs | 2 | 3 pieces per pack |
| SWD probe / switches / buttons | 1 / 11 / 30 | Probe listed STM32, verify Qorvo debug compatibility |
| JST kit, resistors, capacitors, wires, full-size SD modules | available | Exact quantities unspecified |

## Glyph board constraints
Prior vendor review S15 identified SPI SCK35/MOSI36/MISO37, I2C SDA4/SCL5, UART0 TX43/RX44, UART1 TX17/RX18, onboard LED21; these are reference assignments, not approved design pinout. Verify board, reserved/strap pins, power and peripheral mux. Glyph onboard battery charger/power switching/measurement provisions make dedicated UPS optional per load; compare onboard vs external HW-465A architecture. Do not connect both chargers to same battery without verifying circuit, isolation and power path. Do not infer stable current ratings from retailer claims. Validate battery protection, charger chemistry, connector polarity, maximum fully charged pack voltage, load transients, motor stall current, thermal/ground return and USB backfeed. Vehicle power distinct from node power. Use common ground only where interface requires and power topology permits.

TFT full RGB565 framebuffer 240×320×2 = 153600 bytes (150 KiB, ~29% nominal SRAM before reserved memory); no PSRAM. Partial buffering candidate, not selected driver. Budget actual heap/stack/queues, firmware partitions, update slots, peripheral timing and SPI contention.

## Storage decision
No mandatory removable storage. Small configuration, calibration and identity in bounded nonvolatile storage; runtime queues and tables in RAM; laptop captures full experimental telemetry/replay. File sharing optional if flash, RAM and timing permit. 128 KiB data is 1.56% of 8 MiB nominal flash, not automatically 128 KiB RAM; actual partition map, image size, cache stalls during writes, wear and latency determine feasibility. Host-streamed bounded chunks could demonstrate bulk transfer without persistent embedded storage (not standalone file sharing). Gated messages, telemetry/commands, multi-hop and routing recovery remain core. Optional selected nodes may use SD for disconnected logging or persistent bulk storage. Store-carry-forward is a research suggestion only. No final SD reader, card format or filesystem selected.

S08 `IMG_20261206_113953629.jpg`: 2.4-inch 240×320 SPI V1.3 rear board, SD socket and separate SD_SCK/MISO/MOSI/CS; likely full-size, physically confirm. Touch header exists but apparent U1 footprint unpopulated, so no touch guarantee. TFT and SD may share bus if signal levels, CS and MISO tri-state compatible (additional CS, shared bus bandwidth); external standalone reader full-size, optional passive adapter if suitable. Physical buttons baseline. Other photos: 114012924 yellow gearbox, 114027132 N20-style encoder motor, 114045256 packaged R258396 yellow gearbox, 113819053 HW-465-family UPS, 113900361 DSN6000AUD underside, 113910423 converter top two inductors/pot. Visible markings do not establish ratings or electrical behavior. Verify controller, logic levels, mechanical dimensions and exact connector footprint before design.

## Deployment accounting
Candidate 4 references (Q1/Q2, BU03 B1/B2), Q3 UGV, Q4 car; 3 communication-only nodes. Preferred shared UGV ESP bridge uses Sanchak's board, not inventory. 4 reference Glyph + 1 car spatial Glyph + 3 relay Glyph + optional separate car controller = 9 of 11; two development/spares. Dedicated bridge fallback uses another board. Separate complete node fallback uses another board. Six UPS insufficient for nine external-powered modules; onboard battery alternative unverified. Coordinator/gateway roles on existing nodes. Role allocation conditional, not final wiring or permanent IDs.

## UGV carrier exception (S19 / F3)
Generic Glyph defaults are not UGV wiring. `UGV/firmware/src/pins.h` assigns motor PWM including 43/44, I2C14/16, J6 17/18 and LEDs36/37; GPIO35 is spare expansion, not free by assumption. No new peripheral on UGV Glyph; reuse actual existing Jetson link. Do not transpose these pins to standalone ProxiMesh. UGV uses a 4 MB configured flash layout regardless of physical board capacity. See UGV-INTEGRATION.

## Since the baseline (2026-12-08)
Bench facts, recorded in detail in the component docs. The inventory table above is the archive's and has not been recounted.
- DWM3001CDK, four boards: arrived blank, flashed with the stock DW3_QM33_SDK 1.1.1 CLI image; one tag ranges three anchors (one-to-many, 200 ms blocks) and every board starts its saved role at power-up (`host/uwb/BENCH-CHECKLIST.md`, section 1).
- BU03-Kit, two boards: stock firmware V1.0.0, set up as an anchor/tag pair. UART2 confirmed on the bench (range in mm, sum-modulo-256 checksum, 10 frames per second) with the anchor's PA2 read on a Glyph GPIO44 (`host/uwb/README.md`). Each kit needs a USB port that can supply 500 mA.
- Glyph S3: the ESP-IDF v6.1.1 node, coordinator and car firmware run on the boards. On the car controller board the car reads its BU03 on GPIO8 (UART1 RX) and drives the left DRV8833 from GPIO43/44 (UART0's pads, free because the console uses native USB), which differs from the debug use of 43/44 in IF-HARDWARE 4.2 (`apps/car/README.md`, `hardware/pcb/car-controller/README.md`).
- Node carrier PCB rev B (2.8 in touch TFT, keys board, HW-465 UPS input) replaces rev A (`hardware/pcb/node-carrier/`, keys board in `hardware/pcb/node-keys/`); not fabricated.
- Car controller PCB rev A (Glyph S3, two 16-pin DRV8833 modules, three MP1584 bucks for 5 V and a 10 V rail per side, battery input without a fuse, kill and battery sense, four encoder headers, BU03 port) fits the demo car deck (`hardware/pcb/car-controller/`); not fabricated.
