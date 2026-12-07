# Evaluation and evidence strategy

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** All acceptance values are proposals until they are frozen before their first run: EVAL-14 freezes the bench-gate run definitions (M1), EVAL-01 freezes the venue experiment definitions, and SYS-08 freezes each Configuration C definition. No result exists yet; no result may be presented as achieved without audited evidence (CON-06).

## 1. Rules

1. **Freeze before run.** Each experiment's or bench gate's definition (objective, configuration, sample plan, metrics, exclusions, acceptance) is committed in a reviewed commit before the first attempt. There are three freeze roots. EVAL-14 freezes the bench gates G03–G07, G09–G11, G13, G15, G16, G18–G20, G22–G24 and G31. EVAL-01 freezes the venue experiments and the venue gates G12 and G14. SYS-08 freezes each Configuration C definition (G30). Every task that produces evidence for a measurement gate depends on that gate's own root in [registers/tasks.json](registers/tasks.json), and every experiment depends on a root. The exemptions are readouts and records with no run definition: the UWB inventory and identity readouts (UWB-02, UWB-04), the board-identity readout at first boot (FW-01), the G05 decision record (UWB-19) and the venue booking (SYS-10). `tools/validate_plan.py` checks that each root names its gates and lies upstream of their evidence. Changes after the first attempt create a new definition version, and the earlier attempts stay recorded.
2. **Every attempt is kept,** including failures and pilots, each with a manifest naming exact `proximesh` (and UGV) SHAs, hardware IDs, registration ID, instrument records and raw-data hashes. Run IDs follow `<class>-<EXP>-<UTC>-<pm7>[-<ugv7>]-a<n>` (ED-42).
3. **Raw data first.** Raw serial taps, event logs and instrument data are stored and hashed before analysis; analysis code is versioned and re-runnable from raw data.
4. **Independent audit.** An evidence auditor who did not run the experiment checks definition, raw data, exclusions and analysis reproducibility; a claim reviewer checks report and deck claims against the ledger (G28).
5. **Status vocabulary.** PASS / FAIL / NOT_RUN / BLOCKED (dependency named) / NOT_APPLICABLE against an exact SHA; the report appendix lists every NOT_RUN and BLOCKED with its reason.
6. **Labels travel with results.** Topology mode (PHYSICAL, RF_REDUCED, RSSI_FILTER, LINK_MASK), position mode (MULTILAT_2D, ROUTE_1D, HALFPLANE_2D), provenance class and obstruction condition appear in every table and figure.

## 2. Metric definitions (ED-10, Q18 — proposed)

| Metric | Proposed primary definition | Secondary (reported, not judged) |
|---|---|---|
| Observation age (T-04) | Age at the consumer's instant of use: acquisition (module clock) to use, summed over measured intervals, plus the uncertainty bound u; target p95(age)+u ≤ 250 ms | Age at arrival |
| Rate (T-02) | Fraction of 1-s windows with ≥5 valid estimates per mobile; target ≥95% of windows | Mean rate |
| Static accuracy (T-03) | Pooled horizontal error over ≥12 surveyed points × 2 sessions; median ≤0.25 m and p95 ≤0.50 m, unobstructed, with cluster-bootstrap CI | Per-point bias and spread; GDOP |
| Expiry (T-05) | Zero uses of observations older than the configured expiry (500 ms default) | Distribution of rejected ages |
| Battery (T-06) | Continuous operation ≥30 min without reset or brown-out per node type | Runtime to cutoff; current per mode |
| Obstructed (T-07) | Error, availability and recovery reported separately from unobstructed results | — |
| Multi-hop (A04) | Delivery ratio with Wilson CI per hop count, latency median/p95, zero duplicate deliveries; forwarding observed with no direct link | Overhead |

## 3. Targets and where they are tested

| Target | Experiments | Gate |
|---|---|---|
| T-01 two simultaneous mobiles | EXP-05, EXP-06, EXP-07 | G06, G14 |
| T-02 ≥5 Hz per mobile | EXP-05 | G06 |
| T-03 median ≤0.25 m, p95 ≤0.50 m | EXP-06 | G14 |
| T-04 age p95 ≤250 ms with clock uncertainty | EXP-09 | G11 |
| T-05 expiry 500 ms configurable | EXP-09 | G11 |
| T-06 ≥30 min battery | EXP-15 | G07 |
| T-07 obstructed reported separately | EXP-04, EXP-08 | — |

## 4. Order of execution

1. EXP-00 (instruments) → EXP-01/02 (homogeneous baselines) → **EXP-03 go/no-go within the G05 timebox**; the result selects the deployed configuration, with the maintainer approving the switch.
2. EXP-05 → EXP-06 → EXP-09 (need ranging firmware, estimator and timestamps).
3. EXP-11 → EXP-12 (need role firmware with routing).
4. EXP-16 → EXP-17 (need the coordinator and the car after G15/G16).
5. EXP-18 and EXP-19 as soon as the gateway exists.
6. EXP-22 rehearsals start as soon as two segments work, so that fallback recordings exist early.

## 5. Ground truth and instruments (ED-43)

- **Static:** tape/laser survey of reference positions, antenna heights and ≥12 ground-truth points; least-squares adjustment with misclosure; survey σ ≤3 cm (EXP-00, G12).
- **Dynamic:** cross-track error on the known lane is the P0 minimum; camera reference on surveyed markers is P1 (EVAL-04); camera framing limited to the arena with consent for anyone recorded (Q33).
- **Timing:** a GPIO timing observer (logic analyser or a spare Glyph) provides ground truth for age and stop latency; it is never an input to the system under test.
- **Power:** USB meters or a shunt where available; cell voltage logs from the node itself otherwise.

## 6. Statistics

Cluster bootstrap over points and sessions for pooled localization errors; Wilson score intervals for delivery and success ratios; medians and p95 with CIs for latencies; exclusions only by pre-declared rules recorded per attempt; no outlier removal after seeing results.

## 7. Evidence storage and publication (ED-42, Q33)

Experiment definitions, manifests, analysis code, summaries and hashes are committed in `proximesh`; large raw files are attached as hashed GitHub Release assets after approval; anything involving people stays local until the maintainer approves publication. Private review records naming agent roles stay outside the public repository (ED-45).

## 8. Reduced depth for a horizon short of MF

- **CUT-3W (≤3 weeks).** No venue experiment runs. The evidence is the stock ranging baselines under the EVAL-14 bench-gate definitions plus host tests; DOC-10 reports every other experiment as NOT_RUN with its reason and runs one independent claim review.
- **A tranche short of MF (MASTER-PLAN §9.2).** P0 experiments only with minimum sample plans; EXP-07 as lane cross-track; EXP-04/08/13/20/21/23 and EXP-14 beyond counters recorded as NOT_RUN with reasons; a single independent claim review in the reduced submission; at least two venue rehearsals once the tranche includes the venue (TR6 onward).
- **Effect on the figures.** The tranche figures are computed at full depth, so they are conservative: reduced depth shortens the work but is not credited in any week estimate.

## 9. Experiment catalogue

| ID | Family | Objective | Requirements | Pri | Environment | Tasks | Gate | Proposed acceptance |
|---|---|---|---|---|---|---|---|---|
| EXP-00 | Instrumentation | Survey, camera reference and clock-sync uncertainties are small relative to targets | A14 | P0 | LIVE | EVAL-13, MECH-07 | G12 | survey σ ≤3 cm; camera error p95 ≤5 cm; sync uncertainty u reported |
| EXP-01 | Ranging | BU03↔BU03 bias/σ/availability versus distance (stock path) | FR-02 | P0 | LIVE | UWB-05 | G04 | characterisation |
| EXP-02 | Ranging | Qorvo↔Qorvo bias/σ/availability versus distance | FR-02 | P0 | LIVE | UWB-03, UWB-08 | G04 | characterisation; custom vs stock within thresholds of UWB-08 |
| EXP-03 | Ranging / interop | Valid mixed Qorvo↔BU03 TWR in both role directions, repeatable across power cycles (Q01) | FR-02, A02 | P0 | LIVE | UWB-11, UWB-23 | G05 | G05 criteria within the ED-20 timebox; otherwise fallback with A02 disposition |
| EXP-04 | Ranging (obstructed) | Effect of body/obstacle NLOS and orientation | T-07 | P1 | LIVE | UWB-13 | — | characterisation, reported separately |
| EXP-05 | Ranging schedule | ≥5 Hz valid estimates per mobile for 2 mobiles with 3–4 references | A05, T-01, T-02 | P0 | LIVE | UWB-15, UWB-18 | G06 | ≥95% of 1-s windows with ≥5 valid estimates per mobile (definition Q18) |
| EXP-06 | Localization static | Unobstructed static error median ≤0.25 m, p95 ≤0.50 m | FR-03, FR-04, A06, A07, T-03 | P0 | LIVE | LOC-13 | G14 | pooled median ≤0.25 m AND p95 ≤0.50 m; VALID integrity per G14 |
| EXP-07 | Localization dynamic | Moving error and validity with two mobiles moving | FR-04, FR-05, A07 | P0 | LIVE | LOC-14 | — | same thresholds reported with motion conditions; cross-track error on the lane is the minimum ground truth (P0 minimum: known-path cross-track; camera reference P1) |
| EXP-08 | Localization obstructed / reference loss | Explicit degradation and bounded recovery under obstruction or reference loss | FR-05, NFR-02, T-07 | P1 | LIVE | LOC-13 | — | no VALID estimate with <3 fresh independent ranges; recovery reported |
| EXP-09 | Freshness | Observation age p95 ≤250 ms with uncertainty; expiry enforced; duplicates never refresh age | FR-05, T-04, T-05 | P0 | LIVE | NET-13, EVAL-05 | G11 | p95(age)+u ≤250 ms; 0 uses beyond expiry; 0 age resets by duplicates |
| EXP-10 | Proximity gate | Gate decisions vs ground-truth distance: false admission and interruption latency | X02 | P0 | LIVE | APP-08 | — | 0 admissions beyond threshold + declared combined uncertainty; latency reported |
| EXP-11 | Communication | Multi-hop forwarding with duplicate suppression, hop limits and expiry | FR-07, A04, A15 | P0 | LIVE | NET-12, SYS-13 | G10 | forwarding observed without direct link; 0 duplicate deliveries; every non-delivery has a drop reason; topology mode labelled |
| EXP-12 | Fault recovery | Relay loss: recovery within bound or explicit unavailable state | NFR-02, B13 | P0 | LIVE | NET-12 | G10 | recovery ≤ declared bound; unavailable state emitted; 0 silent losses |
| EXP-13 | Network load | Load response on ≤9 nodes; monitoring class impact bounded | A15, NFR-01 | P1 | LIVE | NET-12 | — | characterisation; no extrapolation beyond tested nodes |
| EXP-14 | Embedded timing/resources | Task periods, bounded queues and heap under nominal and stress | NFR-01, B09 | P0 | LIVE | FW-11 | G09 | no queue overflow or missed update under nominal; stress reported (P0 for counters; logic-analyser timing P1) |
| EXP-15 | Power | Each node type runs ≥30 min on battery with full functions | T-06, B04, B05 | P0 | LIVE | ELEC-07, EVAL-06 | G07 | ≥30 min continuous without reset or brown-out |
| EXP-16 | Coordination | No conflicting grants; wait/proceed obeyed | FR-08, FR-09, FR-10, A08, A09 | P0 | LIVE | CRD-10, VEH-08 | G16 | 0 conflicting grants; 0 entries without valid grant |
| EXP-17 | Coordination faults | Coordinator loss → no new grants; expiry → car stops within bound; uncertain occupancy unresolved | NFR-03, FR-10 | P0 | LIVE | CRD-10, VEH-06 | G15 | 0 grants during loss; stop latency ≤ declared bound; 0 false clearances |
| EXP-18 | Independence | Operator/laptop disconnect does not interrupt tracking/coordination; gateway reset characterised | NFR-04, CON-04 | P0 | LIVE | DASH-12, EVAL-08 | G31 | no core gap > nominal period; gateway role non-critical if it resets |
| EXP-19 | Dashboard | Ingest, latency, drops, provenance/freshness correctness, replay fidelity | A13, X03, X05 | P0 | SW+LIVE | DASH-12 | G31 | recorder lossless; display latency p95 ≤500 ms (proposal); 100% panels labelled |
| EXP-20 | UGV regression | Bridge disabled/idle/loaded does not regress UGV timing or safety | X13, A11, CON-03 | P1 | LIVE (bench, no motion) | BRG-07 | G18 | limits agreed with UGV maintainer before testing (ED-35) |
| EXP-21 | UGV integration | UGV consumes ranges/pose with documented latency and rate | FR-11, A10, A11 | P1 | LIVE | ROS-07, LNX-11, LNX-07 | — | characterisation; no motion without approval |
| EXP-22 | Demo rehearsal | Run-sheet executes within budget; fallbacks exercised | B13, CON-01 | P0 | LIVE | SYS-06, DOC-06 | G25 | 2 consecutive clean rehearsals; fallback switch ≤60 s |
| EXP-23 | Legacy regression | v0.4 behaviour preserved (4 host tests; bench transfer/gate if hardware allows) | CON-02 | P1 | SW+LIVE | FW-13, BLD-06 | — | all pass; otherwise NOT_RUN/BLOCKED stated |
| EXP-24 | Simulation validation | Engineering model predictions match held-out physical runs within CI | X07 | P3 | SW+DATA | SIM-07 | — | within measurement CI, else validity envelope narrowed |
| EXP-C1 | Research C01–C03 | Geometry/quality-aware reference selection vs fixed/nearest-k at equal ranging budget | C01, C02, C03 | P2 | SW→LIVE | LOC-17, APP-05, EVAL-12 | G30 | predeclared effect size or 'no detected difference' |
| EXP-C2 | Research C05–C07 | Delivery/hop/energy-aware forwarding vs proximity forwarding at equal airtime | C05, C06, C07 | P3 | SW→LIVE | NET-15, EVAL-12 | G30 | as EXP-C1 |
| EXP-C3 | Research C08/C09 | Age/uncertainty-aware coordination vs latest-position | C08, C09 | P3 | SW→LIVE | CRD-11, CRD-12, EVAL-12 | G30 | as EXP-C1 |
| EXP-C4 | Research C10 | Automatic coordinator failover time and grant safety | C10 | P3 | LIVE | CRD-13, EVAL-12 | G30 | 0 conflicting grants |
| EXP-C5 | Research C04/C07 | Adaptive ranging/duty cycling energy vs error | C04, C07 | P3 | LIVE | EVAL-12 | G30 | characterisation |

## 10. Test levels

| Level | Scope | Environment | Cadence |
|---|---|---|---|
| T0 | Static: schema validity, lint, links, manifest completeness, register validation | SW | every PR |
| T1 | Host unit: dashboard ingest/hub/recorder/replay/adapters, analysis metrics, the four v0.4 tests | SW | every PR |
| T2 | Firmware build/static: each target with pinned toolchain, size/partition report, warnings (compile ≠ hardware verified) | SW | every firmware PR |
| T3 | Portable core unit: codec, estimator, neighbour/routing state, policy logic on host | SW | every core PR |
| T4 | Protocol/interop: vectors across ESP32/Linux/host, malformed-frame fuzz, version handling | SW + bench | every protocol PR |
| T5 | Bring-up: per-board power, UART, UWB, display, buttons, battery monitor | LIVE | per board/revision |
| T6 | Timing/resources (EXP-14) | LIVE | per firmware release candidate |
| T7 | Localization (EXP-05…EXP-09) | LIVE | per deployed configuration |
| T8 | Network/fault (EXP-11…EXP-13, EXP-18) | LIVE | per network release candidate |
| T9 | Coordination: exhaustive exploration + EXP-16/17 | SW + LIVE | per coordination change |
| T10 | Power (EXP-15) | LIVE | per power topology |
| T11 | Combined UGV (EXP-20/21) | LIVE (bench) | per bridge build |
| T12 | Dashboard (EXP-19), provenance matrix, headless screenshots, visual review | SW + LIVE | per dashboard release |
| T13 | Simulation verification: determinism, invariants, validation (EXP-24) | SW | per simulation change |
| T14 | Demo rehearsal (EXP-22) | LIVE | MA, MB, final |
| T15 | Documentation: claim audit, figure regeneration hashes, render and inspect PDF/PPTX | SW | MF |

## 11. Requirement coverage (● primary, ○ supporting)

| Requirement | T0 | T1 | T2 | T3 | T4 | T5 | T6 | T7 | T8 | T9 | T10 | T11 | T12 | T13 | T14 | T15 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FR-01 |  |  | ○ | ● | ● | ● |  |  | ○ |  |  |  | ○ |  | ○ |  |
| FR-02 |  |  | ○ |  | ○ | ● |  | ● |  |  |  |  |  |  |  |  |
| FR-03 |  |  |  | ● |  |  |  | ● |  |  |  |  | ○ |  |  |  |
| FR-04 |  |  |  | ● |  |  |  | ● |  |  |  |  | ○ | ○ | ○ |  |
| FR-05 |  |  |  | ● | ● |  |  | ● |  |  |  |  | ○ |  |  |  |
| FR-06 |  |  |  | ● | ● |  |  |  | ● |  |  |  | ○ |  |  |  |
| FR-07 |  |  |  | ● | ● |  | ○ |  | ● |  |  |  | ○ | ● | ○ |  |
| FR-08 |  |  |  | ● | ● |  |  |  | ○ | ● |  |  |  |  |  |  |
| FR-09 |  |  |  | ● |  |  |  |  |  | ● |  |  | ○ | ● | ○ |  |
| FR-10 |  |  |  | ○ |  | ● |  |  |  | ● |  |  |  |  | ○ |  |
| FR-11 |  |  |  | ○ | ● |  |  |  |  |  |  | ● |  |  |  |  |
| FR-12 |  | ● |  |  | ○ | ● |  |  |  |  |  |  | ● |  | ● |  |
| FR-13 |  | ● |  |  | ○ |  |  |  |  |  |  |  | ● |  | ○ |  |
| NFR-01 |  |  | ● |  |  |  | ● |  | ○ |  |  |  |  |  |  |  |
| NFR-02 |  |  |  | ○ |  |  |  |  | ● |  |  |  |  | ● | ● |  |
| NFR-03 |  |  |  | ○ |  |  |  |  |  | ● |  |  |  | ● | ○ |  |
| NFR-04 |  |  |  |  |  |  |  |  | ● |  |  |  | ● |  | ● |  |
| T-01 |  |  |  |  |  |  |  | ● |  |  |  |  |  |  |  |  |
| T-02 |  |  |  |  |  |  |  | ● |  |  |  |  |  |  |  |  |
| T-03 |  |  |  |  |  |  |  | ● |  |  |  |  |  |  |  |  |
| T-04 |  |  |  | ○ |  |  |  | ● |  |  |  |  |  |  |  |  |
| T-05 |  |  |  | ○ |  |  |  | ● |  |  |  |  |  |  |  |  |
| T-06 |  |  |  |  |  |  |  |  |  |  | ● |  |  |  |  |  |
| T-07 |  |  |  |  |  |  |  | ● |  |  |  |  |  |  |  |  |
| CON-02 |  | ● | ○ |  |  | ○ |  |  |  |  |  |  |  |  |  |  |
| CON-03 |  |  |  |  |  |  |  |  |  |  |  | ● |  |  |  |  |
| CON-04 |  |  |  |  |  |  |  |  | ● |  |  |  | ● |  |  |  |
| CON-06 | ● |  |  |  |  |  |  |  |  |  |  |  |  |  |  | ● |
| A13 |  | ● |  |  |  |  |  |  |  |  |  |  | ● |  | ● |  |
| X02 |  |  |  | ● | ○ |  |  | ● |  |  |  |  | ○ |  | ● |  |
| X03 |  | ● |  |  |  |  |  |  |  |  |  |  | ● |  | ● |  |
| X04 |  | ● |  |  |  |  |  |  | ○ |  |  |  | ● |  | ● |  |
| X05 |  | ● |  |  |  |  |  |  |  |  |  |  | ● |  | ● |  |
| X06 |  |  |  | ○ |  |  |  |  |  |  |  |  | ○ | ● | ○ |  |
| X07 |  |  |  | ○ |  |  |  |  |  |  |  |  | ○ | ● |  |  |
| X08 |  | ● |  |  | ● |  | ○ |  | ○ |  |  |  | ○ |  |  |  |
| B13 |  |  |  |  |  |  |  |  | ● | ● |  |  | ○ |  | ● |  |
| B14 |  | ○ |  |  |  |  | ● |  |  |  |  |  | ● |  |  |  |

## 12. Planned claim ledger (seeds; none evidenced)

| ID | Planned claim | Scope | Evidence class | Tasks | Experiments |
|---|---|---|---|---|---|
| CL-01 | Six UWB boards operate as ProxiMesh UWB nodes | A01 | implemented+observed | UWB-13, SYS-05 | EXP-02, EXP-03 |
| CL-02 | Direct Qorvo–BU03 DS-TWR produces ranges in both role directions with stated bias/σ | A02, FR-02 | measured | UWB-11, UWB-23 | EXP-03 |
| CL-03 | Nodes discover peers and hold configurable roles | A03, FR-01 | implemented+observed | FW-15 | EXP-11 |
| CL-04 | Multi-hop delivery ratio and latency over 1–3 hops with zero duplicate deliveries, under labelled topology mode | A04, FR-07 | measured | NET-12 | EXP-11 |
| CL-05 | Relay-loss recovery time or explicit unavailable state within declared bound | NFR-02, B13 | measured | NET-12 | EXP-12 |
| CL-06 | Ranging rate per mobile (≥5 Hz target) under the deployed schedule | A05, T-02 | measured | UWB-15 | EXP-05 |
| CL-07 | Static unobstructed localization median/p95 error | A06, T-03 | measured | LOC-13 | EXP-06 |
| CL-08 | Two mobiles tracked simultaneously (mode labelled: MULTILAT_2D or ROUTE_1D) | A07, T-01 | measured | LOC-13, LOC-14, UWB-18 | EXP-06, EXP-07 |
| CL-09 | Observation age at use p95 (+u) and zero use of expired observations; duplicates never refresh age | FR-05, T-04, T-05 | measured | NET-13 | EXP-09 |
| CL-10 | Zero conflicting grants and zero entries without a valid grant in N trials (safety argument from model check) | A08, FR-09 | measured+derived | CRD-03, CRD-10 | EXP-16 |
| CL-11 | Coordinator loss yields no new grants; expired permission stops the car within measured latency | NFR-03, FR-10 | measured | CRD-10, VEH-06 | EXP-17 |
| CL-12 | Fixed-route car obeys wait/proceed with stop-line repeatability | A09 | measured | VEH-07, VEH-08 | EXP-16 |
| CL-13 | Documented raw-data and service API consumed by a Linux client | A10, FR-11 | implemented+observed | LNX-07 | EXP-21 |
| CL-14 | UGV live tracking consumed on the Jetson (or explicit A11 disposition) | A11 | measured or not achieved | ROS-07 | EXP-21 |
| CL-15 | Bridge on UGV controller shows no regression against agreed criteria | X13, CON-03 | measured | BRG-07 | EXP-20 |
| CL-16 | Proximity gate false-admission rate vs ground truth and interruption latency | X02 | measured | APP-08 | EXP-10 |
| CL-17 | Dashboard is not required for core operation (unplug/replug shows no core gap) | NFR-04, CON-04 | measured | DASH-12, EVAL-08 | EXP-18 |
| CL-18 | Dashboard panels carry correct provenance and freshness labels; replay fidelity | A13, X03, X05 | measured | DASH-12 | EXP-19 |
| CL-19 | Battery runtime per node type ≥30 min without reset | T-06, B04 | measured | ELEC-07, EVAL-06 | EXP-15 |
| CL-20 | Embedded task timing, queue high-water marks and heap minima under nominal/stress load | NFR-01, B09 | measured | FW-11 | EXP-14 |
| CL-21 | Carrier PCB rev A passes ERC/DRC and bring-up (design-rule checks are not electrical validation) | B01 | implemented+observed | ELEC-11, ELEC-12 | — |
| CL-22 | Enclosures fit real boards without degrading ranging beyond threshold | B03 | measured | MECH-04, MECH-05 | — |
| CL-23 | Illustrative simulations depict scenario catalogue (no scalability claim) | X06 | simulated (illustrative) | SIM-06 | — |
| CL-24 | Engineering simulation predicts delivery/recovery within CI of held-out physical runs | X07 | simulated (calibrated) | SIM-07 | EXP-24 |
| CL-25 | v0.4 behaviour preserved (four host tests, fixture parity) | CON-02 | offline verified | FW-13, BLD-06 | EXP-23 |

Wording rules for claims: use measured values with conditions and CIs; never "real-time", "robust", "scalable", "safe" or "accurate" without the measured bound and conditions; simulated results carry their tier label; multi-hop claims name the topology mode.
