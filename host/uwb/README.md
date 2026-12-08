# host/uwb: UWB tooling for stock firmware

Python (stdlib only, Python 3.10+). Run the tests from `host/`:

    python -I -m unittest discover -s uwb/tests -v

| File | Purpose |
|---|---|
| `bu03.py` | Stock BU03-Kit UART2 37-byte frame parser (single frame and resynchronising stream) and `AT+DISTANCE` reply parser |
| `qorvo.py` | Parser for the stock DWM3001CDK CLI range output (`SESSION_INFO_NTF` blocks), checked against bench captures |
| `synth.py` | Seeded synthetic generator: Gaussian noise, positive NLOS bias, dropouts. Output is SIMULATED and feeds the `core/loc` CTest cases |
| `tests/test_parsers.py` | Contract tests. Most BU03 samples are synthetic, a few are captured; Qorvo samples are captured CLI output; each is labelled |
| `BENCH-CHECKLIST.md` | What the maintainer connects and captures so the parsers can be checked |

## Status of the formats

Confirmed means stated in this repository (legacy firmware, its report, the plan registers) or, where marked, checked on the bench. The Qorvo CLI output, the BU03 UART2 frame and the BU03 `AT+DISTANCE` reply have been checked against hardware.

### BU03 UART2 frame
Bench capture (2026-12-08): stock kits with firmware `V1.0.0` as an anchor/tag pair about 0.9 m apart; the anchor's UART2 (PA2) wired to the car Glyph's GPIO44 with grounds joined, read by `apps/car` (`uwb raw`). Five of the frames are kept verbatim in `tests/test_parsers.py` (`Bu03Captured`) and `apps/car/tests/test_bu03.c`.
- CONFIRMED in the legacy firmware and on the bench: 37 bytes; byte 0 `0xAA`; byte 1 the length byte; byte 2 `0x01`; 32 data bytes as eight little-endian 32-bit slots; byte 35 checksum; byte 36 `0x55`; slot 0 is the range.
- CONFIRMED on the bench: the checksum is the sum of bytes 0 to 34 modulo 256. 174 frames passed the strict check, none failed; one was checked by hand.
- CONFIRMED on the bench: slot 0 is in millimetres. It read 870 to 960 mm while `AT+DISTANCE` on the same anchor read 0.910 m about a minute earlier, the boards unmoved; with the boards side by side `AT+DISTANCE` read 0.25 to 0.38 m. No tape-measure comparison was made: offset and accuracy are not characterised (ranges are calibrated in place, see `apps/car/README.md`).
- CONFIRMED on the bench: 10 frames per second with the stock `Rate:1` setting.
- Seen on the bench: length byte `0x25` in every frame; slots 1 to 7 zero with one tag. UNCONFIRMED: when `0x23` appears, and what slots 1 to 7 carry with more tags (the plan says eight filtered ranges, no tag ID, sequence or time).
- UNCONFIRMED: whether slot 0 is filtered or raw (`AT+GETDEV` reports `kalman_enable:1`), and whether `kalman_enable=0` changes that.

### BU03 `AT+DISTANCE`
- CONFIRMED on the bench: the reply is `distance: 0.909929` followed by `OK`, in metres. It is read with the same pattern as the legacy helper (`distance` followed by `:` or `=` and a number).

### BU03 AT settings (firmware V1.0.0, read on the bench)
- AT commands are answered on the WCH CH340 port (USB 1A86:7523), 115200, CR LF. Which silkscreen label that port carries was not recorded.
- `AT+GETVER` gives `getver software:V1.0.0`. `AT+GETCFG` gives four fields, `getcfg ID:0, Role:1, CH:1, Rate:1` (role 1 anchor, 0 tag), so `AT+SETCFG` takes four values, as `host/bu03_config_windows.py` sends them. The five-value examples in HARDWARE-BRINGUP 4.2 do not match this firmware.
- `AT+GETDEV` gives `cap`, `anndelay`, the Kalman settings, `para_a`, `para_b`, `pos_enable` and `pos_dimen`; `AT+GETUWBMODE` gives `twr_pdoa_mode: 0`; `AT+GETWORKMODE` gives `workmode: 0`; `AT+GETMCUMODE` answers `ERR`.
- The role settings are kept across a power cycle.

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
