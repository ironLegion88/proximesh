# Hardware bring-up strategy

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** Nothing here authorises flashing, battery wiring, fabrication or motion; each step runs only under the authorisations listed in [DECISION-BRIEF.md](DECISION-BRIEF.md) §3 and the gates in [registers/milestones.json](registers/milestones.json). Quantities and part details are REPORTED until ELEC-01 counts and inspects them.

## 1. Principles

1. **Record before changing.** Every board is identified (marking, serial, MAC, flash size, firmware version, calibration file) and its existing state archived before anything is erased or reconfigured. Qorvo calibration lives in NVM that a full erase wipes; BU03 configuration is archived before `SETCFG`.
2. **Read out before erasing.** Before any erase or reflash, flash, UICR or option bytes and any calibration region are read out and stored with SHA-256 hashes whenever readout protection allows. Where it does not, the bring-up record states that readout was impossible and the maintainer approves the erase explicitly (WORKFLOW: irreversible operations need human approval).
3. **Reversible before irreversible.** Restore paths are proven first, on one board before the other (BU03 factory hex via UWB-09), and no OTP is ever written on Qorvo boards (ED-15).
4. **USB power before batteries.** All characterisation starts USB-powered; batteries are connected only after G02 (inspection, OCV log, quarantine) and with protected cells, one charger per cell and a LiPo bag.
5. **Bench before motion.** The car runs wheels-off until G15 passes and the maintainer authorises motion (G16); UGV hardware is touched only with the UGV maintainer present.
6. **One variable at a time, with a record.** Each bring-up produces a dated record (board ID, firmware hash, procedure, raw output) under `hardware/records/` (or the evidence path chosen by EVAL-01); failures are kept.
7. **Agents prepare, the maintainer executes.** Procedures, scripts, parsers and analysis are prepared by producer sessions; hardware steps are executed or supervised by the maintainer, and outputs are analysed and reviewed independently.

## 2. Order of bring-up

| Step | What | Task | Gate | Needs |
|---|---|---|---|---|
| 1 | Inventory count, revision record, cell OCV log and quarantine, instruments check | ELEC-01 | G02 | Calipers, multimeter, Q25 instruments |
| 2 | Glyph identity and free heap after radio init (USB-powered) | ELEC-02, FW-01 | G03 | Docker IDF image (BLD-01) |
| 3 | TFT controller identification and SPI clock | ELEC-06 | G03 | — |
| 4 | ESP-NOW interop IDF 6.1 ↔ Arduino 2.0.17 at 1 and 6 Mbps, ≤250 B frames | NET-10 | G03 | Standalone board as Arduino peer (never the UGV) |
| 5 | Qorvo boards: J-Link connect, APPROTECT state, flash/UICR readout with hashes, erase, stock firmware, calibration reload, identity | UWB-02 | G04 | J-Link software, SDK binaries (UWB-01); maintainer approval for any erase without readout |
| 6 | Qorvo↔Qorvo stock baseline at 1/2/4 m, battery-responder test | UWB-03 | G04 | Tape, stands |
| 7 | BU03: port identification by USB identity, read-only AT inventory, stream capture (STM32 VCP CmdM + UART2) | UWB-04 | G04 | CH340 and ST VCP drivers |
| 8 | BU03↔BU03 baseline | UWB-05 | G04 | — |
| 9 | BU03 restore-path proof: shipped-image readout, then public-hex reflash on one board before the second (approval-gated) | UWB-09 | (ED-16) | STM32 UART bootloader tool; hashed public AT hex |
| 10 | UWB kit power and UART levels on a Glyph | ELEC-04 | G03/G04 | — |
| 11 | Charging characterisation (Glyph charger), HW-465A characterisation | ELEC-03, ELEC-05 | G07 | Battery approval after G02 |
| 12 | 60-minute combined-load node power run | ELEC-07 | G07 | Scope for 3V3 droop if available |
| 13 | Motor characterisation (bench supply, current limit) | VEH-01 | — | Bench supply |
| 14 | Perfboard node build and pre-power checks, 30-minute battery run | ELEC-09 | G19 | Fabrication approval |
| 15 | Car controller perfboard, firmware, bench safety (wheels off) | VEH-03, VEH-10, VEH-06 | G15 | Battery and fabrication approval |
| 16 | Lane runs at low speed | VEH-07 | G16 | Motion authorisation |
| 17 | Arena survey and instrument qualification | MECH-07, EVAL-13 | G12 | Venue (SYS-10) |
| 18 | UGV controller baseline and regression matrix (bench, wheels off) | BRG-03, BRG-07 | G17, G18 | UGV maintainer present |
| 19 | PCB coupons, rev A, bring-up (Configuration B) | ELEC-10…12 | G20–G22 | Laser rules (Q26), fabrication approval |
| 20 | Enclosure fit and enclosed ranging (Configuration B) | MECH-04, MECH-05 | G23 | Printer access |

Steps 2–4 and 5–9 run in parallel sessions on different days if bench time allows; steps 1 and 5 come first because they retire inventory and UWB risks earliest.

## 3. Per-board checklists

### 3.1 Glyph ESP32-S3 (each board; ELEC-02, FW-01)

1. Inspect; record board revision marking, module marking (expected ESP32-S3-MINI-1-N8, REPORTED), MSR pad state.
2. USB-C data cable; flash the smoke-test image built in the pinned container; log chip model and revision, flash size, PSRAM absence, MAC.
3. Log free internal heap and largest block before and after Wi-Fi + ESP-NOW initialisation.
4. Measure 3V3 at idle and during Wi-Fi TX bursts (scope if available).
5. Battery-sense pin: verify which GPIO the MSR divider reaches (GPIO1 REPORTED; Q23) before closing pads; MSR pad changes need maintainer approval.
6. Label G01–G11 and enter serial/MAC in the allocation register (SYS-05).

### 3.2 Display (ELEC-06)

Identify the controller (read ID), confirm logic level and backlight pin, run colour bars at increasing SPI clock until errors, record the stable clock, note SD socket wiring (X09 only) and TFT vs OLED counts (Q24).

## 4. UWB bring-up sequences

### 4.1 DWM3001CDK (each board; task UWB-02/03)
1. ESD precautions. Inspect; record module label/FCC ID/serial; keep the antenna area clear.
2. Connect micro-USB **J9** (J-Link) to the PC with a data cable. Expect the J-Link driver plus the J-Link CDC UART port. Accept a J-Link OB firmware update if prompted (Qorvo DWM3001CDK Quick Start Guide, QM33SDK-1.0.0, p. 2).
3. J-Link Commander or J-Flash Lite: device `NRF52833_xxAA`, SWD 4000 kHz, connect. Record the APPROTECT state.
4. **Readout before erase.** With APPROTECT off, read the full flash and UICR (J-Link Commander `savebin`, or `nrfjprog --readcode` / `--readuicr`) and store them with SHA-256 hashes in the bring-up record; boards are expected to ship blank (QSG), and the readout confirms or refutes that. With APPROTECT on, recover/unlock erases the device: record the state and obtain the maintainer's approval before continuing.
5. **Full chip erase** (only after step 4). Flash the pinned SDK binary: UCI for Qorvo One/Python tools, or CLI for text use. Power-cycle.
6. Move to **J20** (nRF USB): a CDC COM port enumerates. CLI: `stat` gives the version/build. UCI: device-info script.
7. Load calibration because erase wiped NVM: restore per-board values from the step-4 readout if any were present, otherwise `load_cal` with the DWM3001CDK file. Record antenna delay and which source was used.
8. Record identity: kit serial, J-Link S/N, MAC/short address, firmware hash, calibration file hash. Label Q1 to Q4.
9. Sanity range (two boards): Q2 `respf` (explicit PHY args), Q1 `initf` with the same args, LOS at 1.00/2.00/4.00 m, antennas facing, equal heights. Capture ≥300 rounds per point. Check status distribution, mean and std. Repeat with Q2 on a power bank to test the reported HFCLK-on-battery defect.

### 4.2 BU03-Kit (each board; task UWB-04/05, UWB-09)
1. Inspect; record PCB markings (e.g. kit "B426", module "K427/G419" as in vendor images) and any firmware label.
2. Identify each Type-C port by its USB identity, not its silkscreen: the vendor tutorial, FAQ and legacy README put the CH340 (WCH, AT commands and bootloader) on the port marked **TTL** and the STM32 virtual COM port ("STMicroelectronics Virtual COM Port", CmdM records) on the port marked **USB**, while the kit specification (p. 9) annotates them the other way round. Install the WCH driver if absent; the ST VCP driver may be needed (Ai-Thinker BU03 kit step-by-step tutorial, 2024-10-08, p. 6; Windows 10/11 may work with the in-box CDC driver, ASSUMPTION). Record which marking each identity has.
3. Read-only queries on the CH340 port at 115200 CR+LF: `AT`, `AT+GETVER`, `AT+GETCFG`, `AT+GETDEV`, `AT+GETUWBMODE`, `AT+GETMCUMODE`, `AT+GETWORKMODE`. Archive the outputs and the GBK boot log (note the historical "IIC Error 3", which is not an AT error). The existing v0.4 helper covers only part of this.
4. Do not change configuration until archived. Then set the pair to the documented 5-parameter form as needed (e.g. anchor `AT+SETCFG=0,1,1,1,1`; tag `AT+SETCFG=0,0,1,1,0`) and `AT+SAVE`. Note that SETCFG starts TWR immediately.
5. Capture anchor-0 `CmdM` records on the STM32 VCP port and UART2 frames (PA2 via a 3.3 V USB-TTL adapter or Glyph, common ground) simultaneously with `AT+DISTANCE` and the OLED at 1/2/3 m. Determine units, checksum rule, length byte and update rate.
6. (Approval-gated, UWB-09; one board first) Prerequisite: the public AT firmware hex downloaded and its SHA-256 recorded. BOOT0 + RESET puts the STM32 in the UART bootloader. Read option bytes and RDP. With RDP level 0, read out the full flash (`stm32flash -r` or STM32CubeProgrammer) and hash it before writing anything. If RDP blocks readout, record that and obtain the maintainer's explicit approval, because a shipped image that differs from the public hex could not be restored. Flash the public hex, compare the AT outputs with the step-3 archive, and touch the second board only after the first restores correctly. No custom build is flashed before this proof.

## 5. Power and battery bring-up (ELEC-03, ELEC-05, ELEC-07)

1. Prerequisite: G02 passed (cells inspected, OCV logged, quarantine applied, charging area and LiPo bag ready) and battery approval given.
2. Glyph charger: protected 18650 in a holder with keyed connector; monitor charge current and termination voltage (4.20 ± 0.05 V); check temperatures; verify no back-feed with every plug combination (USB only, battery only, both).
3. HW-465A (fallback): confirm the IC and protection thresholds, output voltage under load steps, switch-over behaviour when USB is removed.
4. Combined-load run (G07): Wi-Fi bursts + UWB ranging + TFT for 60 minutes without reset; 3V3 ≥ 3.1 V at peaks; battery sense within ±50 mV; runtime ≥ 2× target at pessimistic capacity.
5. Decision ED-29 recorded with the data; until then nodes run on USB power (power banks disclosed in any demonstration).

## 6. Car bring-up (VEH-01…VEH-08)

1. Motors on a current-limited bench supply: no-load and stall current, encoder counts per revolution, temperature after stall test (VEH-01).
2. Drivetrain and power decision (VEH-02, ED-34): 2WD, 5 V motor supply from a dedicated HW-465A if tests allow; 3S only with confirmed BMS and charger (Q41).
3. Controller perfboard with pull-downs on driver inputs, fuse, e-stop on the motor bus (VEH-03); firmware with arming and watchdog (VEH-10).
4. Bench safety, wheels off the ground (VEH-06, G15): drivers off at boot/reset/brown-out; motor disable ≤100 ms after expiry (T_stop) and wheel stop ≤300 ms (T_halt) in ≥20/20 trials; e-stop cuts the bus; stall detection; no overheating.
5. Motion authorisation (G16), then low-speed lane runs with stop-line repeatability (VEH-07), then coordinator integration (VEH-08).

## 7. UGV bench work (BRG-03, BRG-06, BRG-07)

- Only with the UGV maintainer present and regression criteria agreed in advance (G17).
- Wheels off the ground or motors disconnected; no change to Wi-Fi behaviour, GPIO, framework, partitions or motor control.
- Functional bridge tests first on a spare Glyph running the UGV firmware (BRG-06), then the regression matrix on the UGV controller (BRG-07): baseline, flag-off (byte-identical build), compiled-in disabled, enabled idle, representative load, saturation and faults.
- Host software opening the controller's USB port must not toggle DTR/RTS (reset risk RK11); J6 UART preferred.

## 8. Records

| Record | Content | Location (proposed) |
|---|---|---|
| Board record | Identity, revision, firmware hash, calibration hash, MAC, role | `hardware/records/boards/` |
| Bring-up record | Procedure version, raw console/capture output, result, deviations | `hardware/records/bringup/` |
| Readout record | Flash, UICR or option-byte images with SHA-256 hashes, or the reason readout was impossible and the approval to erase | Hashes in `hardware/records/readout/`; images kept in private evidence storage, because vendor firmware may not be redistributable |
| Battery log | Cell ID, OCV, condition, quarantine decision, charge cycles | `hardware/records/batteries/` |
| Safety test record | Gate, trials, measured latencies, approvals | `hardware/records/safety/` |
| Capability record | Tool version and verified operations | `docs/engineering/registers/tool-capabilities.json` |

Paths are proposals; EVAL-01 and ED-04 fix them before the first record is committed.
