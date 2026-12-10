# protocol: ProxiMesh wire codec

C99 codec `pm_wire` (no dynamic allocation, explicit little-endian encoding) with a
standard-library Python mirror and shared test vectors. Implements IF-WIRE frame header v2,
the demonstration message subset and the serial framing.

| Path | Content |
|---|---|
| `pm_wire/` | C99 codec (`include/pm_wire.h`, `src/pm_wire.c`) |
| `python/pm_wire.py` | Python mirror for host tools and the dashboard |
| `vectors/*.json` | Shared vectors: hex bytes plus decoded fields (`messages`, `frames`, `serial`, `errors`) |
| `python/gen_vectors.py` | Regenerates the vectors from the Python codec |
| `tests/test_pm_wire.c`, `python/test_pm_wire.py` | CTest and unittest suites over the same vectors |

## Build and test

Host C (any C99 compiler, CMake >= 3.16):

    cmake -S . -B build/host        # add -G "MinGW Makefiles" or -G Ninja as needed
    cmake --build build/host
    ctest --test-dir build/host --output-on-failure

Python (3.8+, no dependencies):

    python -m unittest discover -s protocol/python

Node firmware (ESP-IDF v6.1.1, esp32s3), from the repository root:

    idf.py -C apps/node set-target esp32s3 build

`platform/esp-idf/components/pm_wire` wraps this codec as an ESP-IDF component.

If you change either codec, update the other and rerun `python protocol/python/gen_vectors.py`;
both suites must pass on the same vectors.

## Usage

C: `pm_<msg>_encode(&msg, buf, cap)` returns the payload length or a negative `PM_E_*` code;
`pm_<msg>_decode(buf, len, &msg)` returns 0 and requires the exact payload length. Wrap a payload
with `pm_frame_encode` / `pm_frame_decode`. Python: `encode_message(name, dict)`,
`decode_message(name, bytes)`, `encode_frame`, `decode_frame`, `serial_encode`, `serial_decode`;
errors raise `WireError`. Field names match the C struct members; the zone pose summary is a
nested `pose` struct in C and flat `pose_*` keys in Python and the vectors.

## Encoding choices (where IF-WIRE leaves a field open)

- All integers are little-endian, no padding. Header is exactly IF-WIRE 4.1 (20 bytes, version 2).
  Decode requires total length = 20 + payload_len, origin != 0 and lifetime_ms != 0. `net_id`
  matching, hop and age checks are the caller's job.
- Message types use the 4.2 codes. `GRANT` and `WAIT` share 0x32 and begin with a kind byte
  (1 GRANT, 2 WAIT). `run_enable` is a ZONE_STATUS field (u8, 0 or 1), not a separate message.
  The 4.2 table has no HELLO/ACK/other field widths beyond those listed below.
- Batches (RANGE_OBS 1..7, POSITION_EST 1..2) start with `[count u8][reserved u8 = 0]`; a non-zero
  reserved byte is rejected. Records are the 29-byte (4.3) and 43-byte (4.4) layouts in field order.
  POSITION_EST modes: 1 MULTILAT_2D, 2 HALFPLANE_2D, 3 ROUTE_1D, 4 SNAPSHOT_ONLY, 5 SURROGATE;
  states: 0 LOST, 1 DEGRADED, 2 VALID. `age_unc` is in units of 10 us.
- `lease_id` is a u32 (epoch u16 << 16 | counter u16); 0 means NONE. `req_id` is a u32 nonce.
- Zone POSE summary (12 bytes): mode u8, state u8, x_mm i32, y_mm i32, age_ms u16 (ROUTE_1D: x = s).
- HELLO: role_bitmap u8, capabilities u16, fw_version u16 (major<<8 | minor), uptime_s u32,
  battery_pct u8, neighbor_count u8, tx_power_dbm i8, rate u8, channel u8.
- ZONE_REQUEST: req_id u32, vehicle u8, zone u8, entry_arm u8, exit_arm u8, eta_ms u32,
  dwell_ms u32, held_lease u32, pose summary, req_expiry_ms u16.
- GRANT: req_id u32, lease_id u32, lease_ms u32, enter_by_ms u16, must_exit_by_ms u32.
  WAIT: req_id u32, reason u8, queue_pos u8, retry_after_ms u16.
- ZONE_RENEW: held_lease u32, req_id u32, pose summary. ZONE_RELEASE: lease_id u32, reason u8
  (1 EXITED, 2 ABORTED_BEFORE_ENTRY), pose summary. ZONE_CLEARANCE: lease_id u32, basis u8
  (1 RELEASE+POSITION, 2 RESTART+POSITION, 3 OPERATOR), time_ms u32 (coordinator clock).
- ZONE_STATUS: epoch u16, hb_seq u16, zone_state u8, holder u8 (0 none), lease_id u32,
  lease_remaining_ms u32, run_enable u8, queue_n u8 + up to 4 vehicle IDs, health_n u8 + up to 8
  {node u8, health u8}.
- NEIGHBOR_REPORT (0x02, STATE class, default hop_limit 2 and lifetime 2000 ms; senders may use a
  larger hop_limit): count u8 (0..16), then count entries of 6 bytes {node u8, rssi_ewma_dbm i8
  (-128 unknown), pdr_q8 u8 (0..255 maps to 0..1, 0 unknown), age_ms u16 (since last heard,
  saturating), hops u8 (1 direct neighbour, 2 or more a routing-table entry)}; at most 97 bytes.
  Unlike the batches above it has no reserved byte and may be empty. In Python it is registered as
  `"NEIGHBOR_REPORT"` and decodes to `{"records": [{node, rssi_ewma_dbm, pdr_q8, age_ms, hops}, ...]}`.
- ACK: acked_origin u8, epoch u8, acked_id u16, acked_type u8, status u8.
  An ACK of a ZONE_RELEASE identifies the released lease rather than the frame: acked_origin =
  releasing vehicle, epoch = low byte of the lease epoch, acked_id = lease counter (low 16 bits of
  lease_id), acked_type = 0x35. Any RELEASE copy is therefore acknowledged by the same ACK. It is
  broadcast (dst 255), so a mesh layer that matches unicast ACKs against its own pending commands
  by (epoch, seq) never consumes or mismatches it; clients filter on acked_origin.
- COMMAND (0x34): command_id u16, target u8 (255 = every node), opcode u8, args_len u8 (0..200),
  args. The payload is exactly 5 + args_len bytes. Opcode 1 STOP carries one argument, the reason
  u8. Receivers act on a command once per (header origin, origin_epoch, command_id) (IF-WIRE 4.6);
  `core/coord/pm_stop.h` is the STOP receiver of the coordinator and the car.

## Zone enumerations (normative)

Defined as `PM_*` constants in `pm_wire.h`, as module constants and the `ENUMS` table in
`pm_wire.py`, and in `vectors/enums.json`, which both suites check.

| Field | Values |
|---|---|
| ZONE_STATUS `zone_state` | 0 BOOT_GRACE, 1 FREE, 2 GRANTED, 3 CLEARING, 4 UNCERTAIN |
| WAIT `reason` | 0 GRANTED_OTHER, 1 OCCUPANCY_UNCERTAIN, 2 REQUESTER_POSE_INVALID, 3 BOOT_GRACE, 4 INTRUSION, 5 QUEUE |
| ZONE_RELEASE `reason` | 1 EXITED, 2 ABORTED_BEFORE_ENTRY |
| ZONE_CLEARANCE `basis` | 1 RELEASE+POSITION, 2 RESTART+POSITION, 3 OPERATOR |
| ZONE_STATUS health entry `health` | 0 LOST, 1 DEGRADED, 2 VALID (coordinator's view of the mobile's estimate; stale reports LOST) |
| ACK `status` | 0 OK, 1 IGNORED (received, deliberately not acted on, e.g. a RELEASE for a lease that is not current) |
| COMMAND `opcode` | 1 STOP |
| STOP reason (`args[0]`) | 1 EMERGENCY_BUTTON, 2 OPERATOR |
- Serial framing: `COBS([link_type u8][flags u8][len u16][payload][crc16]) 0x00`. CRC-16/CCITT-FALSE
  (poly 0x1021, init 0xFFFF; check value 0x29B1 for "123456789") over link_type..payload, stored
  little-endian. Link types: 1 MESH_FRAME, 2 BRIDGE_STATUS, 3 HOST_CMD, 4 HOST_TELEMETRY, 5 LOG.
  Payload limit 1024 bytes. The bridge envelope inside MESH_FRAME (IF-WIRE 4.7) is not encoded here.

## Not yet covered

REFERENCE_INFO, ROUTE_INFO, HEALTH, TIME_BEACON, INTENT, ZONE_ALERT,
GATED_MESSAGE, FRAGMENT, TRACE_EVENT and the bridge envelope. COMMAND opcodes other than STOP are
encoded and decoded but have no defined arguments.
