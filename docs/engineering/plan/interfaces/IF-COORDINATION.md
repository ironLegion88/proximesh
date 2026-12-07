# Coordination messages, zone state machine, car client, UGV consumer, timing and safety invariants

Status: **PROPOSED — not approved.** Interface index IDs: IF-03, IF-11. Defining tasks: CRD-01, VEH-05.

This contract is a planning proposal consolidated from the design investigations for the master implementation plan. It becomes binding only when its defining task is reviewed and merged, and the governing decisions in [registers/decisions.json](../registers/decisions.json) are approved. Field sizes are sizing estimates until golden vectors exist. Decision references (ED-xx) point to the consolidated engineering decisions; the decision register is authoritative. Words such as VERIFIED, REPORTED, DERIVED and RECOMMENDATION keep their evidence meaning from the investigation notes. Nothing here is implemented.

## 4.9 Coordination messages (all carry: type, version, src, dst, `msg_seq`, coordinator `epoch`, `zone_id`, `expiry_ms`, `age_at_tx` where state is included; no authentication, so no security claim)
| Message | Direction | Key fields | Notes |
|---|---|---|---|
| `REQUEST` | vehicle → C | `req_id` (nonce), route intention (entry arm → exit arm / segment ID), `eta_ms`, `dwell_ms`, `held_lease` (NONE or lease_id), POSE summary, `req_expiry_ms` | Idempotent per (src, req_id) only while the lease it produced is outstanding in the current incarnation (granted and not yet released, expired or cleared): a duplicate then gets the same GRANT re-sent. A duplicate that arrives after that lease ended is dropped and never revives it (T_req row, §4.13). A retransmission of an unanswered REQUEST reuses its `req_id`; a new attempt (after WAIT or after RELEASE) uses a new one. `held_lease = NONE` doubles as a post-reboot release declaration. |
| `GRANT` | C → vehicle | `req_id` echo, `lease_id` (epoch, counter), `lease_ms` D, `enter_by_ms`, `must_exit_by` hint | The client accepts a GRANT only if it echoes the client's single outstanding `req_id` and carries the current epoch, and never for a lease it has released; it times the lease from the first send of that `req_id` (S5). Re-sent only as the REQUEST row allows. The lease reserves the zone and authorises entry; it never extends motion permission. |
| `WAIT` (DENY) | C → vehicle | `req_id` echo, reason {GRANTED_OTHER, OCCUPANCY_UNCERTAIN, REQUESTER_POSE_INVALID, BOOT_GRACE, INTRUSION, QUEUE}, `queue_pos`, `retry_after_ms` | Not an error; the vehicle stays outside. |
| `RENEW` | holder → C | `held_lease` (the lease being renewed), new `req_id`, POSE summary | Granted only under `HolderPredicate` (S2b): same holder, presented lease in the holder record, holder locatable, no other mobile intruding. Also the evacuation path from UNCERTAIN. Every RENEW, duplicates included, is evaluated afresh, never answered from a cache. A renewal keeps the `lease_id` and extends it; an evacuation grant carries a new `lease_id`. |
| `RELEASE` | holder → C | `lease_id`, reason {EXITED, ABORTED_BEFORE_ENTRY}, POSE summary | Retransmitted until `ACK`. |
| `ACK` | both | acked type + id | For GRANT (optional; diagnostic), RELEASE (required), CLEARANCE (none). |
| `CLEARANCE` | C → broadcast | `lease_id` (from the holder record, or NONE), basis {RELEASE+POSITION, RESTART+POSITION, OPERATOR}, time | Emitted at every transition to FREE, which also erases the holder record. Informational to clients, dashboard and UGV. |
| `ZONE_STATUS` (heartbeat) | C → broadcast, period H | `epoch`, `hb_seq`, zone state, holder, `lease_remaining_ms`, queue, `run_enable`, input-health per mobile | Clients detect coordinator loss from this. `run_enable` is the car's only motion permission. It expires T_ctl after the coordinator created it: at receipt the car sets expiry = receipt + T_ctl − (wire age + u), on its local clock (§4.13). |
| `ALERT` | C → broadcast | INTRUSION / HOLDER_LOST / STUCK_IN_ZONE / REF_INVALID | No motion commands to the UGV. |
| `STOP` (optional) | operator/C → car | `reason` | The car's watchdog covers stopping anyway. |

## 4.10 Coordinator zone state machine and safety kernel
```
SafetyPredicate(z, m, now):
  mode == OPERATIONAL (grace elapsed) and coordinator inputs healthy
  zone[z].state == FREE and no outstanding lease for z (acked or not)
  est[m] fresh (age <= T_occ) and validity == VALID   # requester locatable for later clearance
                                                       # (ROUTE_1D mobiles: VALID per IF-SPATIAL §4.5)
  for each registered mobile n != m:
      est[n] fresh and validity in {VALID, DEGRADED} and n holds no lease
      and outside_inflated(z, est[n])                  # 2-D: footprint (registration `vehicles`) + k*sqrt(lambda_max(P)) + v_max*age + margin
  all estimates share the coordinator's reg_epoch
  no active INTRUSION
```
```
HolderPredicate(z, m, now):            # renewal and evacuation grants to the zone's current or last holder (S2b)
  mode == OPERATIONAL (grace elapsed) and coordinator inputs healthy
  m == holder in the coordinator's holder record for z, and the presented lease (held_lease) equals the
  record's prev or cur slot (a NONE slot never matches)
      # record (z, holder, prev, cur), each slot an (epoch, lease_id) or NONE, written to non-volatile storage
      # before each GRANT is sent: prev = the lease the holder presented in the request being answered (NONE for
      # a new holder), cur = the lease in that GRANT (a renewal re-issues cur's lease_id with a new expiry; an
      # evacuation grant gets a new lease_id). The holder's lease is therefore always prev or cur, which covers a
      # crash before the GRANT was sent and a lost evacuation GRANT. Erased at every transition to FREE (each
      # emits CLEARANCE); after a restart the record is the only accepted proof of "last holder".
  est[m] fresh (age <= T_occ) and validity in {VALID, DEGRADED}    # holder locatable, so it can be cleared later
  for each registered mobile n != m:
      est[n] fresh and validity in {VALID, DEGRADED}
      and outside_inflated(z, est[n])                              # no INTRUSION; stale, LOST or AMBIGUOUS counts as inside
  all estimates share the coordinator's reg_epoch
```
No HolderPredicate, no grant: a holder whose claim does not match the persisted record, or that is not locatable, stays stopped, and the zone is freed only by a CLEARANCE: confirmed clearance or a logged OPERATOR_CLEAR (Q36). A holder that has lost its lease altogether (its controller rebooted inside the zone, so it presents `held_lease = NONE`) cannot satisfy HolderPredicate; the operator moves or confirms the car and clears the zone (L2 does not cover this case, L3 does).

For a ROUTE_1D mobile n, holder or not, this is the only definition of `outside_inflated(z, est[n])`, used alike by SafetyPredicate, HolderPredicate, CLEARING, BOOT_GRACE and INTRUSION. The vehicle's occupied interval along the route, `[s − l_rear − δ, s + l_front + δ]` with `δ = k·σ_s + v_max·age + margin`, must not overlap the zone's along-route span `[s_entry_line, s_exit_line]`. Here `s` is the along-route position of the reporting antenna, `l_front` and `l_rear` are the distances from that antenna to the vehicle's front and rear extremes (footprint and lever arm) from the registration record's `vehicles` entry, and the lines come from the registered route geometry (IF-SPATIAL §4.3). A mobile wholly before the entry line (a release before entry, or a lease that lapsed at the stop line) is therefore outside, as is one wholly beyond the exit line. The lane band (lane half-width either side of the route polyline) is the cross-track extent. A ROUTE_1D estimate that is not VALID or DEGRADED is treated as inside.
```mermaid
stateDiagram-v2
  [*] --> BOOT_GRACE: start, epoch = epoch + 1
  BOOT_GRACE --> FREE: T_grace elapsed AND every registered mobile confirmed outside (K fresh VALID estimates outside the inflated zone over >= 300 ms) / CLEARANCE(RESTART+POSITION), erase record
  BOOT_GRACE --> UNCERTAIN: T_grace elapsed otherwise
  FREE --> GRANTED: REQUEST(m) AND SafetyPredicate AND policy picks m / GRANT
  GRANTED --> GRANTED: RENEW from holder AND HolderPredicate / GRANT (renewed)
  GRANTED --> CLEARING: RELEASE from holder / ACK
  GRANTED --> UNCERTAIN: lease expired without RELEASE
  CLEARING --> FREE: K fresh VALID holder estimates outside inflated zone / CLEARANCE(RELEASE+POSITION), erase record
  CLEARING --> UNCERTAIN: holder LOST or seen inside after release / ALERT
  UNCERTAIN --> GRANTED: RENEW or REQUEST from the last holder AND HolderPredicate / GRANT (evacuation lease)
  UNCERTAIN --> FREE: (RELEASE or held_lease=NONE from holder) AND K-position confirmation / CLEARANCE(RELEASE+POSITION), erase record
  UNCERTAIN --> FREE: OPERATOR_CLEAR button (logged intervention) / CLEARANCE(OPERATOR), erase record
```
INTRUSION is an orthogonal flag. It is set when a non-holder's inflated region intersects the zone, it inhibits all new grants and it raises an ALERT. It clears when that mobile is confirmed outside. For a route-constrained mobile (ROUTE_1D), holder or not, "outside the inflated zone" is the along-route interval test above: the occupied interval lies wholly before the entry line or wholly beyond the exit line.

## 4.11 Fixed-route car client
```mermaid
stateDiagram-v2
  [*] --> STOPPED
  STOPPED --> CRUISE: RUN_ENABLE fresh AND route progress known
  CRUISE --> APPROACH: progress >= request point / REQUEST
  APPROACH --> CROSSING: at/before stop line AND lease valid AND remaining >= T_cross+margin AND coordinator fresh
  APPROACH --> WAIT_AT_LINE: reaches stop line without usable lease / motors off
  WAIT_AT_LINE --> CROSSING: same entry condition
  WAIT_AT_LINE --> WAIT_AT_LINE: WAIT or timeout / re-REQUEST every T_retry
  CROSSING --> EXITED: progress >= exit line / RELEASE (retransmit until ACK)
  CROSSING --> STOPPED_IN_ZONE: lease expired / motors off, report
  STOPPED_IN_ZONE --> CROSSING: evacuation lease (GRANT for same holder)
  EXITED --> CRUISE: RELEASE ACKed (cruise allowed meanwhile)
  CRUISE --> STOPPED: RUN_ENABLE expired or local fault or STOP
  APPROACH --> STOPPED: RUN_ENABLE expired or local fault or STOP
  CROSSING --> STOPPED_IN_ZONE: RUN_ENABLE expired or STOP
```
- A lease obtained but with the coordinator lost before entry → do not enter; stay WAIT_AT_LINE.
- Coordinator lost while CROSSING → `run_enable` expires within T_ctl and the car stops inside the zone (STOPPED_IN_ZONE). The car never continues on lease time alone; the zone stays reserved (S8) until the coordinator returns and either grants an evacuation lease to the same holder or confirms clearance (ED-22, ED-34; Q40 confirms the stop policy).
- Recovery: after a coordinator restart (and T_grace, S4) the stopped holder re-sends REQUEST with `held_lease` and position. The new incarnation grants an evacuation lease only when HolderPredicate holds, which requires `held_lease` to match a slot of the persisted holder record; otherwise it frees the zone only by confirmed clearance or a logged operator CLEAR.
- After a reboot the client has no lease: it sends REQUEST with `held_lease = NONE` and position. If it rebooted inside the zone it stays stopped (no motion after reset until the operator arms it, ED-34) and the zone needs a logged OPERATOR_CLEAR.
- The watchdog's motor-disable path does not depend on the application task.

## 4.12 UGV consumer contract (summary)
- Topics/messages: ranges, pose, neighbors, network, coordination, diagnostics (illustrative per `UGV-INTEGRATION.md:33`).
- The coordination constraint has explicit expiry. Absent or expired means forbidden.
- The UGV's client sends REQUEST/RENEW/RELEASE through the Jetson runtime. The UGV planner remains responsible.
- POSE includes the lever arm reference, frame ID, covariance and age. There is no heading claim.

## 4.13 Timing parameters (proposals; configurable; freeze before evaluation)
| Symbol | Proposal | Constraint / rationale |
|---|---|---|
| H (heartbeat, carries `run_enable`) | 150 ms | ≥ 3 heartbeats inside T_ctl and ≥ 4 inside T_cl |
| T_cl (coordinator lost) | 600 ms | > H + RTT_p99 (measure, G10 (1-hop RTT)) |
| RTO / N_r | max(2·RTT_p95, 50 ms) ≈ 100 ms / 3 | 1-hop assumption |
| T_occ (max pose age for decisions) | 500 ms | Spec expiry |
| D (lease) | T_cross_max + T_enter + margin (≈ 8 s in the example) | Renew at D/2. Reserves the zone and authorises entry; never extends motion permission |
| T_enter (enter-by) | 3 s | Otherwise the client must not enter and should RELEASE |
| Entry rule | remaining ≥ T_cross_max + 1 s | Avoids stopping inside the zone |
| K / persistence | 3 updates spanning ≥ 300 ms | Clearance |
| T_grace | D_max + N_r·RTO + drift margin (≈ 9 s) | Restart safety |
| T_ctl (car run-enable) | 500 ms | Motion permission lifetime measured from creation at the coordinator (age-based): at receipt the car sets expiry = receipt + T_ctl − (wire age + age uncertainty u) on its local clock, never later than receipt + T_ctl. Worst case from the coordinator's last heartbeat: motors disabled within T_ctl + T_stop, car stationary within T_ctl + T_halt |
| T_stop (motor disable) | ≤ 100 ms (G15) | From `run_enable` or lease expiry to drivers disabled (STBY low, PWM off) |
| T_halt (wheel stop) | ≤ 300 ms (G15) | From expiry to wheels stationary; S6 (DEMO-PLAN) and G16 judge a stop against T_ctl + T_halt |
| u (age uncertainty) | 10 ms × `hop_count` (proposal) | Configured bound on age not captured in `age_ms` (per-hop quantisation and queueing); `hop_count` from the frame header (IF-WIRE §4.1) |
| Wire lifetimes | ZONE_STATUS `lifetime_ms` = T_ctl; GRANT `lifetime_ms` = T_req, `lease_ms` = D | A message older than its lifetime is never used (S7); lease and motion permission are separate quantities |
| T_req (request validity) | 2 s | Stale requests discarded. The coordinator remembers each granted (src, `req_id`) for T_req after its lease ends and drops a late duplicate; after a restart no grant is made within T_grace > T_req (S4), so no earlier duplicate survives into a new incarnation |
| Drift margin | ≥ 2·100 ppm·D + 10 ms | Crystal ASSUMPTION |

## 4.14 Safety invariants, liveness and assumptions
- **S1 Mutual exclusion of permission**: at any real time at most one vehicle holds a locally valid lease for zone z.
- **S2a No new holder under uncertainty**: a GRANT to a mobile that is not the zone's current or last holder is emitted only when `SafetyPredicate` is true.
- **S2b Holder-only renewal and evacuation**: a GRANT to the current holder (renewal) or to the last holder from UNCERTAIN (evacuation) is emitted only when `HolderPredicate` is true, which includes the two-slot holder record persisted before each GRANT.
- **S3 Clearance before re-grant**: between grants to different holders, the zone passed through FREE by a CLEARANCE: a confirmed clearance of the earlier holder (RELEASE or `held_lease = NONE`, plus K-position confirmation; ED-22), a restart confirmation (BOOT_GRACE with every registered mobile confirmed outside) or a logged OPERATOR_CLEAR.
- **S4 Restart safety**: no grant within T_grace of a coordinator incarnation's start. Clients ignore grants from lower epochs.
- **S5 Lease nesting**: client lease interval ⊆ coordinator lease interval (the client times the lease from the first send of the `req_id` the GRANT echoes, plus bounded drift). This holds for re-sent GRANTs: a GRANT is re-sent only while its lease is outstanding in the current incarnation and accepted only for the client's single outstanding `req_id`, so a released, expired or cleared lease is never revived.
- **S6 Entry discipline**: a compliant client enters only with a valid lease, enough remaining time and a fresh coordinator.
- **S7 Freshness**: no decision uses an observation or estimate older than its expiry. Cached re-sends never reduce age.
- **S8 Expiry ≠ clearance**: lease expiry never moves the zone to FREE.
- **S9 Coordinator loss**: with no coordinator heartbeat, no client enters the zone anew.
- **Physical (measured, not model-checked)**: after lease or control expiry the car's motors are disabled within T_stop and the car is stationary within T_halt (G15).
- **Liveness (measured, not guaranteed)**: L1, with healthy inputs and links every request is granted within bounded wait (FIFO, no starvation); L2, a holder stuck in UNCERTAIN that still holds a lease named in the holder record can evacuate given links (a holder whose controller rebooted inside the zone has no lease and needs L3); L3, the operator clear restores progress.
- **Assumptions to state in the report**:
  - A1 integrity: VALID implies true position within r95, at a tested rate (G14 integrity analysis of EXP-06);
  - A2 compliant clients (the UGV is only monitored);
  - A3 bounded clock-rate drift;
  - A4 no malicious or forged messages (no authentication);
  - A5 the car stays on its route (ROUTE_1D);
  - A6 only registered vehicles are in the arena (untagged obstacles are out of scope).
- **Model-checkable**: S1, S2a, S2b, S3–S6, S8, S9 under loss, duplication, reordering, bounded or unbounded delay, coordinator and client crash/restart, estimate loss, and non-compliant UGV (detection property). S7 is unit/property-tested.

## Watchdog, stop and e-stop behaviour (electrical/vehicle level; firmware implements) (ED-34)
- **Rec:** RECOMMENDATION —
  - Hardware default-off: TB6612 STBY and PWM pulled low by external 10 kΩ (internal pull-downs not relied on); never use GPIO43 or strapping pins for motor signals (UGV precedent `:69`); no motion after reset/brownout until operator **arm** (button) **and** a valid grant.
  - Motion permission: `run_enable` with lease ID and heartbeat sequence, valid until T_ctl = 500 ms (configurable, per spec expiry) after its creation at the coordinator: at receipt the controller sets expiry = receipt + T_ctl − (wire age + u) and measures it on its local clock (no clock sync assumed). Refreshed ≥ 3× per window by ZONE_STATUS (H = 150 ms). The lease (D) governs zone entry, not motion.
  - On expiry, coordinator loss, malformed/duplicate grant, e-stop, encoder stall (commanded PWM but no counts for N ms), end-of-travel limit, motor-bus under-voltage, task-watchdog reset: short-brake for a bounded time, then STBY low. Stop inside the shared zone is allowed; the zone stays "occupied/uncertain" until confirmed clearance (coordination spec).
  - Physical e-stop: latching switch in series with the motor bus (rated ≥ 2× measured stall current of all motors; switch rating in inventory unknown), plus a GPIO sense line. Inline fuse on the motor bus.
  - Bench-verify stop latency (expiry → PWM off) with a scope/logic analyser; target to be set by maintainer (ASSUMPTION ≤ 100 ms).
