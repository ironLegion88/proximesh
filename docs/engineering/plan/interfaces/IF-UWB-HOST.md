# UWB module-to-host contract, scheduler and PHY configuration

Status: **PROPOSED — not approved.** Interface index IDs: IF-04. Defining tasks: UWB-16 (contract tests), UWB-07 (custom firmware).

This contract is a planning proposal consolidated from the design investigations for the master implementation plan. It becomes binding only when its defining task is reviewed and merged, and the governing decisions in [registers/decisions.json](../registers/decisions.json) are approved. Field sizes are sizing estimates until golden vectors exist. Decision references (ED-xx) point to the consolidated engineering decisions; the decision register is authoritative. Words such as VERIFIED, REPORTED, DERIVED and RECOMMENDATION keep their evidence meaning from the investigation notes. Nothing here is implemented.

## Multi-mobile ranging scheduler (A05, Q03) (ED-17)

- **Affects:** A05, A07, A15/A16/A17 (expansion headroom), FR-04, FR-06, NFR rate/age, Q03.
- **Class:** mandatory design; requires approval.
- **Airtime estimate (ASSUMPTION: derived from IEEE 802.15.4z BPRF constants: preamble symbol for 64 MHz PRF with length-127 codes = 508 chips at 499.2 MHz ≈ 1.0176 µs; SFD 8 symbols; PHR 19 bits at 850 kbps ≈ 19.5 µs; payload at 6.81 Mbps ≈ 0.128 µs/bit plus 48 Reed-Solomon parity bits per ≤330-bit block):**

| Frame (bytes incl. FCS) | PLEN 64 | PLEN 128 |
|---|---|---|
| Poll (12) | ≈111 µs | ≈176 µs |
| Response (16) | ≈115 µs | ≈181 µs |
| Final (28, three 40-bit timestamps) | ≈128 µs | ≈193 µs |
| Report (24) | ≈124 µs | ≈189 µs |

- **One DS-TWR + report exchange** with reply delays of 0.8 to 1.0 ms (to cover the BU03 STM32): about 2.6 to 3.2 ms per mobile↔reference pair. Four references in sequence give about 11 to 13 ms; with guard, a **15 ms window per mobile round** (ASSUMPTION until measured). The one-to-many variant with 1 ms slots needs about 10 ms.
- **Capacity:** 2 mobiles × 5 Hz = 10 rounds/s × 15 ms = 150 ms of channel time per second, **15% occupancy**, delivering 40 ranges/s. At 10 Hz per mobile, 30%. The channel is not the bottleneck; MCU turnaround and coordination are.
- **Collision analysis:** two unsynchronised periodic mobiles (period T = 200 ms, window W = 15 ms) overlap with probability ≈2W/T ≈ 15% per round. Because their crystals differ by only ppm, the relative phase drifts by about 4 µs per round at 20 ppm. An overlap, once started, can persist for thousands of rounds (minutes), so losses come as **bursts**, not independent drops. Random per-round jitter (pure ALOHA) turns this into ~15% independent loss, cutting 5 Hz to about 4.25 Hz, which misses the target. Hidden terminals are also likely: two mobiles far apart may not hear each other while a reference hears both.
- **Alternatives:** (1) ALOHA with jitter. (2) Mobile listen-sync (each mobile hears the other's Poll and places itself at +T/2). (3) **Beacon-synchronised TDMA**: a designated reference transmits a short UWB beacon each superframe; mobiles align their windows to it. (4) ESP-NOW-distributed schedule/time. (5) Stock FiRa sessions (not viable for many-to-many, stock FiRa limits).
- **Recommendation:**
  - **Beacon-synchronised TDMA over UWB only.** Superframe T_SF = 200 ms for bring-up (5 Hz). Target T_SF = 100 ms (10 Hz) for evaluation if airtime and CPU allow, because 5 Hz alone leaves little margin for p95 consumer age ≤250 ms.
  - Slot plan: [beacon ≈0.3 ms][mobile window 1][mobile window 2][spare window(s) for a third mobile (A17) and retries][idle].
  - Timing master = lowest-ID Qorvo reference alive; the next Qorvo reference takes over after N missed beacons. BU03 references stay pure responders (keeps the STM32 port small).
  - References are passive, always-RX responders and need no schedule knowledge. Mobiles freewheel on their crystal if the beacon is missed (20 ppm ⇒ 2 µs per 100 ms, so minutes of holdover). Mobiles fall back to listen-sync plus random backoff if no beacon is heard. A missing range is reported with an explicit status, never silently cached.
  - The slot table, superframe and PHY configuration ID are static configuration stored in module flash. ESP-NOW may distribute or update that configuration and carries telemetry to the coordinator/dashboard, but **UWB timing has no runtime dependency on ESP-NOW**. ESP-NOW (2.4 GHz) and UWB (6.5/8 GHz) do not share spectrum.
- **Validation:** G06 (homogeneous first, then mixed). Log per-round outcomes, sync state, collision/timeout counters, and age at module output.
- **Approval:** maintainer (A05 design); independent review of the timing analysis.

## Raw measurement contract (module → host) (ED-18)

- **Affects:** FR-05, FR-06, FR-11, FR-13, A10, B11, B12, X12, Q06, Q09.
- **Class:** mandatory (some contract); the exact wire format needs approval (SPECIFICATION "no final wire format selected").
- **What stock firmware can expose:** Qorvo CLI/UCI gives sequence/block index, per-peer MAC address, status, distance in cm, RSSI, and diagnostics on request. There is **no module-clock acquisition timestamp**; the best proxy is block_index × ranging interval plus host receipt time. BU03 USB gives a Timer (units unknown), TagID, AncID, Seq, Mask, raw and filtered ranges for up to 8 anchors, with no quality data. BU03 UART2 gives filtered ranges only. The PDOA-mode record adds first-path and RX levels.
- **Recommended contract v1 (custom firmware; RECOMMENDATION):**
  - **Transport:** UART for the Glyph (115200 minimum; 460800 or 921600 if validated) and USB CDC for the Jetson (nRF52833 J20). Binary frames encoded with COBS and delimited by 0x00, CRC-16/CCITT over header + payload, little-endian, versioned header (`ver`, `msg_type`, `len`, link `seq`). A text CSV debug mode can be selected by command.
  - **RANGE record (one per peer per round):**
    - `module_id` u16, `peer_id` u16, `role` u8, `method` u8 (DS-TWR/SS-TWR/FiRa), `round_seq` u32 (carried over the air so both ends agree).
    - `t_acq_us` u64: module monotonic µs at the Poll TX RMARKER of this exchange, converted from the 40-bit DW time base (which wraps about every 17.2 s, ASSUMPTION).
    - `t_out_us` u64: module µs when the record was queued for the host.
    - `range_mm` i32, raw ToF range with antenna delay applied; no smoothing. Per-pair bias correction stays on the host so raw values are retained (FR-05).
    - `status` u8: OK, RESP_TIMEOUT, FINAL_TIMEOUT, REPORT_TIMEOUT, RX_ERR (PHR/CRC/SFD), TX_LATE, IMPLAUSIBLE, CALIB_MISSING, NOT_SCHEDULED.
    - `rx_level_cdbm` i16 and `fp_level_cdbm` i16 (local), `peer_rx_level_cdbm` i16 and `peer_fp_level_cdbm` i16 (from the Report), `cfo_ppm_x100` i16, `nlos_hint` u8 (first-path vs total power difference or driver NLOS diagnostic, 0 to 100), `config_id` u8 (PHY), `calib_id` u16 (antenna-delay set), `temp_cC` i16.
    - About 47 B payload, about 55 B framed.
  - **ROUND_SUMMARY** (optional, per round): round_seq, t_acq_us, refs attempted/ok, window offset, sync state, beacon source ID.
  - **STATUS** at 1 Hz: firmware version + build hash, uptime, role, IDs, superframe/slot configuration, sync state, counters (tx, rx_ok, rx_err, timeouts, late_tx, suspected collisions, host-queue drops and high-water), supply voltage, temperature, config_id, calib_id.
  - **Commands** host→module with ACK: set role/IDs/peer list/superframe/PHY config/antenna delay (flash write with version bump), start/stop, get status, reboot to bootloader (optional).
- **Rate:** per mobile, 4 references × 5 to 10 Hz = 20 to 40 records/s, about 1.1 to 2.2 kB/s. That is ≤19% of a 115200 UART (11.52 kB/s, UGV-INTEGRATION.md:29), so it adds little to the UGV link budget if multiplexed.
- **Clock domain and age:** the host keeps module and host clocks separate. It estimates the offset `host_rx_time − t_out_us` with a lower-envelope (minimum) filter over a window. Age = host_now − (t_acq_us + offset). Uncertainty = serial transfer time + scheduling jitter, recorded per record or session. This avoids clock synchronisation while satisfying FR-05/Q06 (cached values never refresh acquisition age).
- **Validation:** host-side golden fixtures and fuzz tests (UWB-16); end-to-end age measurement in G06.
- **Approval:** maintainer + independent protocol review.

## BU03 host interface while BU03 stays stock (ED-18)

- **Affects:** FR-05, FR-11, legacy F5 follow-up, fallback F1.
- **Class:** discretionary.
- **Alternatives:** UART2 37-byte frame (filtered only, no tag ID/seq/time) vs STM32 USB VCP `CmdM:4` record (raw + filtered + TagID + AncID + Seq + Mask + Timer). An ESP32-S3 can read USB only as a USB host. CDC-ACM host on ESP32-S3 is possible in ESP-IDF (ASSUMPTION) but complicates power and wiring.
- **Recommendation:** for PC-side characterisation use USB VCP (rich data). For an embedded host use UART2, but set `kalman_enable=0` (AT+SETDEV) if testing shows that makes the "filtered" slot carry unfiltered values (unverified). Validate units, checksum rule and length byte from captures before enabling strict checksum (resolves the F5 follow-up in LEGACY-BASELINE.md). Put the reporting board (anchor 0) where its consumer is; for a single pair, the roles can be swapped so the board on the car is the reporting one (ASSUMPTION: anchor 0 is the reporting role, per the Ai-Thinker BU03 kit step-by-step tutorial (2024-10-08), p. 4).
- **Approval:** firmware workstream reviewer.

## Fallback disposition if G05 fails (ED-20)

- **Affects:** A02, A06, A07, A09, FR-02, FR-04, Q01.
- **Class:** mandatory contingency; needs maintainer approval (scope disposition).
- **Options:**
  - **F1 (recommended contingency):** 3 Qorvo references + 1 Qorvo mobile on the UGV. Stock one-to-many FiRa works for this, and custom firmware is better if available. The fixed-route car is tracked by **route-constrained 1-D estimation from the BU03 pair**: one BU03 fixed at a surveyed point, one on the car.
    - Technical soundness: with route p(s) known and anchor a, solve |p(s) − a|² = r² − Δh² for s.
    - It is well-posed where r(s) is monotonic. Best placement: the anchor on the extension of a straight segment, at least about 1 to 2 m beyond its end, so dr/ds ≈ 1.
    - Near the anchor and where the route is tangential to the range circle, the estimate is ill-conditioned (dr/ds → 0).
    - On loops or non-monotonic segments there are two solutions. These are resolvable with a forward-only motion prior and continuity, plus wheel odometry if available.
    - A car off-route by lateral offset e produces error up to about e·tan(angle) (ASSUMPTION geometry).
    - Validate against surveyed markers along the route.
    - **Label:** "Mobile 2 tracked by single-range, route-constrained 1-D estimation (BU03 pair); not 2-D multilateration." A02: "Not achieved — gate G04–G06 failed, evidence <ID>". A07: "Partially met (one 2-D tracked mobile + one route-constrained mobile)". Never present it as dual 2-D tracking.
  - **F2:** 2 Qorvo references on one edge of the arena + 2 Qorvo mobiles, using half-plane disambiguation (the 2-D two-circle ambiguity is resolved because the arena is on one side of the reference baseline). Both mobiles get 2-D estimates, but there is no redundancy, geometry is poor near the baseline, any reference loss means total loss, and custom many-to-many firmware is still needed. The BU03 pair stays a separate 1-D or gate demo. Label: "2-D with half-plane constraint, two references".
  - **F3:** 3+1 Qorvo only; BU03 pair as a separate pairwise/proximity-gate demonstration (historical v0.4 behaviour); car not tracked. Weakest for A07.
- **Recommendation:** F1, with an explicit A02 disposition record. Consider F2 only if both mobiles must have 2-D estimates for the coordination demo.
- **Validation:** fallback gate G05 (section 4).
- **Approval:** maintainer (scope/claims), independent evidence review.

## PHY configuration for custom protocol (ED-17)

- **Affects:** FR-02, NFR accuracy and rate.
- **Class:** discretionary, informed by tests.
- **Alternatives:** channel 5 vs 9; PLEN 64 vs 128; code 9 (ch5/ch9 64 MHz PRF); SFD 8-symbol (IEEE 4z or DW-proprietary); 6.8 Mbps; STS off vs on.
- **Recommendation:** start with **channel 5**: it is the historical BU03 setting, has lower free-space loss, and is inside the reported approval set. Use code 9, PLEN 128, PAC 8, 6.8 Mbps, 8-symbol SFD, STS off, standard PHR. Then measure channel 9 and PLEN 64 (shorter airtime and within the reported approval envelope) and pick by link margin and stability. STS stays off for interop and simplicity (no security claim; SPECIFICATION already says no authenticated ranging). Every record carries `config_id`.
- **Validation:** G05/4 at each candidate configuration; RX level and success rate vs distance.
- **Approval:** firmware reviewer; regulatory note if channel use is restricted locally (open question).
