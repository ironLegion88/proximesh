# host/uwb: UWB tooling for stock firmware

Python (stdlib only, Python 3.10+). Run the tests from `host/`:

    python -I -m unittest discover -s uwb/tests -v

| File | Purpose |
|---|---|
| `bu03.py` | Stock BU03-Kit UART2 37-byte frame parser (single frame and resynchronising stream) and `AT+DISTANCE` reply parser |
| `qorvo.py` | Parser for the stock DWM3001CDK CLI range output (`SESSION_INFO_NTF` blocks), checked against bench captures |
| `synth.py` | Seeded synthetic generator: Gaussian noise, positive NLOS bias, dropouts. Output is SIMULATED and feeds the `core/loc` CTest cases |
| `tests/test_parsers.py` | Contract tests. BU03 samples are synthetic; Qorvo samples are captured CLI output, each labelled |
| `BENCH-CHECKLIST.md` | What the maintainer connects and captures so the parsers can be checked |

## Status of the formats

Confirmed means stated in this repository (legacy firmware, its report, the plan registers) or, where marked, checked on the bench. Only the Qorvo CLI output has been checked against hardware so far.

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
- CONFIRMED on the bench (CLI 1.1.0, UWB stack R12.7.0, one initiator and three responders): each block is a `SESSION_INFO_NTF: {... block_index=N, n_measurements=K` line, then one `[mac_address=0x000n, status="...", distance[cm]=D];` line per peer, the last ending in `]}`. Lines end in `\r\r\n\r`. `SESSION_STATUS_NTF` lines report session state changes.
- CONFIRMED on the bench: a peer that did not range prints `status="Unknown"` with no distance, or `status="SUCCESS"` with `distance[cm]=2147483647`; `qorvo.py` treats both as no range.
- CONFIRMED: the commands that set up one-to-many ranging (BENCH-CHECKLIST, section 1). `STAT` answers with a `JS<4 hex digits>` prefix and a JSON object.
- No acquisition timestamp exists; use host receipt time.
- SDK release: DW3_QM33_SDK 1.1.1. UNCONFIRMED: its licence terms (question Q20). SDK files stay out of this repository.
- UNCONFIRMED: the status words for other failures (blocked or powered-off anchor), and the UCI binary framing (not implemented).

## Time
Neither stock path gives a module acquisition time. Adapters stamp each record with host receipt time minus an estimated transfer latency, and record that uncertainty (`t_acq_unc_ms` in IF-SPATIAL).
