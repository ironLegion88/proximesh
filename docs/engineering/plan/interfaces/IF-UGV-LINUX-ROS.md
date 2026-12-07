# Bridge protocol, Linux runtime API, ROS 2 interface and UGV no-regression gate

Status: **PROPOSED — not approved.** Interface index IDs: IF-05, IF-06, IF-07. Defining tasks: BRG-01, LNX-07, ROS-01, BRG-07.

This contract is a planning proposal consolidated from the design investigations for the master implementation plan. It becomes binding only when its defining task is reviewed and merged, and the governing decisions in [registers/decisions.json](../registers/decisions.json) are approved. Field sizes are sizing estimates until golden vectors exist. Decision references (ED-xx) point to the consolidated engineering decisions; the decision register is authoritative. Words such as VERIFIED, REPORTED, DERIVED and RECOMMENDATION keep their evidence meaning from the investigation notes. Nothing here is implemented.

## 4. PROPOSED interface contracts

Everything in this section is PROPOSED. Nothing is frozen, implemented or approved.

### 4.1 Bridge protocol `pm.*` v1 (UGV controller or dedicated bridge ↔ Jetson)

#### 4.1.1 Transport and framing
- One JSON object per line, `\n` terminated, UTF-8/ASCII only, no `\r` required, maximum 448 bytes including newline (hard limit of the existing parser: 511 characters; `firmware/src/comms.cpp:663-678` and `firmware/src/port.cpp:311-314` in the UGV repository at `996ad7a`).
- Payloads: standard base64 (RFC 4648, padding), decoded length 1–250.
- Allowed sources on the UGV: `usb`, `uart` (compile-time list). `web`/`http` → `{"t":"ack","of":"pm.enable","ok":false,"msg":"pm: link not allowed"}`.
- Only the owner link (the one that sent the accepted `pm.enable`) receives `pm.rx`, `pm.ch`, `pm.st` events; nothing `pm.*` is broadcast.

#### 4.1.2 Jetson → bridge

| `t` | Fields | Behaviour | Reply |
|---|---|---|---|
| `pm.hello` | — | Capability query; no state change | `pm.info` |
| `pm.enable` | `lease_ms` (500–10000, default 3000), `magic` (optional filter override within compile-time set) | Initialise ESP-NOW, register callbacks, add broadcast peer (`channel 0`, current `ifidx`), take ownership | `pm.info` with `en:true`, or failed `ack` |
| `pm.lease` | — | Renew lease (any `pm.*` from owner also renews). **Bridge-internal only; unrelated to the motor failsafe.** | none |
| `pm.tx` | `to` (12 hex, `ffffffffffff` broadcast), `d` (base64), `i` (optional 0–65535) | Validate, rate-limit, `esp_now_send` | `pm.txr` only if `i` present |
| `pm.disable` | — | Release ownership, deinit ESP-NOW | `pm.info` with `en:false` |
| `pm.stat` | — | Immediate status | `pm.st` |

#### 4.1.3 Bridge → Jetson

| `t` | Fields |
|---|---|
| `pm.info` | `v` (protocol 1), `fw` (`1.1.0+pm<x>`), `max` (250), `q` (queue depth), `mac_sta`, `mac_ap`, `en`, `src_ok` (allowed links), `rate` (tx frames/s cap) |
| `pm.rx` | `s` (sender MAC hex), `c` (channel at receipt), `u` (bridge µs timestamp, uint32 wrap), `n` (bridge rx sequence uint16), `d` (base64) |
| `pm.txr` | `i`, `ok`, `e` (error code string when not ok) |
| `pm.ch` | `c` (new primary channel), `mode` (`sta`/`ap`/`apsta`), `ifidx`, `scan` (bool), `net` (UGV net state copy: `idle`/`scanning`/`connecting`/`online`/`hotspot`) |
| `pm.st` (1 Hz while enabled) | `en`, `c`, `mode`, `scan`, `rx`, `tx_ok`, `tx_fail`, `drop_rx_full`, `drop_tx_rate`, `drop_out_space`, `bad_len`, `bad_magic`, `q_hwm`, `lease_left_ms`, `heap` |

When the firmware lacks the bridge (default env, or upstream without the PR), `pm.hello` returns the existing `Unknown command: pm.hello` NACK (`firmware/src/comms.cpp:403-405`); the Jetson adapter treats that as "bridge absent" and switches to the configured fallback transport.

#### 4.1.4 Line-length budget (derived)
- `pm.rx` overhead ≈ 72 B (`{"t":"pm.rx",` 13, `"s":"…",` 19, `"c":11,` 7, `"u":4294967295,` 15, `"n":65535,` 10, `"d":"` 5, `"}` 2, `\n` 1). 250 B payload → 336 base64 → 408 B line. 64 B → 160 B. 32 B → 116 B.
- `pm.tx` overhead ≈ 51–61 B → 250 B payload → ≈397 B.
- Binary COBS+CRC alternative (dedicated bridge only): ≈20 B overhead → 270 B / 84 B.

#### 4.1.5 Safety invariants (testable)
1. `pmbridge.cpp` includes no `motors.h` and calls no `motors::`, `comms::noteMotion`, `comms::enqueue`, `comms::lineIn`, `cfgSave`, `Preferences`, `WiFi.mode`, `WiFi.begin`, `WiFi.scanNetworks`, `esp_wifi_set_channel`, `esp_wifi_set_mode` (grep-enforced review check).
2. ESP-NOW payloads are opaque bytes to the UGV; they are never parsed as JSON or CLI.
3. Disabled at every boot; enable is volatile.
4. Callbacks copy/enqueue only; no allocation, locks, logging or serial I/O in callbacks.
5. All queues and lines bounded; overload drops bridge data, never telemetry or commands.
6. The Jetson-side UGV transport adapter has an allowlist: it can emit only `pm.*` (and `ping` for RTT tests) on the UGV link.

#### 4.1.6 Bandwidth budget (derived from VERIFIED buffer facts and REPORTED telemetry size)

| Link | Capacity | Other traffic | Max-size `pm.rx` (408 B) | Typical 64 B (160 B) |
|---|---|---|---|---|
| J6 UART 115200 8N1 | 11,520 B/s | telemetry 5 Hz ≈ 6,000 B/s | ≈13.5 /s | ≈34 /s |
| J6 UART 115200, ProxiMesh-only link, no telemetry | 11,520 B/s | `pm.st` ≈250 B/s | ≈27 /s | ≈70 /s |
| J6 UART at raised `port.baud` 921600 (needs approval, Jetson UART validation) | 92,160 B/s | as above | ≈220 /s | ≈560 /s |
| USB-Serial/JTAG | not baud-limited (REPORTED); bounded by USB FS bulk, 8 KB TX buffer, ≤256 RX chars per loop iteration (≈256 kB/s ingest ceiling at ~1 kHz) | UGV telemetry (20 Hz ≈ 24 kB/s if the UGV maintainer's node subscribes) | expected ≫100 /s (ASSUMPTION; measure) | — |

Verdict: Qorvo raw ranges never cross the UGV link (direct USB). Mesh frames and status fit comfortably on USB; on a 115200 UART they fit only for state summaries (positions, coordination, neighbour digests) at tens of frames per second, so the Jetson must configure bridge-side filtering (magic/type filter) and the networking workstream must budget UGV-bound traffic. Measurement required before committing rates.

### 4.2 Linux runtime local API v1 (`proximeshd`)

- Endpoint: Unix domain socket `/run/proximesh/api.sock` (mode 0660, group `proximesh`); optional TCP `127.0.0.1:7720` for dashboard tunnels; both disabled-by-config except UDS.
- Envelope (one JSON object per line): `{"v":1,"t":"<type>","id":<optional request id>,"ts":<Jetson monotonic ns>,"body":{…}}`.
- Requests: `hello` → `info` (version, node id, role, capabilities, transports); `sub` (`streams`: list of `ranges`, `pose`, `neighbors`, `network`, `coordination`, `diag`, `raw_mesh`) → `ack`; `unsub`; `coord.request` (zone, intent, expiry_ms) → `coord.reply` (granted/denied/pending, expiry, ack id); `coord.release`; `config.get`; `survey.get` (reference coordinates and validity).
- Streams:
  - `ranges`: `{responder, initiator, range_m, var_m2, quality, valid, status, t_acq_ns (Jetson-domain), age_ms, clock_unc_ms, src: "qorvo"|"mesh"}`.
  - `pose`: `{node, frame:"proximesh_map", x, y, z, cov[9] (xyz), valid:"valid|degraded|lost", n_ranges, t_acq_ns, age_ms}` — position of the tag antenna, not of `base_footprint`.
  - `neighbors`, `network` (radio reachability vs ranging coverage vs service topology kept separate, per `ARCHITECTURE.md:6`), `coordination`, `diag` (queue drops, processing delay, bridge counters, transport state).
- Guarantees: cached values never refresh `t_acq`; missing data explicit (`valid:"lost"`); per-client bounded output queue with drop counters; slow clients cannot block the core.
- The same envelope can be carried over a serial link by the standalone-node fallback (ED-35 (b)), so the ROS adapter and dashboard only change endpoint configuration.

### 4.3 ROS 2 interface (adapter `proximesh_ros`, package `proximesh_msgs`)

| Name | Type | QoS | Content / notes |
|---|---|---|---|
| `/proximesh/ranges` | `proximesh_msgs/UwbRangeArray` | SensorData | Raw ranges with ids, variance, quality, validity, acquisition stamp, age, clock uncertainty, responder surveyed position |
| `/proximesh/pose` | `geometry_msgs/PoseWithCovarianceStamped` | SensorData | `frame_id: proximesh_map`; position of `uwb_tag`; orientation identity with very large rotational variance (heading unobserved); `header.stamp` = acquisition time |
| `/proximesh/pose_status` | `proximesh_msgs/PoseStatus` | reliable, transient local, depth 1 | valid/degraded/lost, ranges used, age, geometry metric |
| `/proximesh/neighbors` | `proximesh_msgs/NeighborArray` | reliable, transient local, depth 1 | peer id, last seen age, delivery ratio, distance if available |
| `/proximesh/network` | `proximesh_msgs/NetworkState` | reliable, transient local, depth 1 | routes, bridge state (channel, mode, outages), coordinator reachability |
| `/proximesh/coordination` | `proximesh_msgs/CoordinationState` | reliable, depth 10 | zones, grants, expiries, occupancy uncertainty |
| `/proximesh/coordination/request` | service `proximesh_msgs/RequestPassage` | — | request with expiry; reply grant/deny/pending with ack id; never actuates |
| `/diagnostics` | `diagnostic_msgs/DiagnosticArray` | default | runtime, Qorvo, bridge, API health |
| TF (static, optional) | `base_footprint → uwb_tag` | static | only if the UGV URDF does not declare it |
| TF (optional, opt-in) | `map → proximesh_map` | static/latched | only after documented alignment; never `map→odom` |

Time: wall-clock ROS time on hardware (`use_sim_time` only in simulation); conversion from Jetson monotonic at the adapter. Covariance 6×6 row-major with z inflated for the initial 2D model (FR-04).

### 4.4 Transport adapter abstraction (Jetson side)
`MeshTransport` interface: `open()`, `capabilities()`, `send(dst, bytes)`, `on_receive(cb(src_mac, bytes, t_rx, channel))`, `status()`. Implementations: `UgvJsonLineBridge` (shared UGV link, `pm.*`), `DedicatedBridge` (same `pm.*`, optional binary mode, own USB), `StandaloneNodeApi` (API proxy; mesh handled on the node). Selection by configuration with automatic fallback when `pm.hello` returns `Unknown command`.

---

## 5. No-regression gate (PROPOSED definition)

### 5.1 Configurations
| ID | Firmware | Bridge state | Purpose |
|---|---|---|---|
| R0 | Upstream `main` at recorded SHA, `env:glyph`, pinned resolved toolchain | — | Baseline |
| R0F | R0 under the same RF flood as R5 | — | Baseline under identical RF stress (ESP-NOW floods affect a radio even without ESP-NOW) |
| R1 | Candidate, `env:glyph` (flag off) | compiled out | Must be code-identical to R0 (byte-identical `firmware.bin` with `SOURCE_DATE_EPOCH` and identical build path; otherwise disassembly-identical except timestamp strings). If identical, runtime tests reduce to a smoke test. |
| R2 | Candidate, `env:glyph_pmbridge` | compiled in, never enabled | Code-size/heap/parser effect only |
| R3 | R2 + `pm.enable`, no mesh traffic | enabled idle | ESP-NOW init cost |
| R4 | R3 + representative load | enabled | Planned traffic: e.g., 9 nodes, aggregate ≈50 frames/s received, Jetson TX 10 frames/s, mixed 32–250 B; UGV telemetry at agreed rates; one web client; 20 Hz drive commands (motor power disconnected or wheels lifted) |
| R5 | R3 + saturation | enabled | ≥300 frames/s 250 B broadcast from 2–3 ProxiMesh-owned Glyph generators on the same channel; Jetson TX at protocol cap; malformed `pm.*` stream |
| R6 | R3/R4 + fault matrix | enabled | See 5.4 |

Same board, power, settings (factory defaults plus documented deltas), RF environment, telemetry subscriptions, host software; ≥30 min per configuration, ≥3 randomised repetitions; one 8 h soak for R4. Bridge-enabled runs on the UGV maintainer's actual controller are the acceptance runs; earlier dry runs may use a spare Glyph S3 without the carrier (no motor drivers connected).

### 5.2 Metrics and instrumentation (without changing behaviour)
- Existing telemetry only for acceptance builds: `sys.ctl.hz/max/gap` (motor task), `sys.hz/gap` (main loop), `sys.heap`, `port.rx/tx/err`, `net.*`, `fs/arm/es` (`UGV/firmware/src/comms.cpp:149-236`). Collected on the same link and rate in all configurations.
- Command-path latency: `ping`/`pong` RTT from the Jetson (no motion side effect) p50/p99/max.
- External, non-invasive: logic analyser on LPWM/RPWM of one motor and `MOTOR_EN` (GPIO8) with motor power disconnected (logic-level only) to measure ramp step regularity, failsafe stop time (last `drive` → duty zero; expect `ctrl.timeout` + ramp), estop latency (JSON `estop`, BOOT button) and abrupt resets; Jetson GPIO toggled at command write time as the reference edge.
- Telemetry delivery ratio per link (count received `tel` vs expected), since USB drops are uncounted (`firmware/src/comms.cpp:61-71`).
- Wi-Fi availability: WebSocket connected time, `/api/state` latency, STA reconnect time after router power-cycle, AP availability, scan duration, hotspot client continuity.
- Bridge: `pm.st` counters, queue HWM, lease events, `pm.ch` timeline.
- Test-only instrumentation (min free heap, stack HWM, optional GPIO toggles) only as a matched pair: instrumented-R0 vs instrumented-candidate; never in the acceptance builds and never upstream.

### 5.3 Proposed pass criteria (to agree with the UGV maintainer before testing)
1. R1 code-identical to R0 (or justified diff limited to timestamp strings).
2. Motor task: every 1 s window `ctl.hz ≥ 998`; `ctl.gap` p99 and max not worse than the matched baseline (R0, or R0F for R5) by more than 10 % or 100 µs, whichever is larger; no new gap events > 2 ms absent from the matched baseline.
3. Failsafe stop time and estop latency within baseline ± 1 control period (1 ms) + measurement resolution.
4. `ping` RTT p99: R2/R3 ≤ baseline + 2 ms; R4 ≤ baseline + 5 ms; R5 bounded and recovering within 1 s after flood stops.
5. Telemetry delivery ratio and `port.err` unchanged within run-to-run variance (R2–R4); in R5 any degradation confined to bridge counters.
6. Free heap ≥ baseline − agreed bridge budget (e.g., 16 KiB) and no monotonic decline over the 8 h soak; no resets, WDT or panics.
7. Wi-Fi metrics within baseline variance in R2–R4; no change in scan/reconnect/AP behaviour or timing.
8. Zero motion side effects from any `pm.*` input (verified by fuzzing with motors disarmed and logic analyser on PWM/EN).
Failing any criterion → fix within agreed scope or move to the dedicated bridge (ED-35).

### 5.4 Fault matrix
Scan >60 s in `S_AP` (no hotspot client) and user-triggered `wifi_scan`; AP↔STA transitions (`ap`, `wifi_connect`); router power-cycle (loss >15 s); malformed `pm.*` (overlong 600 B line, bad base64, decoded >250 B, wrong types, empty, non-JSON); serial unplug/replug mid-stream; port open/close with each host tool (pyserial default, pyserial DTR-only change, termios, picocom, Chrome Web Serial) — record any reset; Jetson daemon `kill -9` (lease expiry), Jetson reboot; mesh radio loss and return; RX flood; TX burst above cap; OTA attempt while bridge active (lockout still effective); estop during saturation; `cfg` save (flash write) during bridge activity; BOOT long press; UGV power cycle with Jetson attached.

### 5.5 Bench safety
Wheels off the ground on a stand or motor power disconnected for timing tests; current-limited bench supply (fused) for any powered motor test; no battery in the gate unless fused and approved; BOOT-button estop and a physical power cut within reach; the UGV maintainer present or approving each powered session; no ground driving, no autonomous motion; probe only with lifted wheels; procedure written in `templates/experiment.md` and approved before execution; no claim of validation beyond the runs performed.

---
