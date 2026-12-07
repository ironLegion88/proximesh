# Mesh wire format, message registry, node-internal queues and core/platform API

Status: **PROPOSED — not approved.** Interface index IDs: IF-01, IF-10, IF-13. Defining tasks: NET-01 (wire), FW-02 (platform API), FW-10 (host link).

This contract is a planning proposal consolidated from the design investigations for the master implementation plan. It becomes binding only when its defining task is reviewed and merged, and the governing decisions in [registers/decisions.json](../registers/decisions.json) are approved. Field sizes are sizing estimates until golden vectors exist. Decision references (ED-xx) point to the consolidated engineering decisions; the decision register is authoritative. Words such as VERIFIED, REPORTED, DERIVED and RECOMMENDATION keep their evidence meaning from the investigation notes. Nothing here is implemented.

## 4. Proposed interface contracts (all PROPOSED, not approved)

### 4.1 Frame header v2 (20 bytes, little-endian, explicit codec)

| Off | Field | Type | Semantics |
|---:|---|---|---|
| 0 | magic | u16 | 0x5058 (bytes `58 50`), unchanged from v0.4 |
| 2 | version | u8 | 2 (v0.4 drops version ≠ 1: `firmware/ProxiMesh/ProxiMesh.ino:579-582`) |
| 3 | net_id | u8 | experiment/network separation; mismatch → drop |
| 4 | type | u8 | §4.2 registry |
| 5 | flags | u8 | b0 E2E_ACK_REQ, b1 IS_RETX (same seq), b2 FRAG, b3 AGE_SATURATED, b4–5 class (0 CONTROL, 1 STATE, 2 BULK), b6 GATED, b7 reserved |
| 6 | origin | u8 | originating node ID (1–239; 0 invalid; 240–254 reserved/roles; 255 broadcast) |
| 7 | dst | u8 | final destination node ID, 255 = all, 254 = coordinator role (anycast) |
| 8 | tx_node | u8 | node ID of this hop's transmitter (identity independent of MAC; required for Jetson-via-bridge) |
| 9 | next_hop | u8 | 255 = any (flood), else intended forwarder for reverse-path unicast |
| 10 | hop_count | u8 | incremented by each forwarder before transmit |
| 11 | hop_limit | u8 | drop when hop_count ≥ hop_limit after increment |
| 12 | seq | u16 | per-origin message sequence (random start per epoch) |
| 14 | age_ms | u16 | accumulated message age since creation at origin (saturating; flag b3) |
| 16 | lifetime_ms | u16 | expiry relative to creation; expired when age_ms ≥ lifetime_ms; 0 invalid |
| 18 | origin_epoch | u8 | origin boot/epoch counter (NVS-persisted, wraps); dedup key part |
| 19 | payload_len | u8 | 0–230 |

Validation: total length = 20 + payload_len ≤ 250; version/magic/net_id match; type known or forwardable; hop and lifetime checks. Dedup key `(origin, origin_epoch, seq)`.

### 4.2 Message type registry (initial)

| Code | Name | Class | Default hop_limit / lifetime | Payload summary |
|---|---|---|---|---|
| 0x01 | HELLO | CONTROL | 1 / 2000 ms | role bitmap, capabilities, fw version, uptime s, battery %, neighbor count, tx power, rate, channel |
| 0x02 | NEIGHBOR_REPORT | STATE | 2 / 2000 ms | up to 16 × {node, rssi_ewma, pdr_q8, age_ms, hops} |
| 0x03 | ROUTE_ADVERT | CONTROL | 1 / 2000 ms | DV/ETX policy only (C06) |
| 0x10 | RANGE_OBS | STATE | 3 / 500 ms | 1–7 observation records (§4.3) |
| 0x11 | POSITION_EST | STATE | 4 / 500 ms | 1–2 estimate records (§4.4) |
| 0x12 | REFERENCE_INFO | STATE | 4 / 5000 ms | surveyed coordinates, antenna height, registration version, valid flag |
| 0x13 | ROUTE_INFO | STATE | 4 / 5000 ms | registered route geometry (IF-SPATIAL §4.3): route_id, registration version, zone_id, lane half-width, stop/entry/exit line positions along the route, polyline vertices; a route longer than one frame is split across several self-contained ROUTE_INFO frames, each carrying `segment_index` and `segment_count` (the FRAGMENT container stays reserved for bulk transfer, ED-05) |
| 0x20 | HEALTH | STATE | 4 / 5000 ms | battery mV/%, heap free/min, stack min, CPU %, queue drops/HWM, reset reason, log fill, temp |
| 0x21 | TIME_BEACON | CONTROL | 3 / 1000 ms | sender clock µs (u64 low 48 bits), beacon seq (diagnostic) |
| 0x30 | INTENT | STATE | 4 / 1000 ms | vehicle, zone, intent (ENTER/EXIT/PASS), ETA ms, intent seq |
| 0x31 | ZONE_REQUEST | CONTROL | 6 / 2000 ms | REQUEST: req_id, vehicle, zone, route intention, eta_ms, dwell_ms, held_lease, pose summary, req_expiry_ms (IF-COORDINATION §4.9) |
| 0x32 | ZONE_GRANT / WAIT | CONTROL | 6 / 2000 ms | GRANT: req_id, lease_id, lease_ms (D), enter_by_ms; WAIT: req_id, reason, queue_pos, retry_after_ms |
| 0x33 | ZONE_RENEW | CONTROL | 6 / 2000 ms | held_lease (the lease being renewed), new req_id, pose summary |
| 0x35 | ZONE_RELEASE | CONTROL | 6 / 2000 ms | lease_id, reason {EXITED, ABORTED_BEFORE_ENTRY}, pose summary; retransmitted until ACK; a claim, not clearance evidence |
| 0x36 | ZONE_CLEARANCE | STATE | 6 / 2000 ms | coordinator broadcast: lease_id (or NONE), basis {RELEASE+POSITION, RESTART+POSITION, OPERATOR}; sent at every transition to FREE: after RELEASE (or held_lease = NONE) and K = 3 fresh VALID holder estimates outside the inflated zone, after a restart grace period with every registered mobile confirmed outside, or on a logged OPERATOR_CLEAR (IF-COORDINATION §4.10) |
| 0x37 | ZONE_STATUS | STATE | 6 / 500 ms | coordinator heartbeat every H = 150 ms: epoch, hb_seq, zone state, holder, lease_remaining_ms, queue, run_enable, input health per mobile |
| 0x38 | ZONE_ALERT | STATE | 6 / 2000 ms | INTRUSION / HOLDER_LOST / STUCK_IN_ZONE / REF_INVALID |
| 0x34 | COMMAND | CONTROL | 6 / per command | command id, target, opcode, args (≤200 B); the optional operator STOP is a COMMAND opcode |
| 0x3F | ACK | CONTROL | 6 / 1000 ms | acked origin, epoch, seq/command id, type, status |
| 0x40 | GATED_MESSAGE | STATE | policy | X02 bounded text/data ≤180 B + gate policy id + evidence refs |
| 0x50–0x57 | FILE_* | BULK | — | reserved for X08 (OFFER, CHUNK, CHUNK_ACK, END, ABORT) |
| 0x60 | FRAGMENT | BULK | — | msg id u16, index u8, count u8, total_len u16, data; CRC-32 in last |
| 0x70 | TRACE_EVENT | STATE | 1 / 1000 ms | forwarding/decision trace for evaluation (debug builds) |
| 0xE0–0xEF | EXPERIMENTAL | any | — | C05/C06/C07 policy-specific |
| 0xF0 | BRIDGE_STATUS | — | link-local only | never on air |

### 4.3 Observation record (RANGE_OBS entry, 29 bytes; a 2-byte batch header + 7 records = 205 B ≤ 230 B payload)

| Field | Type | Meaning |
|---|---|---|
| obs_seq | u16 | per-observing-node sequence; identity = (observer node, epoch, obs_seq) |
| observer | u8 | node whose UWB module produced the result |
| peer | u8 | other UWB party (node ID) |
| source | u8 | 1 BU03 UART, 2 Qorvo UART/USB, 3 Qorvo via Jetson, … |
| quality | u8 | bit flags: valid, checksum_ok, plausible, nlos_hint, filtered_present, vendor_error |
| raw_mm | i32 | unfiltered range (FR-05 retain raw) |
| filt_mm | i32 | filtered range or INT32_MIN if none |
| std_mm | u16 | 1-σ range uncertainty (configured or vendor-derived) |
| age_us | u32 | age since acquisition at the moment of transmission (saturating) |
| age_unc_us | u32 | accumulated upper bound of age error (latency bounds, module latency uncertainty) |
| origin_ts_us | u32 | observer local monotonic µs (low 32 bits) at acquisition proxy, for offline alignment only |
| clock_dom | u8 | 0 ESP esp_timer, 1 Linux CLOCK_MONOTONIC, … |

### 4.4 Position estimate record (43 bytes)

target u8, frame_id u8 (registration version), mode u8 (MULTILAT_2D / HALFPLANE_2D / ROUTE_1D / SNAPSHOT_ONLY / SURROGATE; IF-SPATIAL §4.4), state u8 (VALID/DEGRADED/LOST; ROUTE_1D criteria in IF-SPATIAL §4.5), n_refs u8, ref_bitmap u16, x_mm/y_mm/z_mm i32, cov_xx/cov_yy u32 (mm²), cov_xy i32, age_us u32 (newest contributing obs), span_us u32 (newest−oldest), age_unc_us u16 (×10 µs), estimator_id u8, est_seq u8. For ROUTE_1D, x_mm carries the along-route coordinate `s`, y_mm the lateral offset and cov_xx = σ_s².

### 4.5 Neighbor table entry (internal, 64 B budget)

node_id, mac[6], last_epoch, last_seq_heard, first_seen, last_heard_local_us, hello_rx_count/expected (PDR window 16 bits), rssi_ewma (when available), reverse-path next hop per origin is a separate table, link_state (UP/SUSPECT/DOWN), roles, battery, fw_version, uwb capability.

### 4.6 Command / ACK semantics

Command identity `(origin, epoch, command_id u16)`; validity window expressed as lifetime from creation (age-based); receiver executes at most once, replies ACK with status; sender retries with backoff until ACK or expiry; coordinator never issues a conflicting grant without a ZONE_CLEARANCE, which needs RELEASE plus K fresh VALID holder positions outside the inflated zone (FR-09; IF-COORDINATION §4.10); the vehicle stops when the age of its latest `run_enable` (wire age and its uncertainty at receipt, plus local time since receipt) exceeds T_ctl, whatever lease time remains, so motors are off at most T_ctl + T_stop after the coordinator's last heartbeat (FR-10; IF-COORDINATION §4.13; local watchdog in the vehicle workstream).

### 4.7 Bridge link envelope (MESH_FRAME, bridge → Jetson)

`[rx_time_us u32][queue_delay_us u16][src_mac 6][rssi i8 (−128 unknown)][channel u8][frame_len u8][frame…]`; Jetson → bridge: `[tx_flags u8][dst_mac 6 or broadcast][frame_len u8][frame…]`. Jetson adds `queue_delay + serial transfer estimate` to residence time; at 115200 baud a 250 B frame takes ≈22 ms on the wire (DERIVED), so the uncertainty term is material.

### 4.8 Node-internal queues

| Queue | Producer → consumer | Element | Depth | Overflow policy |
|---|---|---|---:|---|
| Q_RADIO_RX | Wi-Fi callback → pm_core | 272 B RxFrame (data 250, len, src_mac, rssi, rx_ts_us u64, rx_ctrl timestamp) | 32 | drop newest, count `rx_drop` |
| Q_CORE_EVT | uwb_io, input_pwr, host_link, supervisor, send-done → pm_core | 64 B tagged union | 32 | drop + count per source; send-done never dropped (reserved 4 slots) |
| TX classes | pm_core internal → `esp_now_send` | 264 B | 12 per class | CONTROL refuse+count; STATE coalesce/drop-oldest; BULK refuse-new |
| Q_LOG | pm_core → storage | 64 B record | 64 | drop-oldest, count |
| Q_HOST_TX | pm_core → host_link | stream buffer 4 KB | — | drop whole record, count |
| UI snapshot | pm_core → ui | double buffer + seq counter | 2 | overwrite (latest only) |

### 4.9 Core and platform API (sketch)

```
struct PlatformOps {             // adapters implement; core never calls OS directly
  uint64_t (*now_us)(void*);
  int  (*radio_send)(void*, const uint8_t* dst_mac, const uint8_t* frame, uint8_t len, uint32_t tx_token);
  void (*log_event)(void*, const pm_log_rec*);
  void (*deliver)(void*, const pm_app_msg*);     // to local application/API
  uint32_t (*random_u32)(void*);
  int  (*kv_get)(void*, uint16_t key, void* buf, size_t len);
  int  (*kv_set)(void*, uint16_t key, const void* buf, size_t len);
  void* ctx;
};
Core::init(const Config&, const PlatformOps&, Storage& preallocated);
Core::on_frame(uint64_t now, const RxFrame&);
Core::on_tx_done(uint64_t now, uint32_t tx_token, bool mac_ok);
Core::on_observation(uint64_t now, const Observation&);
Core::on_local(uint64_t now, const LocalEvent&);
Core::tick(uint64_t now);
uint64_t Core::next_deadline() const;
void Core::snapshot(Snapshot& out) const;
```

### 4.10 Duplicate suppression structure

Per origin: `{epoch u8, highest_seq u16, window u64 bitmap}` (≈12 B incl. padding); new epoch resets window; seq older than 64 behind highest → drop as stale; entries for unheard origins expire after 30 s.

---

## Serial link framing (bridge ↔ Jetson, node ↔ host) (ED-05)

- **Recommendation:** COBS-delimited frames, `[link_type u8][flags u8][len u16][payload][crc16]`, link types: MESH_FRAME (verbatim ESP-NOW payload + envelope §4.7), BRIDGE_STATUS, HOST_CMD, HOST_TELEMETRY, LOG. Multiplexing with UGV's existing newline-JSON protocol needs a UGV-agreed escape or a separate port (Q09) — UGV workstream decision.
