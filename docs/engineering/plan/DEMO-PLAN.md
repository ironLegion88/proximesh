# Demonstration and simulation strategy

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** The demonstration length, format and venue are unknown (Q17, Q04); the run-sheet below is a draft sized for a 10–12 minute block and is re-cut by DOC-06 once Q17 is answered. No segment may show a capability that has not been verified on the build being demonstrated.

## 1. Principles

1. **Demonstrate the evaluated build** (Q39, recommended): the demonstration uses the exact SHAs frozen at G27; any change after the freeze re-runs the affected experiments.
2. **Every view is labelled.** Each dashboard panel carries its provenance class (LIVE_HARDWARE, DERIVED, RECORDED, SIMULATED-ENGINEERING, SIMULATED-CALIBRATED, ILLUSTRATIVE, MOCK) and freshness; RECORDED segments state run ID and date aloud and on screen.
3. **The laptop is not a hidden dependency.** One segment unplugs the operator link to show that tracking and coordination continue (NFR-04, EXP-18).
4. **Safety overrides the script.** Any unexpected motion ends the segment through the kill switch; the car moves only after G15/G16; the UGV moves only with the UGV maintainer's approval and presence.
5. **Fallbacks are rehearsed, not improvised.** Every live segment has a recorded fallback captured during a venue rehearsal (EXP-22), and the fallback ladder is exercised at least once in rehearsal.

## 2. Demonstration scope by configuration

| Configuration | Live content | Recorded or simulated content |
|---|---|---|
| CUT-3W (≤3-week default, MASTER-PLAN §9.1) | Bench session only: the six UWB boards brought up and the stock ranging baselines, run under the frozen EVAL-14 definitions; no mesh, tracking, coordination or car | A recording of that bench session as the fallback; host-test output for A06. Nothing is shown as live that was not run live, and every A item not shown carries its disposition (DOC-10) |
| A (minimum) | Discovery and topology; two-mobile tracking (or F1 labelled ROUTE_1D + 2-D); multi-hop with relay loss; proximity-gated message; shared-zone coordination with coordinator loss and watchdog stop; operator disconnect | Replay of a venue rehearsal; static accuracy and age results as figures |
| B (target) | Above, on PCB/perfboard nodes in enclosures, with orchestrated fault injection from the dashboard (C2 commands), diagnostics and power panels, ROS 2 view on the Jetson | Illustrative large-scale simulations (ILLUSTRATIVE, no scalability claim) |
| C (gated) | Only extensions that passed G30 with results | Engineering simulations labelled SIMULATED-ENGINEERING or, with calibration evidence, SIMULATED-CALIBRATED |

## 3. Draft run-sheet

Assumes a 10–12 minute demonstration block. The real duration is unknown (Q17). Uses the evaluated build only (Q39, recommended yes). Fallback ladder: L1 reduced live → L2 RECORDED replay of the venue rehearsal (band and verbal statement give the run ID and date) → L3 MP4 of that replay → L4 annotated screenshots.

**Pre-flight (T−60 to T−5 min), checklist recorded in the D-run manifest:**
1. Area cordoned; vehicle kill switch tested; car watchdog test on stand (permission expiry stops wheels); UGV only with approval and the UGV maintainer present.
2. References on surveyed marks; dashboard census shows the registration ID and firmware build hashes matching the manifest.
3. Batteries charged and IDs recorded; laptop on mains with sleep, notifications and updates off; browser kiosk at projector resolution.
4. Wi-Fi channel survey noted; ESP-NOW channel recorded.
5. Recorder started with a `D-` run ID.
6. Fallback assets (recordings, MP4s, screenshots) on local disk and a USB stick; offline replay tested on this laptop; optional second laptop with the same assets.

| Seg | Time | Shows (requirements) | Live action | Dashboard view | Success signal | Fallback trigger → action |
|---|---|---|---|---|---|---|
| S1 | 1:00 | Discovery and live topology (FR-01, FR-06, X03) | Power nodes on in sequence | Census + topology (radio, ranging) | nodes appear with roles; links fresh | node missing after 30 s → continue (L1), naming the absent node; gateway failure → L2 |
| S2 | 2:00 | Spatial tracking of car + second mobile with quality and age; pedestrian obstruction (FR-04/05, A07) | Car runs route; second mobile (UGV if approved, otherwise a carried mobile); a person blocks a reference | Spatial + ranges | tracks VALID; obstruction shows DEGRADED and then recovery | no fix in 20 s → L1 single-mobile configuration, stated as such; otherwise L2 |
| S3 | 1:30 | Multi-hop and route recovery (FR-07, B13) | Far node sends; switch relay R2 off (physical; C2 in P1) | Topology routing layer + event log | hop path shown; failure detected; alternative route or explicit UNAVAILABLE | no detection within the design bound + 10 s → L2 |
| S4 | 1:00 | Proximity-gated messaging (X02) | Carry a handheld node across the threshold; block ranging to force stale | Gate panel | admit inside, deny outside and on stale, with reason | gate not ready → L2 (recorded gate run from the venue rehearsal) |
| S5 | 0:45 | Conditional file sharing (X08, optional) | Small file within range | Messaging panel | completes with hash match | drop first if overtime or if X08 is excluded |
| S6 | 2:00 | Shared-zone coordination, coordinator loss, watchdog (FR-08–10) | Car requests the zone; second mobile conflicts; unplug coordinator; let permission expire | Coordination + spatial | WAIT/PROCEED correct; no new grants during loss; car at a standstill within T_ctl + T_halt of the coordinator's last heartbeat (G16; IF-COORDINATION §4.13) and stays stopped until recovery | any unsafe or unexpected motion → kill switch and stop the segment, then L2 |
| S7 | 0:45 | Sensors, timing, power, diagnostics (B14) | none | Diagnostics/power | counters live with ages | → screenshots (L4) |
| S8 | 0:45 | Operator disconnect | Unplug the laptop USB for 30 s, then replug | Band DISCONNECTED → gap marker | node displays and coordination continue | if EXP-18 showed gateway reset on connect → show the recorded EXP-18 run instead |
| S9 | 0:45 | Recording and replay (X05) | Replay S3 at 2× | Band "RECORDED <run_id>" | identical sequence | → MP4 (L3) |
| S10 | 1:00 | Simulation catalogue (X06/X07) | Switch to the simulation workspace | Banner ILLUSTRATIVE / SIMULATED-ENGINEERING + assumptions table | labels visible; scale claim explicitly disclaimed | → slide |

Overtime drop order: S5, then S10 (slide only), then S7, then S8 (recorded), then S9 merged into S3.

Close: stop the recorder, finalise the manifest, copy the run to two media, record hashes.

## 4. Simulation strategy (ED-41)

| Tier | Purpose | Tool | Label | Claims allowed |
|---|---|---|---|---|
| Design aid | Geometry/HDOP maps (LOC-12), UWB capacity model (UWB-14), coordination explorer (CRD-03) | Python + numpy; stdlib explorer | DERIVED / MODEL | Design rationale only |
| Core-in-the-loop | The portable core against simulated links (NET-09) | C core + Python harness | SIMULATED-ENGINEERING | Logic correctness; never physical performance |
| Engineering model | Network delivery and recovery with link models (SIM-01/04/08) | Stdlib discrete-event kernel | SIMULATED-ENGINEERING | Predictions to be checked against physical runs |
| Calibrated model | Same, calibrated on held-out physical runs (SIM-07, EXP-24) | As above | SIMULATED-CALIBRATED | Predictions within the validated envelope only |
| Illustrative | Large-scale application scenarios for the presentation (SIM-06) | Dashboard workspace | ILLUSTRATIVE | None beyond depiction; scale explicitly disclaimed |

Simulation never stands in for a P0 measurement; a simulated result in the report or deck carries its label in the figure itself.

## 5. Rehearsals and readiness

- At least three venue rehearsals (EXP-22), one with a forced fallback; two consecutive clean rehearsals are the acceptance criterion (G25 for MA, again before final).
- The rehearsal recording becomes the L2 fallback; MP4 (L3) and annotated screenshots (L4) are exported from it and stored on local disk and removable media.
- A pre-flight checklist (above) is recorded in the demonstration run manifest; the demonstration itself is recorded with a `D-` run ID.

## 6. Dependencies

DOC-06 owns the run-sheet and fallback kit (deps DASH-04 replay, SYS-06 integration). EXP-22 is executed under SYS-06 (MA) and before final submission. The dashboard presentation mode is DASH-11.
