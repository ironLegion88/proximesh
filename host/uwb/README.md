# host/uwb: UWB tooling for stock firmware

Python (stdlib only, Python 3.10+). Run the tests from `host/`:

    python -I -m unittest discover -s uwb/tests -v

| File | Purpose |
|---|---|
| `bu03.py` | Stock BU03-Kit UART2 37-byte frame parser (single frame and resynchronising stream) and `AT+DISTANCE` reply parser |
| `qorvo.py` | PROVISIONAL parser for stock DWM3001CDK range output (two guessed grammars) |
| `synth.py` | Seeded synthetic generator: Gaussian noise, positive NLOS bias, dropouts. Output is SIMULATED and feeds the `core/loc` CTest cases |
| `tests/test_parsers.py` | Contract tests. Every sample is synthetic and labelled as such |
| `BENCH-CHECKLIST.md` | What the maintainer connects and captures so the parsers can be checked |

## Status of the formats

Confirmed means stated in this repository (legacy firmware, its report, the plan registers). No sample of any real UWB output is stored anywhere in the repository or the project archive, so nothing below is confirmed against hardware.

### BU03 UART2 frame
- CONFIRMED in the legacy firmware: 37 bytes; byte 0 `0xAA`; byte 1 `0x23` or `0x25`; byte 2 `0x01`; 32 data bytes; byte 35 checksum; byte 36 `0x55`; first four data bytes little-endian are the range slot.
- UNCONFIRMED: unit of the range (millimetres assumed by the legacy firmware, to be checked against the OLED and `AT+DISTANCE`).
- UNCONFIRMED: checksum rule (sum modulo 256 over bytes 0 to 34 is the documented one; the legacy firmware does not enforce it).
- UNCONFIRMED: meaning of the other seven data slots (the plan says eight filtered ranges, no tag ID, sequence or time).
- UNCONFIRMED: whether the slot is filtered or raw, and whether `kalman_enable=0` changes that.
- UNCONFIRMED: update rate, and the meaning of the two length-byte variants.
- Parsed but not interpreted: slots 1 to 7.

### BU03 `AT+DISTANCE`
- The reply is read with the same pattern as the legacy helper (`distance` followed by `:` or `=` and a number). UNCONFIRMED: exact reply text and unit.

### BU03 USB `CmdM` records
- NOT IMPLEMENTED. The plan names the fields (timer, tag ID, anchor ID, sequence, mask, raw and filtered ranges for up to 8 anchors) but no text layout is recorded anywhere. A parser needs a capture first (BENCH-CHECKLIST, section 3).
- UNCONFIRMED: which Type-C port carries it. Sources disagree; identify by USB identity.

### Qorvo DWM3001CDK stock CLI/UCI
- NOT CONFIRMED: both line grammars in `qorvo.py` are provisional recollections of the vendor demo output, used so the chain can be built. They must be replaced or adjusted from a real capture.
- CONFIRMED only at the level of the plan: stock firmware exposes sequence or block index, per-peer address, status and distance in centimetres (IF-UWB-HOST). No acquisition timestamp exists; use host receipt time.
- UNCONFIRMED: exact CLI command names and arguments for one-to-many ranging, the output line layout, status strings, whether JSON output is a selectable mode, the UCI binary framing (not implemented).
- UNCONFIRMED: SDK release, its contents and its licence terms (question Q20).

## Time
Neither stock path gives a module acquisition time. Adapters stamp each record with host receipt time minus an estimated transfer latency, and record that uncertainty (`t_acq_unc_ms` in IF-SPATIAL).
