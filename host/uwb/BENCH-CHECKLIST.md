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
Done so far: two three-anchor captures of 50 blocks each (anchors 1.1 to 3.0 m from the tag by tape) and the first blocks after start; `host/uwb/qorvo.py` now parses them. Still to do:
- Capture at least 300 rounds with one tag and one anchor at 1.00, 2.00 and 4.00 m, then with three anchors, as raw serial text saved to a file. Include the first 30 lines after starting ranging and one stopped session.
- Note the true separation, antenna height, orientation, firmware version and the commands used.
- Add one capture with an anchor powered off or blocked, to see the status strings for a failed range.
- Check: are there lines with several peers? What are the fields, the units, the status words? Is a JSON mode selectable?
- If the board offers a binary UCI mode, capture a short session of that too.

## 3. BU03 pair
Connect: both BU03-Kits by USB-C, one at a time for configuration. Identify each port by its USB identity (WCH CH340 versus STMicroelectronics Virtual COM Port), not by silkscreen: sources disagree (HARDWARE-BRINGUP 4.2).

Configure with the existing helper, one board per call, other utilities closed:

    py host/bu03_config_windows.py --list
    py host/bu03_config_windows.py --port COMx --role query      # read-only; archive the output
    py host/bu03_config_windows.py --port COMx --role anchor     # board that will report
    py host/bu03_config_windows.py --port COMy --role tag
    py host/bu03_config_windows.py --port COMx --role distance --watch --interval 1

The anchor writes settings and saves; archive the `query` output of each board first (HARDWARE-BRINGUP: record before changing). For the route use, the reporting anchor is the board whose consumer is the car (IF-UWB-HOST, ASSUMPTION).

## 4. BU03 captures (needed to resolve the UNCONFIRMED items in README.md)
- At 1, 2 and 3 m with a tape measure: log `AT+DISTANCE` replies, photograph the OLED, and capture at least 1000 UART2 frames. UART2 is the anchor's PA2 pin at 3.3 V into a USB-TTL adapter (115200 8N1), ground shared; the legacy firmware's raw hex dump (`PC_UWB_RAW ON`) is an alternative source.
- Capture the USB `CmdM` stream from the other Type-C port at the same distances, as raw bytes and as text.
- Capture once with `kalman_enable` on and once off (`AT+SETDEV`), to see which slot changes.
- Ask yourself: what is the unit, is the checksum the sum modulo 256, does the length byte change, how fast do frames arrive?
- Walk the tag along the route marks (taped lane, 0.5 m marks) with the anchor on the lane extension, 1 to 2 m beyond the end, logging the range at each mark. This is the data ROUTE_1D needs.

## 5. Send back
Files with plain names (do not commit raw captures without checking them for local paths or personal data): the `query` outputs, the raw serial captures with the true distances, the exact commands used, the SDK release name and licence statement, and a note of any step that behaved differently from this sheet.
