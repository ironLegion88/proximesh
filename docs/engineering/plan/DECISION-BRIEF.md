# Maintainer decision brief

Status: **CANDIDATE — every entry is a PROPOSAL awaiting a maintainer ruling.** Full records (alternatives, feasibility, resources, risks, compatibility, evaluation impact, rationale, validation) are in [registers/decisions.json](registers/decisions.json); questions are in [registers/questions.json](registers/questions.json). Approved entries are promoted to `D28+` in the accepted register by SYS-11; nothing here edits the accepted registers.

How to respond: for each item, **approve**, **approve with change**, **defer to its needed-by milestone**, or **reject** (naming the alternative). Unanswered Tier 1 items block M0.

## 1. Most urgent: delivery horizon (Q17 → ED-01, ED-20)

The deadline, rubric and demonstration format are unknown. Everything else in this brief is horizon-independent except the cut-line.

| If the horizon is… | Recommended ruling |
|---|---|
| ≤3 weeks | Adopt the default cut-line **CUT-3W** (§1.1, MASTER-PLAN §9.1). Full Configuration A does not fit: on the plan's own numbers H1 needs about 105 maintainer bench days. CUT-3W starts after G00 (4.5 working days), freezes evidence at T−5 and spends the last five days on the reduced submission: report, deck, bench or recorded demonstration, claims review and release. It is sized to fit four producer sessions and the maintainer's single bench lane in each window, and it has zero float. It delivers bench and host evidence only; no A item is demonstrated live, and every A item is reported with its CUT-3W disposition. |
| 4–6 weeks | Not enough for full H1 (about 105 bench days, AS14), unless bench time is shared or the bench share proves lower in M0–M1. Recommended: CUT-3W, then the tranches TR1, TR2, … in order (MASTER-PLAN §9.2), with SYS-12 re-baselining from the velocity measured in M0–M1. On the plan's window-aware lower bounds (G00 first, the maintainer's bench work in series, a five-day reduced submission at the end), four weeks reach only CUT-3W, and six weeks reach TR1 (28.5 working days) at any session count; maintainer review comes on top. F1 is the planning route; the custom route uses spare bench time (TR10). |
| ≥8 weeks | Eight weeks reach TR2 with four producer sessions (38.2 working days) and TR3 with six (38.3). From TR5 on, the maintainer's bench time binds at any session count; H1 in full (TR10) is about 109 working days, roughly 22 weeks. Plan for the tranches in order; H2/H3 only once SYS-12 shows H1 fits; C through G30. |

### 1.1 Default ≤3-week cut-line (CUT-3W)

Computed from [registers/tasks.json](registers/tasks.json) under AS14 (1 EU ≈ one focused person-day; about 40% of a hardware, live, mixed or software-then-hardware task's EU needs the maintainer at the bench). CUT-3W is the dependency closure of the terminal tasks recorded in [registers/milestones.json](registers/milestones.json) (`cut_lines`) on the fallback route. Every task in it has an earliest finish of at most 15 EU, every evidence task at most 10 EU (the T−5 freeze), and the work in each window fits the stated producer sessions and the maintainer's single bench lane; `tools/validate_plan.py` recomputes all of it.

| | Tasks | EU | Bench-bound EU | Maintainer bench days | Earliest finish |
|---|---|---|---|---|---|
| **CUT-3W** | 19 | 38.0 | 17.5 | ≈7.0 | 15.0 (evidence frozen at 10.0) |
| H1 (shortest route to MA and MF) | 144 | 475.5 | 262.0 | ≈104.8 | 71.0 (fallback) / 84.5 (custom, which needs the H2 tasks UWB-14 and UWB-15), at MF |
| All Configuration A tasks | 174 | 593.5 | 336.5 | ≈134.6 | 71.0 (fallback) / 84.5 (custom), at MF |

| CUT-3W window | Working days | Maintainer bench days | Producer EU (capacity at four sessions) |
|---|---|---|---|
| G00: plan accepted, first issue wave (SYS-01, SYS-04, SYS-11, SYS-12, SYS-02) | 0–4.5 | — (governance rulings) | — |
| Evidence | 4.5–10 (5.5) | 5.0 of 5.5 | 20.5 of 22 |
| Reduced submission (DOC-10, T−5 to T) | 10–15 (5) | 2.0 of 5 | 3.0 of 20 |

CUT-3W has zero float: its earliest finish is exactly the 15-day limit, so any slip on its longest chain moves it past three weeks. The earliest-finish figure alone is not enough, because only governance can run before G00 and evidence must stop at the freeze; the window table shows that the evidence work fits four producer sessions and one bench lane with 1.5 EU and 0.5 bench days to spare. The maintainer's time is the tightest resource: the first 4.5 days are G00 rulings and almost all of the evidence window is bench work, so reviewing the producers' output must fit the remaining half day and the submission window. If G00 finishes sooner than its 4.5 EU estimate, the evidence window grows day for day. More producer sessions add host-only work inside the window, 5.5 EU per extra session (for example LOC-02 and LOC-04 to complete A06's host evidence, then CRD-05 and APP-01); they cannot add bench work. **No A item is demonstrated live under CUT-3W.** Per-item dispositions are in MASTER-PLAN §9.1. In summary:

- bench evidence: A01;
- partial (stock baselines under frozen bench-gate definitions): A14;
- host-tested only: A06 (spatial contracts, range ingest and validation);
- NOT ACHIEVED: A02 (neither stock characterisation, restore proof nor the G05 decision point is reached), A03, A04, A05, A07, A08, A09, A10, A11, A12, A13, A15, A16, A17 and X02.

The maintainer accepts or changes CUT-3W at G00; SYS-12 records the result.

Also needed: the course's AI-use disclosure rule and FleetMesh-reuse policy (Q32), and whether the demonstration must use exactly the evaluated build (Q39, recommended yes).

## 2. Tier 1 — needed at plan approval (G00, before M0 work)

| Item | Ruling requested | Recommendation |
|---|---|---|
| ED-01 | Horizon tiers and cut-line | Adopt CUT-3W (§1.1) as the default cut-line until Q17 is answered; then the tranches TR1–TR10 in order as time allows (MASTER-PLAN §9.2). CUT-3W fits the proposed limit of four producer sessions; rule on whether to raise it, which adds host-only evidence inside the window (5.5 EU per session) but no bench work. SYS-12 re-baselines from the velocity and bench share measured in M0–M1 |
| ED-20 | Interoperability timebox and fallback order | F1 prepared from M1 in parallel, and its issues open in the first wave with the custom-route tasks (EARLY wave, [registers/issues.json](registers/issues.json)); F1 → F2 → F3; timebox end dated by SYS-12. Under CUT-3W no F1 or G05 work falls inside the window, and F1 is the planning route for the tranches after it. At G05 a negative or timebox decision rests on UWB-06, UWB-09 and UWB-18 (earliest finish 22 EU; decision record UWB-19 at 23.5). A positive (mixed) decision also needs UWB-11 and UWB-23 (35.5 EU). A positive G05 in a horizon that does not reach H2 still deploys F1 for MA, because SYS-06 on the custom route needs UWB-14 and UWB-15 (H2) |
| Delegation | Whether named lower-consequence decisions may be settled by engineering review | Approve delegating ED-13 (registration), ED-17 (scheduler), ED-26 (logging and partition), ED-27 (task architecture), ED-28 (display stack) and ED-33 (enclosures) to the architect proposal plus independent reviewer, with the maintainer informed. A delegated decision escalates to the maintainer when it changes scope, a gate threshold, safety behaviour, hardware wiring or an approved decision. If refused, all six stay MAINTAINER. ED-07, ED-12, ED-19, ED-24 and ED-30 are MAINTAINER decisions regardless |
| ED-16 | Interop pathway and **approval to reflash the BU03-Kit STM32** | Pathway (b) after UWB-09 proves restoring the public factory AT hex; stock sniffing (UWB-06) in parallel; pathways (c)/(e1) only with separate approval |
| ED-02 | Node firmware framework | ESP-IDF v6.1.1 in a digest-pinned container; v5.5.6 fallback; Arduino only for legacy v0.4 and the UGV bridge |
| ED-03, ED-04 | Portable core split; repository layout and CI | C99 `pm_wire` + C++17-subset `pm_core`, event loop with injected time; monorepo layout created incrementally; free GitHub Actions runners |
| ED-15 | Qorvo SDK, toolchain and vendor-code handling | SDK 1.1.1 pinned, 1.0.2 binaries retained; vendor sources fetched with hashes, not committed unless the licence allows; never write OTP. The maintainer completes the Qorvo registration personally (Q20) |
| ED-46 | Tool installation plan | Install on the data volume; relocate container and virtual-machine storage there first; a capability record for each tool; KiCad when ELEC-08 starts. If the maintainer wants a standing approval for free open-source tools, plugins, MCP servers and skills that meet D17, record it through SYS-11; installs still happen task by task, never in the planning phase |
| ED-45 | Location of agent-role records | Private `proximesh-ops/` outside the public repository; neutral summaries in public PRs |
| ED-47 | Amendment scope tags X01–X15 (Q14) | Approve as recorded; X08 conditional; X06 at B·P2 |
| ED-35 | Open UGV engagement now | Send the Q29 question bundle at M0; build the dedicated-bridge fallback regardless; ProxiMesh never publishes `/cmd_vel` |
| ED-29 (interim) | Power before G07 | USB power only until G02 battery safety and G07 pass; power banks allowed for Configuration A demos with disclosure |

## 3. Authorisations (not design decisions)

AGENTS.md requires explicit authorisation for these actions. The plan tags every task that needs one (`approvals` in [registers/tasks.json](registers/tasks.json)).

| Authorisation | Tasks | Recommended scope of approval |
|---|---|---|
| Tool installation | BLD-01, UWB-01, MECH-02, ELEC-08, DOC-02, DASH-05, EVAL-04, ROS-04, LNX-03, BRG-03 | Per ED-46: data volume, free tools; record each |
| Flashing project firmware to Glyph, Qorvo and BU03 boards | 18 tasks (e.g. UWB-02/03, FW-01, NET-10, FW-15, VEH-10; custom BU03 firmware in UWB-10/11/15/23) | Blanket approval for boards in the allocation register; Qorvo boards ship blank, so flashing stock or custom firmware is expected. Custom BU03 firmware only after UWB-09 proves the factory-firmware restore (ED-16) |
| Reflashing third-party firmware (restorable) | UWB-09, UWB-21 | Per board, after the restore path is proven on one board |
| Battery wiring and charging | ELEC-03/05/07/09/12, VEH-03/06, EVAL-06 | Only after G02; protected cells; one charger per cell; LiPo bag |
| Fabrication (soldering, printing, laser) | ELEC-09/10/12/13, MECH-03/04/06/07, VEH-03/04/09 | Laboratory rules; laser copper processing only after Q26 confirmation |
| Vehicle motion | VEH-07/08, CRD-10, LOC-13/14, SYS-06 | Only after G15 bench safety; low speed in a cordoned lane |
| UGV hardware | BRG-03/07, ROS-07, LNX-08/11, MECH-08 | Only with the UGV maintainer present and agreed criteria; bench, wheels off the ground |
| Remote writes | SYS-01/02/09/11, DOC-10, BRG-02/08 | Plan-landing issue and PR (SYS-01) and issue waves only after plan approval; release PRs and GitHub Releases (SYS-09, or DOC-10 for a reduced submission) with the maintainer's approval; UGV contributions from a fork with the UGV maintainer's agreement |
| Recording people | EVAL-04, LOC-14 | Arena-only framing; consent (Q33) |

## 4. Tier 2 — before contract work (M2)

ED-05 wire format · ED-07 routing baseline · ED-09 age model · ED-10 metric definitions (Q18) · ED-11 where positions are computed · ED-12 estimator and validity · ED-13 registration (delegable) · ED-14 venue (Q04, Q28) · ED-18 UWB host contract · ED-21 proximity semantics (Q37) · ED-22 coordination protocol (Q36) · ED-23 vehicle consumer semantics · ED-24 coordination verification · ED-37 Linux runtime and API · ED-39 dashboard architecture · ED-40 provenance vocabulary · ED-42 evidence and publication (Q33) · ED-43 ground truth and privacy · ED-44 documentation toolchain and disclosure (Q32).

## 5. Tier 3 — at bench milestones (M1–M6)

ED-06 radio/channel (M1) · ED-08 multi-hop disclosure (M3) · ED-17 scheduler (M4, delegable) · ED-19 calibration (M4) · ED-26 logging/partition (M3, delegable) · ED-27 task architecture (M1, delegable) · ED-28 display (M3, delegable) · ED-29 node power, final (M1, after G07) · ED-30 GPIO (M3) · ED-31 carrier/EDA/PCB process (M3) · ED-34 demo car (M1) · ED-36 UGV Wi-Fi coexistence (M6) · ED-38 ROS 2 interface (M6).

## 6. Tier 4 — Configuration B and C

ED-25 X08 disposition (MB) · ED-32 CAD and rover licensing (M0 for tooling, MB for enclosures) · ED-33 enclosures (MB, delegable) · ED-41 simulation tiers (MB) · ED-48 Configuration C entry criteria (by MA).

## 7. Rulings needed on tensions found during planning

| # | Tension | Proposed ruling |
|---|---|---|
| T1 | The original final specification placed general file sharing outside scope; amendment X08 reinstated it as conditional | Keep X08 conditional behind G24 (ED-25); v0.4 transfer remains historical behaviour |
| T2 | Historical target of three tracked mobiles vs current T-01 of two | Two mobiles for A (T-01); A17 is expansion needing hardware |
| T3 | Glyph battery-sense pin: board package says GPIO1, another vendor page says IO0 (no ADC) | Treat GPIO1 as REPORTED; ELEC-02 verifies before any wiring (Q23) |
| T4 | UGV upstream wraps commit bodies; the maintainer's global rule forbids wrapping; Amendment 01 says follow upstream in UGV | Follow upstream style in UGV contributions (Q30) |
| T5 | X11 (portable core) is B·P1 but A10 needs it; basic replay (DASH-04, X05) is needed for the recorded-run demo fallback | Pull X11 forward to MA as an enabler without changing its tag; likewise schedule basic replay (DASH-04) at M2 as P0 work, because demo fallback L2 and DASH-12/DOC-06 depend on it, without changing X05's tag |
| T6 | Dynamic accuracy (EXP-07) is P1 in the evaluation design but A07 claims tracking of moving platforms | P0 minimum is cross-track error on the lane; camera ground truth stays P1 |
| T7 | A02 should be an early gate, but a ≤3-week horizon cannot finish the custom route | A02 is decided at a dated timebox in every horizon that reaches G05: on F1 from 22 EU (decision record UWB-19 at 23.5), or as a positive mixed decision once UWB-11 and UWB-23 are measured (35.5 EU). Under CUT-3W G05 is not reached, and A02 is reported NOT ACHIEVED |
| T8 | Governance observations BV-01…BV-05 (BASELINE-VERIFICATION) | Close issue #10 manually; delete the stale `docs/10-onboard-implementation-context` branch (remote deletion needs approval); fix the PR #12 body; retitle SPECIFICATION's "candidate" heading in a context PR; raise the tracked clangd cache with the UGV maintainer |

## 8. Questions for the maintainer and external parties

Owners and dispositions are in [registers/questions.json](registers/questions.json).

- **Maintainer:** Q15 (which midterm version was submitted), Q17, Q18, Q20 (Qorvo licence), Q23 (MSR pads), Q25 (instruments), Q26 (laser rules), Q27 (consumables budget), Q31 (does F1 satisfy A07), Q33 (visibility, raw evidence, recording people), Q35 (OTA), Q36 (manual CLEAR), Q37 (proximity threshold), Q38 (tablet view), Q39, Q40 (car policy and speed), Q42 (paid PCB exception), Q43 (who reviews), Q45 (on-node logging required).
- **UGV maintainer:** Q29 bundle (link, namespace, build environment, enablement, `ctrl.src`, Wi-Fi plan, baud, PR process, licence, Jetson details, antenna mount and URDF, fusion, regression participation, overlong-line behaviour, speed/footprint), Q44 (Jetson access).
- **Course staff / facilities:** Q17, Q28 (UWB regulatory), Q32, venue booking.
- **Engineering (answered by tasks):** Q19, Q21, Q22, Q24, Q34, Q41.

## 9. All proposed engineering decisions

Delegable entries follow the Tier 1 delegation ruling. Flags: **M** mandatory / d discretionary · **R** reversible / i hard to reverse · **H** hardware-gated · **E** externally constrained.

| ID | Decision | Flags | Needed by | Approval | Recommendation | Questions |
|---|---|---|---|---|---|---|
| ED-01 | Delivery horizon, scope cut-line and route to Configuration A | MRE | M0 (SYS-12) | MAINTAINER | Run the shortest credible route to MA first in every horizon, and pursue custom mixed-vendor ranging in parallel under a timebox. Until Q17 is answered, adopt the default ≤3-week cut-line CUT-3W (MASTER-PLAN §9.1; `cut_lines` in registers/milestones.json). Its work starts only after the plan is accepted and the first issue wave is open (SYS-02, earliest finish 4.5 EU); evidence work stops at the T−5 freeze (10 EU); and the reduced submission (DOC-09 drafting, then DOC-10 results, claims review and release) fills the last five days. That leaves 5.5 working days for evidence. CUT-3W is sized so that this work fits four concurrent producer sessions (20.5 of 22 EU) and the maintainer's single bench lane (5.0 of 5.5 bench days), so it does not depend on a higher session limit. The result is thin and is stated as such: of the 18 Configuration A scope items, one has bench evidence (A01), one is partial (A14), one is host-tested only (A06, contracts and range ingest) and fifteen are NOT ACHIEVED. No A item is demonstrated live, because H1 alone needs about 105 maintainer bench days (AS14). More producer sessions add host-only work inside the window (5.5 EU per extra session), but not bench work, which is already at 5.0 of 5.5 days. Beyond the cut, tranches TR1–TR10 (MASTER-PLAN §9.2) say what each further week buys; their week figures are window-aware lower bounds, and a horizon that ends at a tranche short of MF ends with its own five-day reduced submission after its last evidence. SYS-12 replaces it with a dated cut-line once Q17 is answered and re-baselines from the velocity and bench share measured in M0–M1. | Q17 |
| ED-02 | Standalone-node firmware framework and toolchain | MR | M0 (BLD-01) | MAINTAINER | ESP-IDF v6.1.1 (REPORTED current release, 2026-12; BLD-01 records the exact image digest) pinned by Docker image digest; v5.5.6 as fallback if G01 fails. Arduino only for legacy v0.4 rebuilds and the UGV bridge. | Q13 |
| ED-03 | Portable core language, boundary and execution model | Mi | M0 (BLD-02) | MAINTAINER | Adopt the C99 pm_wire + C++17-subset pm_core split with a pure event-loop API (time and I/O injected). | Q05, Q06 |
| ED-04 | Repository layout, build system and CI | MR | M0 (BLD-02) | MAINTAINER | Adopt the monorepo layout above, created incrementally by the task that first needs each path; update REPOSITORY-MAP in that PR. | Q13 |
| ED-05 | Wire format, frame size and protocol versioning | Mi | M2 (NET-01) | MAINTAINER | Adopt the custom codec with header v2, no fragmentation for real-time messages, a fragment container only for bulk transfer, COBS + CRC-16 framing on serial links. | Q06 |
| ED-06 | Radio configuration and mesh channel policy | MRHE | M1 (NET-10, BRG-10) | MAINTAINER + UGV_MAINTAINER | Fixed mesh channel for embedded nodes; preferred demo arrangement: UGV in hotspot mode with a client associated and mesh on that channel; otherwise dedicated bridge fallback. Any UGV demo mode only with UGV maintainer approval. | Q16 |
| ED-07 | Routing, forwarding and reliability baseline | MR | M2 (NET-05) | MAINTAINER | Adopt controlled flooding + reverse-path unicast; state messages unacknowledged with refresh and explicit staleness; commands end-to-end ACK with exactly-once handling and backoff until expiry; three priority classes with latest-value coalescing. | — |
| ED-08 | Multi-hop demonstration modes and disclosure | MRH | M3 (NET-12) | MAINTAINER | Adopt the four-mode labelling; PHYSICAL or RF_REDUCED required for A04 claims. | — |
| ED-09 | Time, freshness and age model | Mi | M2 (NET-08) | MAINTAINER | Adopt age accumulation with explicit uncertainty; diagnostics-only time beacon; ground truth via GPIO timing observer. | Q06 |
| ED-10 | Definitions of frozen target metrics (age, rate, accuracy pooling) | MR | M2 (EVAL-01) | MAINTAINER | Freeze the conservative definitions above, and report the alternative (age at arrival, mean rate) as secondary metrics. | Q06, Q17 |
| ED-11 | Position computation location and published spatial data | MR | M2 (LOC-01) | MAINTAINER | Estimate on the mobile's host; publish POSE and raw RANGE_SET; never in the laptop. | Q05 |
| ED-12 | Estimator, outlier rejection and validity state machine | MR | M2 (LOC-04) | MAINTAINER | Adopt the EKF + snapshot design with the alpha-beta baseline retained for comparison; freeze thresholds before experiments. | — |
| ED-13 | Reference registration and invalidation | MRH | M2 (LOC-09) | ENGINEERING if delegated at G00, else MAINTAINER | Adopt node-held registration with epoch and three invalidation paths. | Q04 |
| ED-14 | Venue, arena layout and ground truth | MRHE | M2 (SYS-10) | MAINTAINER | Choose a reservable indoor or sheltered 4×4 m area for evaluation; hold the outdoor area as an optional demonstration venue only after rehearsal. | Q04 |
| ED-15 | Qorvo SDK, toolchain and vendor-code handling | MRE | M0 (UWB-01) | MAINTAINER | Pin SDK 1.1.1 (REPORTED latest verifiable release, 2026-12; UWB-01 records the downloaded version and hashes) with 1.0.2 binaries retained; SES or Arm GCC; fetch-with-hash for vendor sources; never write OTP. | Q01, Q13 |
| ED-16 | Mixed-vendor interoperability pathway and BU03 reflashing | MRHE | M1 (UWB-09) | MAINTAINER | Pursue (b) after proving BU03 restore (UWB-09); sniff stock BU03 (UWB-06) in parallel; keep (c)/(e1) as optional investigations only with approval. | Q01 |
| ED-17 | Multi-mobile ranging scheduler | MRH | M4 (UWB-14) | ENGINEERING if delegated at G00, else MAINTAINER | Adopt beacon-synchronised TDMA with mobile-initiated DS-TWR. | Q03 |
| ED-18 | UWB module-to-host contract (common Qorvo host protocol, X12) | Mi | M2 (UWB-16) | MAINTAINER | Adopt the binary contract for custom firmware and explicit 'stock profile' adapters that label missing fields. | Q06 |
| ED-19 | UWB calibration method | MRH | M4 (UWB-12) | MAINTAINER | Adopt least-squares per-device antenna delay with held-out validation; record per-pair residuals. | — |
| ED-20 | Interoperability timebox and fallback disposition for A02/A07 | MRH | M1 (timebox dates), M4 (decision) | MAINTAINER | Prepare F1 in parallel from M1 (its issues open with the first wave) and invoke it at the G05 decision point. Under CUT-3W (the ≤3-week default) no F1 or G05 work falls inside the window: F1 is the planning route for the tranches after the cut (MASTER-PLAN §9.2), and G05 is decided at the timebox date set by SYS-12. A negative or timebox decision rests on UWB-06, UWB-09 and the F1 package. A positive (mixed) decision also needs UWB-11 and UWB-23, because every G05 criterion must be met; UWB-15 is used when complete. A positive G05 in a horizon that does not reach H2 still deploys F1 for MA: SYS-06 on the custom route needs the H2 custom closure (UWB-14, UWB-15). | Q01, Q03 |
| ED-21 | Proximity-gated messaging semantics | MR | M2 (APP-01) | MAINTAINER | Adopt end-to-end semantics with DIRECT/DERIVED/ZONE kinds and unknown→deny. | Q07 |
| ED-22 | Shared-zone coordination protocol | MR | M2 (CRD-01) | MAINTAINER | Adopt the lease/safety-kernel design with dual-condition clearance. The lease reserves the zone and authorises entry; motion permission is a separate run_enable that expires T_ctl (500 ms) after the coordinator created it and is refreshed by the coordinator heartbeat, so coordinator loss disables the car's motors within T_ctl + T_stop of the last heartbeat and halts it within T_ctl + T_halt, wherever it is. The zone stays reserved until a CLEARANCE: confirmed clearance, restart confirmation or a logged operator clear. New holders need SafetyPredicate (S2a); renewal and evacuation grants need HolderPredicate (S2b), including a two-slot holder record persisted before each grant; a late duplicate request never revives a released lease (Q40 confirms the stop policy; Q36 the operator clear). | Q36, Q40 |
| ED-23 | Vehicle consumer semantics (UGV constraints, car watchdog) | MRE | M2 (CRD-01, VEH-05); CRD-08 at M6 | MAINTAINER + UGV_MAINTAINER | Adopt fail-closed constraint semantics for UGV and local watchdog for car. | Q09 |
| ED-24 | Coordination verification approach | MR | M2 (CRD-03) | MAINTAINER | Adopt exhaustive Python exploration on the reference transition functions; TLA+ optional. | — |
| ED-25 | File sharing (X08) and bounded payload disposition | MR | MB (APP-07) | MAINTAINER | Defer X08 behind G24; deliver GATED_MSG/GATED_BLOB for X02. | Q08 |
| ED-26 | Logging, storage and flash partition | MRH | M3 (FW-09) | ENGINEERING if delegated at G00, else MAINTAINER | Adopt the layout and logging policy; X09 remains conditional. | Q08 |
| ED-27 | FreeRTOS task architecture and memory policy | MR | M1 (FW-01) | ENGINEERING if delegated at G00, else MAINTAINER | Adopt the proposed task map and static allocation; revise after G03/G09 measurements. | Q08 |
| ED-28 | Display and input stack | MRH | M3 (FW-06) | ENGINEERING if delegated at G00, else MAINTAINER | Adopt esp_lcd + LVGL partial buffering after controller ID; buttons baseline. | Q02 |
| ED-29 | Node power architecture and battery policy | MRH | M1 (ELEC-07) | MAINTAINER | Decide after G07 bench evidence; provisional preference Glyph-charger + protected cell; HW-465A fallback for UWB nodes; power banks permitted for Configuration A demos with disclosure. | Q10 |
| ED-30 | Standalone-node GPIO allocation | MRH | M3 (ELEC-08) | MAINTAINER | Adopt the proposed table as rev 0 pending ELEC-02/06 verification. | Q02 |
| ED-31 | Carrier strategy, EDA tool and PCB process | MRH | M3 (ELEC-08) | MAINTAINER | Perfboard → coupon → rev A sequence in KiCad 10; no fabrication before G21 approval. | Q11, Q13 |
| ED-32 | CAD environment, native-source policy and rover licensing | MRE | M0 (MECH-02) | MAINTAINER | FreeCAD as native source of record; Onshape Student acceptable with committed exports; rover-derived parts kept in a separately licensed folder. | Q11 |
| ED-33 | Enclosure and mounting architecture | dRH | MB (MECH-04) | ENGINEERING if delegated at G00, else MAINTAINER | Adopt the two-piece design after measurements; calibrate ranging with final enclosures. | Q11 |
| ED-34 | Demonstration car: chassis, drivetrain, route following, controller topology, stop behaviour | MRH | M1 (VEH-02) | MAINTAINER | Adopt the guided-lane 2WD car with separate controller and layered stop behaviour; X01 PCB deferred unless perfboard proves unreliable. | Q10 |
| ED-35 | UGV bridge link, framing, hook and enablement | dRHE | M0 (BRG-02) | MAINTAINER + UGV_MAINTAINER | Propose the flag-gated, lease-enabled bridge to the UGV maintainer; build the dedicated-bridge fallback early on a spare Glyph; ProxiMesh Jetson process never publishes /cmd_vel. | Q09, Q16 |
| ED-36 | Wi-Fi channel coexistence on the UGV controller | dRHE | M6 (BRG-06) | MAINTAINER + UGV_MAINTAINER | Follow-the-UGV-channel with hotspot client association during demos; dedicated bridge if outages exceed agreed bounds. | Q16 |
| ED-37 | Linux runtime architecture and local API | MR | M2 (LNX-02) | MAINTAINER | Adopt proximeshd + UDS NDJSON API + Python SDK; ROS adapter as separate process. | Q09 |
| ED-38 | ROS 2 interface: distribution, messages, frames and fusion responsibility | dRE | M6 (ROS-01) | MAINTAINER + UGV_MAINTAINER | Adopt the adapter design and Jazzy primary / Humble secondary build matrix. | Q09 |
| ED-39 | Dashboard architecture, observer boundary and command safety classes | MR | M2 (DASH-02) | MAINTAINER | Adopt the observer architecture with C0–C3 classes; tablet view deferred (read-only, LAN-bound) unless time allows. | — |
| ED-40 | Provenance vocabulary and event envelope | MR | M2 (DASH-01) | MAINTAINER | Adopt the envelope and vocabulary including GROUND_TRUTH. | Q06 |
| ED-41 | Simulation tiers and framework | dR | MB (SIM-01) | MAINTAINER | Adopt the tier vocabulary and stdlib kernel; GDOP and capacity tools treated as design aids under A05/A06, not X07. | Q12 |
| ED-42 | Evidence: run IDs, manifests, raw-data storage and publication | MR | M2 (EVAL-02) | MAINTAINER | Adopt the run ID/manifest scheme with repo text evidence and hashed release assets after approval. | Q15 |
| ED-43 | Ground-truth methods (survey, camera, timing) and privacy | MRH | M2 (EVAL-01) | MAINTAINER | Adopt survey + camera (optional for P0) + GPIO timing observer; privacy rule for recordings. | Q04 |
| ED-44 | Documentation toolchain, deck format and academic disclosure | MR | M2 (DOC-02) | MAINTAINER | Adopt Markdown→pandoc→DOCX/PDF and PPTX; render diagrams from sources; complete disclosure per course policy. | Q15, Q17 |
| ED-45 | Location of agent-role records versus public artifacts | MR | M0 | MAINTAINER | Private local `proximesh-ops/` directory (optionally a private Git repo later). | — |
| ED-46 | Workstation tool installation plan under disk constraints | MR | M0 (BLD-01, UWB-01) | MAINTAINER | Adopt data-volume-only installation with Docker/WSL relocation first; record every tool with a capability check (templates/capability.md). | Q13 |
| ED-47 | Approval of amendment scope tags X01–X15 | MR | M0 (SYS-11) | MAINTAINER | Approve as recorded, with X08 remaining conditional and X06 at B·P2. | Q14 |
| ED-48 | Configuration C entry criteria | MR | MA (before SYS-08) | MAINTAINER | Adopt the entry criteria; A16/A17 additionally require procurement. | — |
