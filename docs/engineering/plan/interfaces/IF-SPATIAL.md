# Spatial records: range observation, registration, position estimate, validity, neighbour state, proximity policy

Status: **PROPOSED — not approved.** Interface index IDs: IF-02. Defining tasks: LOC-01, APP-01.

This contract is a planning proposal consolidated from the design investigations for the master implementation plan. It becomes binding only when its defining task is reviewed and merged, and the governing decisions in [registers/decisions.json](../registers/decisions.json) are approved. Field sizes are sizing estimates until golden vectors exist. Decision references (ED-xx) point to the consolidated engineering decisions; the decision register is authoritative. Words such as VERIFIED, REPORTED, DERIVED and RECOMMENDATION keep their evidence meaning from the investigation notes. Nothing here is implemented.

## 4 PROPOSED contracts (logical; field sizes are sizing estimates, not a wire format)

### 4.1 Terminology and topologies
- **Directly measured distance**: a UWB range between two devices (slant, metres). Label MEASURED.
- **Derived position or distance**: computed from measured ranges and registration or models. Label DERIVED, with method: MULTILAT_2D, HALFPLANE_2D, ROUTE_1D, POS_DIFF.
- **Inferred proximity**: from radio reachability, RSSI, hop count or zone co-membership without a range. Label INFERRED; never presented as distance.
- **Topologies**, kept as separate graphs and never merged:
  - **Communication** (who hears whom, link quality, routes);
  - **Ranging** (which UWB pairs are scheduled or obtained);
  - **Spatial** (registered and estimated positions, derived distances, zones);
  - **Service** (coordinator, estimators, gateway/API, logger, with epochs and health);
  - **Policy** (which interactions are currently eligible).
  - Example: the coordinator may be 1 radio hop from the car, have no ranging edge to it, hold the car's spatial state as DERIVED, and serve zone Z.

### 4.2 RangeObservation (raw; FR-05)
| Field | Meaning |
|---|---|
| `obs_id` | (measuring_host_id, session_id, round_seq, peer_device_id). Unique; used for dedup. |
| `mobile_id`, `reference_id`, `initiator_dev`, `responder_dev` | Who ranged whom; vendor pair. |
| `method` | FIRA_DS_TWR / BU03_TWR / OTHER + firmware version ID. |
| `range_raw_mm` | As reported by the device; never modified. |
| `device_status`, `device_quality` | Raw vendor fields passed through (schema-versioned), e.g. status, RSSI/first-path if available. |
| `t_acq`, `clock_id`, `t_acq_unc_ms` | Acquisition time in the first host's clock, device latency compensated, with uncertainty. |
| `round_id`, `slot_offset` | If available; for snapshot grouping. |
| `age_at_tx_ms`, `hops`, `residence_ms` | Age accumulation when forwarded (ED-09). |
| `ingest_result` | ACCEPTED / REJ_MALFORMED / REJ_IMPLAUSIBLE / REJ_RATE / REJ_DUP (+ reason). |
| `calib_id`, `range_corr_mm` | Derived corrected range (bias table version); raw retained. |
| `provenance` | LIVE_HARDWARE / RECORDED / SIMULATED. |

RANGE_SET message: header + up to 8 compact entries (ref ID 1 B, range 4 B, status/quality 2 B, acquisition offset 2 B) ≈ 12 + 4×9 ≈ 48 B for 4 references (sizing only; ESP-NOW 250 B frame, VERIFIED `ProxiMesh.ino:58`).

### 4.3 Registration record and reference beacon (FR-03)
`{frame_id, epoch (monotonic u16/u32 + content hash), refs: [{ref_id, vendor, x_m, y_m, z_ant_m, σ_xy, σ_z, mount_id, orientation, state ∈ {REGISTERED, REGISTERED_UNCONFIRMED, SUSPECT, INVALID}}], survey: {method, distances used, misclosure_m, operator, date}, calib_id, routes: [{route_id, frame_id, polyline: [(x_m, y_m)…], lane_half_width_m, stop_line_s_m, entry_line_s_m, exit_line_s_m, zone_id}], vehicles: [{mobile_id, kind, l_front_m, l_rear_m, half_width_m}]}`. Each `vehicles` entry gives the vehicle's footprint relative to its reporting antenna (front and rear extent along its axis, half-width), which the coordinator's occupancy tests add to the estimate (IF-COORDINATION §4.10). The `routes` entries carry the registered route geometry that ROUTE_1D and the coordinator's route-constrained occupancy test use (IF-COORDINATION §4.10); IF-WIRE distributes them in ROUTE_INFO (0x13) with the registration version, as REFERENCE_INFO does for the references, so every consumer evaluates the same geometry.

Reference beacon: `(ref_id, x, y, z, epoch, state)`, periodic and also sent immediately on a state change.

```mermaid
stateDiagram-v2
  [*] --> UNREGISTERED
  UNREGISTERED --> REGISTERED: survey record loaded and confirmed
  REGISTERED --> INVALID: operator MOVED button / config change
  REGISTERED --> SUSPECT: audit mismatch x3 or FDE pattern
  SUSPECT --> REGISTERED: operator confirms + audit passes
  SUSPECT --> INVALID: operator marks moved
  REGISTERED --> REGISTERED_UNCONFIRMED: reboot (policy option)
  REGISTERED_UNCONFIRMED --> REGISTERED: audit pass or operator confirm
  INVALID --> UNREGISTERED: resurvey required (new epoch)
```
Only REGISTERED references contribute to VALID estimates. SUSPECT or UNCONFIRMED references may contribute to DEGRADED estimates only (configurable; default excluded).

### 4.4 PositionEstimate (POSE)
| Field | Meaning |
|---|---|
| `mobile_id`, `estimator_host`, `est_seq` | Identity and monotonic sequence. |
| `mode` | MULTILAT_2D / HALFPLANE_2D / ROUTE_1D / SNAPSHOT_ONLY / SURROGATE flag. |
| `frame_id`, `reg_epoch`, `calib_id` | Must match the consumer's registry. |
| `state_time`, `clock_id`, `age_at_tx_ms`, `hops`, `residence_ms` | Last measurement update time; age accumulation. |
| `predicted_to_ms` | 0 unless propagated forward (labelled). |
| `x_m`, `y_m`, `z_ant_m` (fixed) | Antenna position in the arena frame (vehicle lever arm documented separately). |
| `vx`, `vy` (optional) | DERIVED course over ground; not heading. |
| `P_xx`, `P_xy`, `P_yy` (+ velocity optional) | Covariance (m²); ROUTE_1D gives along/cross-track. |
| `validity`, `reason_bits` | VALID / DEGRADED / LOST; reasons per §4.5. |
| `n_used`, `n_rejected`, `refs_used_mask`, `hdop`, `resid_rms_m`, `nis_mean`, `age_spread_ms` (newest − oldest acquisition used), `oldest_age_ms`, `iterations`, `converged` | Quality metrics. |
| `provenance` | LIVE_HARDWARE / RECORDED / SIMULATED. |

Sizing: ≈ 40–48 B in a compact encoding.

### 4.5 Validity state machine and proposed thresholds (all configurable; freeze before experiments)
| Parameter | Proposal | Basis |
|---|---|---|
| Range freshness for use, `T_fresh_range` | 300 ms | Tolerates 1 missed round at 5 Hz |
| Snapshot window `W_s` / reorder `W_r` | 60 ms / 30 ms | ≤ 6 cm motion at 1 m/s |
| VALID: accepted fresh ranges (MULTILAT_2D) | ≥ 3 from REGISTERED, non-collinear references | Three non-collinear ranges are the minimum for an unconstrained 2-D fix |
| HDOP VALID / DEGRADED | ≤ 2.0 / ≤ 5.0 | Planning model (Gaussian range noise σ_r = 0.10 m, no NLOS): designed layouts 1.0–1.3 |
| Residual RMS VALID / DEGRADED | ≤ 2.5·σ_r,cal (≈ 0.20 m) / ≤ 0.40 m | Set from the UWB-12 calibration campaign |
| r95 = 2.45·√λmax(P) VALID / DEGRADED | ≤ 0.50 m / ≤ 1.0 m | Aligns with the p95 target |
| Estimate age VALID / LOST | ≤ 250 ms / > 500 ms | NFR, expiry |
| Two-range (prior-supported) operation | DEGRADED; LOST after 1.0 s | No redundancy |
| NIS gate per range | ν²/S ≤ 6.63 | χ²₁ 99% |
| Divergence | ≥ 6 consecutive gated rejections, or mean NIS over 10 updates > 3 | → LOST + re-initialize |
| Promotion hysteresis | 3 consecutive qualifying updates | Demotion is immediate |
| Bounds / speed | Arena + 0.5 m / ≤ 1.5·v_max (per-mobile config) | Plausibility |

Reason bits: INIT, INSUFFICIENT_RANGES, GEOMETRY_POOR, RESIDUAL_HIGH, COVARIANCE_HIGH, STALE, REGISTRATION_INVALID, REF_SUSPECT_USED, FILTER_DIVERGED, OUT_OF_BOUNDS, AMBIGUOUS, CALIBRATION_MISSING.

```mermaid
stateDiagram-v2
  [*] --> LOST: boot (reason INIT)
  LOST --> DEGRADED: snapshot fix with >=3 ranges (init)
  DEGRADED --> VALID: 3 consecutive updates meeting all VALID criteria
  VALID --> DEGRADED: any VALID criterion fails (immediate)
  DEGRADED --> LOST: age > 500 ms, or r95 > 1.0 m, or 2-range > 1.0 s, or divergence, or registration invalid
  VALID --> LOST: age > 500 ms, or registration invalid, or divergence
```
Recovery from LOST always needs a fresh snapshot initialization with ≥ 3 ranges. Two ranges cannot recover without a prior. ROUTE_1D uses the same three states with its own criteria (below).

#### ROUTE_1D validity (fallback F1, ED-20)

ROUTE_1D locates a route-constrained mobile (the car) by its along-route coordinate `s` from one BU03 range plus encoder odometry. It is VALID only under the following criteria; the general "≥ 3 ranges" rule above applies to MULTILAT_2D, not to this labelled mode. All values are proposals, frozen by EVAL-01 (venue experiment definitions) before G14 evaluates the mode.

| Criterion | VALID | DEGRADED | LOST |
|---|---|---|---|
| Range freshness (BU03 pair) | latest accepted range age ≤ `T_fresh_range` (300 ms) | odometry-only propagation ≤ 1.0 s | > 1.0 s without an accepted range, or the route reference not REGISTERED |
| Geometry | lane-end reference on the lane extension, so the range is monotonic in `s` over the lane (\|∂r/∂s\| ≥ 0.9 everywhere on the lane, from the registered geometry) | outside the monotonic segment | — |
| Ambiguity | unique `s` on the registered route segment, consistent with monotonic progress | AMBIGUOUS | — |
| Range–odometry consistency | NIS ≤ 9 for each of the last 3 updates | any of the last 3 updates gated | ≥ 6 consecutive gated updates (divergence) |
| Along-route uncertainty | 2σ_s ≤ 0.30 m | 2σ_s ≤ 0.60 m | 2σ_s > 0.60 m |
| Lane assumption (A5) | car on its lane; cross-track uncertainty = lane half-width | — | lane departure reported by the car |

Promotion needs 3 consecutive qualifying updates; demotion is immediate. The POSE record carries `mode = ROUTE_1D` (also on the wire, IF-WIRE §4.4), `x` = along-route `s` in the route frame and `P_xx` = σ_s², so a consumer never mistakes a ROUTE_1D estimate for a 2-D fix. Coordination treats a ROUTE_1D mobile, holder or not, as outside the inflated zone when its occupied interval along the route, `[s − l_rear − δ, s + l_front + δ]` with δ = k·σ_s + v_max·age + margin, does not overlap the zone's span between the entry and exit lines; `l_front` and `l_rear` (footprint and antenna lever arm) come from the registration record's `vehicles` entry. Clearance needs this in K consecutive fresh VALID estimates (IF-COORDINATION §4.10).

### 4.6 Estimator pipeline (pseudocode contract)
```
on_range(obs):
  validate_ingest(obs)                          # layer 1; record ingest_result
  if rejected: count; return
  rate_check(obs, last[obs.ref])                # layer 2
  reorder_buffer.push(obs)                      # W_r
on_tick(now):
  for obs in reorder_buffer.pop_ready(now - W_r) sorted by t_acq:
     if obs.t_acq < tracker.t - W_r: count_late; continue
     tracker.predict_to(obs.t_acq)               # CV model, q
     nu, S = innovation(obs)                     # 3D fixed-height model, bias-corrected
     if nu^2/S > G_nis: reject; rej_streak++     # layer 4
     else: scalar_update(obs); rej_streak = 0
  snap = snapshot(ranges within W_s)            # closed-form init -> GN/LM WLS, HDOP, residuals, FDE (layer 3)
  if tracker.uninitialised or diverged(rej_streak, nis_mean): tracker.reinit(snap) if snap.ok
  est = assemble(tracker, snap, registry, ages)  # layer 5 plausibility, quality metrics
  validity = vsm.step(est)                       # section 4.5
  publish POSE (every update); RANGE_SET (per round to local API/logger)
```

### 4.7 Neighbor / spatial state entry
```
NeighborEntry {
  node_id, roles{REFERENCE, MOBILE, RELAY, COORDINATOR, GATEWAY}, capabilities{uwb_vendor, can_range_with[]}
  radio   { last_heard_local, rssi_ema, pdr_window, link_dir{IN, OUT, BIDIR}, best_route{next_hop, hops, age} | missing_enum }
  ranging { scheduled: bool, last_obs_id, last_t_acq_age, success_rate_window, quality | missing_enum }
  spatial { kind{REGISTERED, ESTIMATED, ROUTE_CONSTRAINED}, pos, cov, validity, age, reg_epoch | missing_enum }
  service { provides[]{service_id, epoch, health, age} }
  policy  { gate_state per policy_id {UNKNOWN, ADMITTED, DENIED}, evidence_ref, since }
}
```
C01: `knn(self, k, table, now) → [(id, d, MEASURED|DERIVED, σ_d, age)]`. It ranks by d + k·σ_d, excludes entries without fresh spatial state, and reports `excluded_count`.

### 4.8 Proximity policy and gate (per endpoint pair or session)
```
Policy { id, kind ∈ {DIRECT, DERIVED, ZONE, HOP(research)}, d_in, d_out, k_sigma, T_fresh, v_rel_max, zone_id? }
Evidence { kind, obs_ids[], d_hat, sigma_d, age_ms(acq-based), label MEASURED|DERIVED }
d_upper = d_hat + k_sigma*sigma_d + v_rel_max*age     # DIRECT legacy: d_hat = max(raw, filtered), k=0
```
```mermaid
stateDiagram-v2
  [*] --> UNKNOWN
  UNKNOWN --> ADMITTED: evidence fresh AND d_upper <= d_in
  UNKNOWN --> DENIED: evidence fresh AND d_upper > d_in
  ADMITTED --> ADMITTED: evidence fresh AND d_upper <= d_out
  ADMITTED --> DENIED: evidence fresh AND d_upper > d_out  (abort in-progress transfer)
  DENIED --> ADMITTED: evidence fresh AND d_upper <= d_in
  ADMITTED --> UNKNOWN: evidence stale (deny, abort)
  DENIED --> UNKNOWN: evidence stale
```
UNKNOWN is treated as DENY. Source and destination each run this state machine; delivery requires both to be ADMITTED.

## 4.15 GATED_MSG / GATED_BLOB (X02 bounded payloads)
- `GATED_MSG {msg_id, src, dst|zone, policy_id, evidence_summary, expiry_ms, payload ≤ ~180 B}`, followed by an end-to-end `ACK {msg_id, status}`.
- `GATED_BLOB_BEGIN {blob_id, size ≤ 4096, n_chunks ≤ 24, crc32, policy_id, expiry}` → `CHUNK {blob_id, idx, bytes}` → `END` → `NACK-bitmap/ACK`.
- The gate is re-checked at the source per chunk and at the destination per chunk. Abort on DENY or UNKNOWN.
- RAM only. Bounded at one active blob per peer.

---
