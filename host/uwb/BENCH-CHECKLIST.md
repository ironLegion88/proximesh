# Bench checklist: stock UWB firmware

Run-sheet for the maintainer. Nothing here is automated; no tool in this repository opens a serial port or flashes a board for this checklist. Record every step in the bring-up record (HARDWARE-BRINGUP.md, tasks UWB-02 to UWB-05). Stop and ask if a step differs from what is written.

## 0. Before connecting anything
- A PC with the J-Link software, a terminal program and Python.
- Register at the vendor site and download the DWM3001CDK SDK release (the plan does not pin one; recording which release you got is part of the task). Open question Q20: the SDK contents, required toolchain and licence terms are unknown until you have it. Do not copy SDK files into this repository.
- Boards are reported to ship blank (Quick Start Guide); the plan says to read out flash and UICR with hashes before any erase (HARDWARE-BRINGUP 4.1 steps 3 to 5).

## 1. DWM3001CDK, four boards (when asked, connect one board at a time)
Connect: micro-USB **J9** (J-Link) to the PC for flashing; **J20** (nRF USB) for the serial console afterwards.

Needed: the SDK with a prebuilt CLI or UCI image for this board (CONFIRMED by the plan: "flash the pinned SDK binary: UCI or CLI"), J-Link Commander or J-Flash Lite, device `NRF52833_xxAA`, SWD 4000 kHz.

Flash (approval-gated: flashing is task UWB-02 with the FLASH approval): readout and hash, then erase, then write the image, then power-cycle. Afterwards `stat` on the CLI (or the UCI device-info script) shows the version. Reload calibration after the erase, because the erase wipes it.

CONFIRMED on the bench (four boards, DW3_QM33_SDK 1.1.1 image `Binaries/DWM3001CDK/DWM3001CDK-CLI-FreeRTOS.hex`):
- The boards arrived blank. J-Link Commander with `-device NRF52833_XXAA -if SWD -speed 4000`, script `erase`, `loadfile <hex>`, `exit`, then `r` and `g` (or a power cycle) to start it.
- `STAT` reports `"Device":"DWM3001CDK - DW3_QM33_SDK - FreeRTOS"`, `"Version":"1.1.0"`, `"UWB stack":"R12.7.0-405-gb33c5c4272"`, apps `LISTENER`, `RESPF`, `INITF`.
- The CLI is on **J20** (nRF USB CDC, VID 1915 PID 520F), 115200 8N1, commands ended with CR LF. The J9 virtual COM port stays silent.
- A board flashed from blank stops ranging after the first block until two calibration keys are set (values from the SDK calibration file for the non-AoA DWM3001CDK): `CALKEY ant1.port 0x01`, `CALKEY ant_set0.tx_power_control 0x01`, then `SAVE`. The query forms of `CALKEY` answer KO in this build; `LISTCAL` shows the table.

Configure anchors and tag for one-to-many ranging (CONFIRMED on the bench, one tag and three anchors):
- Stock FiRa supports one controller ranging with up to 8 responders, and no many-to-many (vendor staff, in the decision register).
- Tag, the initiator on the UGV:

      INITF -MULTI -ADDR=0 -PADDR=[1,2,3] -CHAN=9 -PCODE=10 -BLOCK=200 -ID=42

  Write the peer list without spaces: `-PADDR=[1, 2, 3]` fails with `unknown argument`.
- Anchor n (1, 2, 3), a responder:

      RESPF -MULTI -PADDR=0 -ADDR=n -CHAN=9 -PCODE=10 -BLOCK=200 -ID=42

- To start the role at power-up: `STOP`, `SETAPP INITF` (or `SETAPP RESPF`), `SAVE`. A bare `INITF` or `RESPF` then starts with the saved parameters.
- The resulting session is DS-TWR deferred, one-to-many, 200 ms blocks, channel 9, preamble code 10, SFD 2, STS packet configuration SP3.
- After a power cycle (J20 unplugged and replugged) all four boards start their saved role without a command, and the tag ranges all three anchors in every block.

## 2. DWM3001CDK captures
Done so far: two three-anchor captures of 50 blocks each (anchors 1.1 to 3.0 m from the tag by tape) and the first blocks after start; `host/uwb/qorvo.py` now parses them. Range accuracy against a tape measure is not planned for the demo: the anchors are calibrated in place, where they stand for the demo (`platform/ros2/proximesh_ros/README.md`). Still to do:
- Add one capture with an anchor powered off or blocked, to see the status strings for a failed range.
- Check: are there lines with several peers? What are the fields, the units, the status words? Is a JSON mode selectable?
- If the board offers a binary UCI mode, capture a short session of that too.

## 3. BU03 pair
Connect: both BU03-Kits by USB-C, one at a time for configuration. Identify each port by its USB identity (WCH CH340 versus STMicroelectronics Virtual COM Port), not by silkscreen: sources disagree (HARDWARE-BRINGUP 4.2). Each kit needs a port that can supply 500 mA: on one bus-powered hub both kits dropped off USB every few seconds, on another they were stable.

Done (2026-12-08): both kits queried read-only (`AT+GETVER`, `AT+GETCFG`, `AT+GETDEV`, `AT+GETUWBMODE`, `AT+GETWORKMODE`). They already held an anchor/tag pair (ID 0, channel 1, rate 1, firmware V1.0.0), kept across a power cycle, so nothing was written. The CH340 has no USB serial number: tell the two kits apart with `AT+GETCFG` (`Role:1` is the anchor) until they are labelled.

Configure with the existing helper, one board per call, other utilities closed:

    py host/bu03_config_windows.py --list
    py host/bu03_config_windows.py --port COMx --role query      # read-only; archive the output
    py host/bu03_config_windows.py --port COMx --role anchor     # board that will report
    py host/bu03_config_windows.py --port COMy --role tag
    py host/bu03_config_windows.py --port COMx --role distance --watch --interval 1

The anchor writes settings and saves; archive the `query` output of each board first (HARDWARE-BRINGUP: record before changing). For the route use, the reporting anchor is the board whose consumer is the car (IF-UWB-HOST, ASSUMPTION).

## 4. BU03 captures
Done (2026-12-08): UART2 read by the car Glyph, anchor A2 (PA2, 3.3 V) to GPIO44 with grounds joined, `uwb on`, `uwb raw 5` and `uwb` (see `apps/car/README.md`). The unit (mm), the checksum rule (sum modulo 256) and the rate (10 frames per second) are confirmed; README.md has the details. Range accuracy against a tape measure is not planned for the demo: the car calibrates the lane reference in place (`cal`, `apps/car/README.md`), which also replaces walking the tag along the route marks. Still to do, none of it needed for the demo:
- Capture the USB `CmdM` stream from the other Type-C port, as raw bytes and as text, to write its parser.
- Capture once with `kalman_enable` on and once off (`AT+SETDEV`), to see whether slot 0 is filtered.
- With more than one tag, see what slots 1 to 7 carry and whether the length byte changes.

## 5. Send back
Files with plain names (do not commit raw captures without checking them for local paths or personal data): the `query` outputs, the raw serial captures with the true distances, the exact commands used, the SDK release name and licence statement, and a note of any step that behaved differently from this sheet.
