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

Configure anchors and tag for one-to-many ranging:
- CONFIRMED (REPORTED by vendor staff, in the decision register): stock FiRa supports one controller ranging with up to 8 responders, and no many-to-many.
- CONFIRMED (plan): the CLI has `initf` (initiator) and `respf` (responder) commands that take explicit PHY arguments; defaults reported as channel 9, preamble code 9, 200 ms interval. Set every PHY parameter explicitly on all boards.
- UNCONFIRMED: the exact argument lists, how a single initiator is pointed at three responders, the role (controller or controlee) and address assignment, and whether the 3-anchors plus 1-tag layout is configured by one `initf` call or by session setup. The SDK documentation is the source; none is in the repository.
- Intended layout: tag on the UGV is the initiator; three anchors are responders. Record every command that works, verbatim.

## 2. DWM3001CDK captures (needed so `host/uwb/qorvo.py` can be corrected)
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
