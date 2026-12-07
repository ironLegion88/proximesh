# ProxiMesh master implementation plan

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** Planning base: `proximesh` `develop` `865d11e`, `main` `87395ce`; UGV `main` `996ad7a` (see [BASELINE-VERIFICATION.md](BASELINE-VERIFICATION.md)). Nothing in this package is implemented, measured or approved. Requirements, priorities and accepted decisions are those in [SPECIFICATION.md](../SPECIFICATION.md) and [registers](../registers/); this plan proposes how to deliver them and lists the decisions it needs as `ED-*` proposals.

## 1. Navigation index

| Document | Purpose |
|---|---|
| **MASTER-PLAN.md** (this file) | Overview, decomposition, dependencies and critical path, roadmap, milestones and gates, horizons and cut-line, resources, fallbacks |
| [DECISION-BRIEF.md](DECISION-BRIEF.md) | Consolidated maintainer decision brief: what must be decided, when, and the recommendation |
| [BASELINE-VERIFICATION.md](BASELINE-VERIFICATION.md) | Verified revisions, counts, tests, implementation status, toolchain prerequisites, governance observations |
| [ARCHITECTURE-AND-INTERFACES.md](ARCHITECTURE-AND-INTERFACES.md) | System architecture, node roles, deployments, clock domains, interface index |
| [interfaces/](interfaces/) | PROPOSED contracts: [wire](interfaces/IF-WIRE.md), [UWB host](interfaces/IF-UWB-HOST.md), [spatial](interfaces/IF-SPATIAL.md), [coordination](interfaces/IF-COORDINATION.md), [UGV/Linux/ROS 2](interfaces/IF-UGV-LINUX-ROS.md), [event/evidence](interfaces/IF-EVENT-EVIDENCE.md), [hardware](interfaces/IF-HARDWARE.md) |
| [diagrams/](diagrams/) | Editable Mermaid sources (system context, deployments, age flow, coordination, UGV options, node firmware, milestones, critical chains) |
| [workstreams/](workstreams/) | WS01–WS14 plans with task tables and task details |
| [HARDWARE-BRINGUP.md](HARDWARE-BRINGUP.md) | Hardware bring-up strategy, order, checklists and authorisations (section E) |
| [DEMO-PLAN.md](DEMO-PLAN.md) | Demonstration and simulation strategy, run-sheet and fallback ladder (section F) |
| [EVALUATION-PLAN.md](EVALUATION-PLAN.md) | Evaluation and evidence strategy, experiment order, test levels, claims (section G) |
| [AGENT-AND-GIT-EXECUTION.md](AGENT-AND-GIT-EXECUTION.md) | Task contracts, roles, Git and parallel-work rules, review gates (section H) |
| [FINAL-SUBMISSION-PLAN.md](FINAL-SUBMISSION-PLAN.md) | Report, deck, demonstration package and release (section I) |
| [registers/](registers/README.md) | Machine-readable registers: tasks, traceability, decisions, questions, milestones/gates, hardware, risks, tools, tests, experiments, claims, interfaces, issues, workstreams |
| [tools/validate_plan.py](tools/validate_plan.py) | Stdlib validator: register integrity, graph and schedule recomputation, cut-line windows and tranches (run `python -I tools/validate_plan.py` from this directory) |

Workstreams: [WS01](workstreams/WS01.md) system · [WS02](workstreams/WS02.md) firmware · [WS03](workstreams/WS03.md) UWB · [WS04](workstreams/WS04.md) networking · [WS05](workstreams/WS05.md) position · [WS06](workstreams/WS06.md) coordination/apps · [WS07](workstreams/WS07.md) electrical · [WS08](workstreams/WS08.md) mechanical · [WS09](workstreams/WS09.md) Linux/bridge/ROS 2 · [WS10](workstreams/WS10.md) car · [WS11](workstreams/WS11.md) dashboard/simulation · [WS12](workstreams/WS12.md) evaluation · [WS13](workstreams/WS13.md) build/CI · [WS14](workstreams/WS14.md) documentation.

## 2. Summary

- **What gets built.** Six UWB boards produce calibrated, timestamped ranges; up to nine Glyph ESP32-S3 boards form an ESP-NOW mesh running one portable core (forwarding, freshness, estimation, coordination), with a tenth as the dedicated bridge and an eleventh as a spare; an embedded coordinator grants a shared zone to a fixed-route car and the UGV; a Linux runtime on the Jetson consumes Qorvo ranges directly and joins the mesh through a bridge; an observer-only dashboard records evidence. Configuration A is the minimum strong submission; Configuration B is the desired target; Configuration C is gated research.
- **Size.** 213 tasks in 14 workstreams (8 duplicate investigation tasks merged, 23 added or renumbered centrally), 64 scope items traced, 48 proposed engineering decisions, 32 gates, 11 milestones, 30 experiments, 45 questions (Q01–Q17 plus 28 proposed). Effort is in relative effort units (EU; S=1.5, M=4, L=8; AS03). ASSUMPTION AS14: 1 EU ≈ one focused person-day, and about 40% of a bench-bound task's EU needs the maintainer at the bench. The total is 746 EU. H1 (the shortest route to MA and MF) is 475.5 EU, of which 262 EU is bench-bound: about 105 maintainer bench days.
- **Two routes to Configuration A.** The custom mixed-vendor route (custom DS-TWR on Qorvo and reflashed BU03, beacon TDMA for two mobiles) is the only route to full A02/A05/A07. The fallback route F1 (stock Qorvo one-to-many for one mobile, BU03 pair as route-constrained 1-D system for the car) is prepared **in parallel**, not after failure. The G05 decision point selects the deployed configuration inside a dated timebox (ED-20).
- **Critical path.** These are lower bounds with unlimited parallelism, counted from the start of G00: no task other than the governance tasks starts before SYS-02 (plan accepted, first issue wave, 4.5 EU).
  - **Fallback route:** MA closes at 53.5 EU (EVAL-08; SYS-06 at 47.5) along the software spine LOC-01 → NET-01…06 → CRD-06 → CRD-09 → CRD-10.
  - **Custom route:** G05 can select the mixed configuration only once UWB-11 and UWB-23 are measured, so the UWB chain becomes critical: SYS-02 → UWB-01 → UWB-02 → UWB-06 → UWB-07 → UWB-10 → UWB-11 → UWB-23 → UWB-19 → UWB-12 → UWB-13 → LOC-13 → CRD-10. SYS-06 moves to 61 and the MA closure to 67. The custom-route closure also contains the H2 scheduler tasks UWB-14 and UWB-15, which are off the critical chain.
  - **MF** closes at 71 (fallback) or 84.5 (custom).
  - **What actually bounds the schedule** is maintainer bench time, not session throughput: H1 alone needs about 105 maintainer bench days (§9).
- **Most urgent unknown.** The course deadline, rubric and demonstration format (Q17). Until Q17 is answered the default is cut-line CUT-3W (§9.1): 19 tasks and about 7 maintainer bench days. After G00 it has 5.5 working days of evidence work, sized to fit four producer sessions and the maintainer's single bench lane, then a five-day reduced submission (report, deck, demonstration, claims review and release). It gives bench evidence for A01, partial evidence for A14 and host evidence for A06; no A item is demonstrated live, and it has zero float. SYS-12 dates the schedule once Q17 is answered.
- **Stop point.** This package stops at the planning acceptance boundary. No issue, branch, install, flash, fabrication or motion happens until independent review findings are dispositioned and the maintainer approves the plan (G00).

## 3. Target system by configuration

| Configuration | Done means | Scope |
|---|---|---|
| **A — minimum strong submission** | One combined candidate at exact SHAs runs all A·P0 functions together; every A item is MET, PARTIAL or NOT ACHIEVED with evidence; P0 experiments are executed and audited (G25) | A01–A15, X02, X11 (pulled forward as enabler); A16/A17 expansion dispositions |
| **B — desired target** | Carrier PCB or perfboard fallback, enclosures, rechargeable self-contained nodes, versioned API/SDK and ROS 2 adapter, unified dashboard with orchestration, replay and labelled simulations, repeatable fault-recovery demonstrations, hardware and assembly documentation (G26) | B01–B17, X01, X03–X06, X08, X09, X12–X14 |
| **C — research extensions** | Each approved extension has an equal-budget experiment definition and labelled results without affecting A/B (G30) | C01–C15, X07, X10, X15, A16/A17 when hardware exists |

The full scope-to-task map is [registers/traceability.json](registers/traceability.json). No scope item lacks a task; A16, A17, C12, C13, C15, X10 and X15 are carried only by the Configuration C entry review (SYS-08) because they need hardware not held (A16/A17) or are investigation-only.

## 4. Decomposition

| WS | Name | Tasks | EU | H1 | H2 | H3 | Gated |
|---|---|---|---|---|---|---|---|
| WS01 | System architecture, requirements, dependencies | 13 | 27.0 | 11 | 0 | 1 | 1 |
| WS02 | Embedded firmware, FreeRTOS, memory, HAL | 13 | 44.5 | 11 | 1 | 1 | 0 |
| WS03 | UWB (Qorvo and BU03) | 23 | 82.5 | 19 | 2 | 2 | 0 |
| WS04 | Networking, ESP-NOW, routing, freshness | 15 | 56.5 | 13 | 0 | 1 | 1 |
| WS05 | Position estimation and registration | 17 | 52.0 | 13 | 3 | 0 | 1 |
| WS06 | Coordination and application services | 21 | 78.5 | 13 | 1 | 3 | 4 |
| WS07 | Electrical, power, GPIO, carrier PCB | 14 | 56.5 | 7 | 2 | 5 | 0 |
| WS08 | Mechanical, enclosures, arena, CAD | 9 | 32.5 | 3 | 1 | 5 | 0 |
| WS09 | Linux, Jetson, bridge, ROS 2 | 28 | 92.5 | 9 | 14 | 4 | 1 |
| WS10 | Demonstration car | 10 | 40.5 | 9 | 0 | 1 | 0 |
| WS11 | Dashboard, orchestration, replay, simulation | 18 | 71.0 | 9 | 0 | 8 | 1 |
| WS12 | Evaluation, instrumentation, evidence | 13 | 56.0 | 10 | 1 | 1 | 1 |
| WS13 | Build, CI, testing, release | 9 | 18.5 | 7 | 1 | 1 | 0 |
| WS14 | Documentation, report, presentation | 10 | 37.5 | 10 | 0 | 0 | 0 |

Reconciliation across workstreams merged duplicate tasks (FW-14→LNX-02, NET-14→APP-02, SIM-02→LOC-12, SIM-03→UWB-14, SIM-05→CRD-03, FW-05→ELEC-06, EVAL-03→MECH-07, LOC-11→UWB-12) and added SYS-01…13 (governance, integration, venue, allocation), FW-15 (role applications), VEH-10 (car controller firmware), UWB-20…23 (optional pathways, SDK inventory, mixed accuracy), EVAL-13 (instrument qualification), EVAL-14 (bench-gate run definitions frozen before the first attempt) and DOC-09/DOC-10 (the reduced submission for a horizon that ends short of MF). Every task has dependencies, milestone, priority, horizon, gates, governing decisions, approvals, allowed paths and acceptance in [registers/tasks.json](registers/tasks.json).

## 5. Dependencies and critical path

Diagram sources: [critical-chains.mmd](diagrams/critical-chains.mmd), [milestone-flow.mmd](diagrams/milestone-flow.mmd). Values are earliest finish in EU with unlimited parallelism (a lower bound, not a schedule).

| Chain | Path | EF fallback | EF custom |
|---|---|---|---|
| **G00** (every chain starts here) | SYS-04 → SYS-12 → SYS-02 (plan accepted, first issue wave) | 4.5 | 4.5 |
| **Spine** (critical on the fallback route) | … SYS-02 → LOC-01 → NET-01 → NET-02 → NET-03 → NET-04 → NET-05 → NET-06 → CRD-06 → CRD-09 → CRD-10 → SYS-06 | 47.5 | 47.5 (the path itself; SYS-06 waits for the UWB chain) |
| **UWB custom route** (critical on the custom route) | … SYS-02 → UWB-01 → UWB-02 → UWB-06 → UWB-07 → UWB-10 → UWB-11 → UWB-23 → UWB-19 → UWB-12 → UWB-13 → LOC-13 → CRD-10 → SYS-06 | — | 61 |
| G05 decision point | Fallback: … LOC-01 → LOC-04 → LOC-05 → LOC-15 → UWB-18 → UWB-19 (F1 package UWB-18 at 22). Custom (a positive decision): … UWB-10 → UWB-11 → UWB-23 → UWB-19 | 23.5 | 37 |
| Calibration and static accuracy | … UWB-19 → UWB-12 → UWB-13 → LOC-13; on the fallback route LOC-13 also waits for the lane (VEH-07), because its ROUTE_1D run is on the lane | 35.5 | 49 |
| Car | … UWB-01 → UWB-02 → UWB-16 → SYS-03 → VEH-10 → CRD-07 → VEH-06 → VEH-07 → VEH-08 (the car firmware waits for the cross-contract review SYS-03) | 35.5 | 35.5 |
| Linux API | … NET-05 → LNX-02 → LNX-03 → LNX-04 | 35.5 | 35.5 |
| Dedicated bridge (on the MA path) | … LOC-01 → NET-01 → NET-02 → NET-11 → BRG-09 | 22 | 22 |
| UGV shared-controller bridge (not on the MA path) | … LNX-03 → LNX-05 → BRG-06 → BRG-07 | 47.5 | 47.5 |
| **MA closure** | … CRD-10 → EVAL-08 | 53.5 | 67 |
| **MB closure** | … EVAL-08 → EVAL-11 | 61.5 | 75 |
| **MF closure** | … EVAL-08 → DOC-04 → DOC-05 → DOC-07 → DOC-08 → SYS-09 | 71 | 84.5 |

The figures are stored in [registers/milestones.json](registers/milestones.json) (`route_analysis`); `tools/validate_plan.py` recomputes every earliest finish and checks each stored critical chain link by link. The chain cells above are drawn from the same chains.

Observations and levers:

1. **The spine is software-only.** It can be compressed by writing NET-03/04/07/08 against the NET-02 codec interface in parallel sessions (their sequential dependency is on interfaces, not on finished behaviour), and by building CRD-06 against a transport stub while NET-06 is reviewed. Contract-first ordering is encoded: the embedded integration tasks FW-15, CRD-06, CRD-07, VEH-10 and LNX-04 depend on the cross-contract review SYS-03. SYS-03 reviews the wire, spatial, coordination, envelope, UWB-host, bridge, evidence (IF-09) and vehicle-interface (IF-11) contracts together; the later contracts IF-06, IF-07, IF-10, IF-12 and IF-13 are checked against its index by their defining task's review. Virtual-first ordering is encoded as well: the bench tasks NET-12 and FW-15 depend on the core-in-the-loop harness NET-09.
2. **On the custom route the UWB chain drives MA.** A positive (mixed) G05 decision needs every G05 criterion, so it waits for UWB-11 and UWB-23 (37 EU instead of 23.5). Calibration (UWB-12), accuracy (UWB-13) and the static accuracy experiment (LOC-13) follow that decision, and the MA closure moves from 53.5 to 67 EU. Starting UWB-06/07 at M1, in the first issue wave, is therefore the single most valuable early action. A negative or timebox decision does not wait for the custom chain: its blocking inputs are UWB-06, UWB-09 and UWB-18 (UWB-18 at 22; decision record UWB-19 at 23.5). Custom-route evidence that is not complete by the timebox date is recorded NOT_RUN.
3. **The fallback F1 is cheap** (UWB-18 at 22 EU) and is built in parallel. On the fallback route calibration follows G05 directly, and LOC-13 also waits for the lane (VEH-07) because its ROUTE_1D run is on the lane; a negative G05 does not stall MA.
4. **The shared-controller bridge is not on the MA path.** A11 is delivered through the Qorvo→Jetson link and the dedicated bridge (NET-11 → BRG-09 at M3, which SYS-06 depends on). The shared controller follows G18 when the UGV maintainer agrees.
5. **Bench time is the real constraint.** Bench-bound tasks (hardware, live, mixed and software-then-hardware) form 262 EU of H1, about 105 maintainer bench days at the AS14 bench share, and are serialised on the maintainer (AS02). The schedule therefore interleaves two lanes: a software lane that runs ahead on host-verified work (M2) and a maintainer bench lane that runs M1 bring-up, then M3–M5 integration. §9 states what this means for each horizon.

## 6. Phased roadmap

See [registers/milestones.json](registers/milestones.json) for task lists and gate criteria.

| Milestone | Scope | Gates | Tasks / EU | Key tasks |
|---|---|---|---|---|
| **M0 Plan accepted, foundations** | Approval, course constraints, schedule, toolchains on the data volume, inventory and battery safety, repo skeleton and CI, early UGV engagement | G00 G01 G02 | 18 / 29.5 | SYS-01/02/04/11/12, BLD-01…04/06, UWB-01, ELEC-01, MECH-02, BRG-01/02, FW-13, EVAL-10, DOC-01 |
| **M1 Bring-up and baselines** | Glyph/TFT/ESP-NOW bring-up; bench-gate definitions frozen (EVAL-14); Qorvo and BU03 baselines with readout before erase; BU03 restore proof; stock characterisation and the start of the custom route; host parsers; power characterisation; motors; UGV agreement | G03 G04 G07 G17 | 26 / 71.5 | EVAL-14, FW-01, NET-10, UWB-02…07/09/16/17/22, ELEC-02…07, VEH-01/02, MECH-01/03, SYS-05, LNX-01, BLD-05 |
| **M2 Host-verified core** | Protocol v2, codec/vectors, forwarding, freshness, estimator (including ROUTE_1D), registration, proximity, coordination with exhaustive check, dashboard on fixtures with basic replay, evidence tooling | G08 | 46 / 141.5 | NET-01…09, LOC-01…06/09/12/15/16/18, CRD-01…05, APP-01…03, DASH-01…05/07, EVAL-01/02/07/09, LNX-02/03, SYS-03/10, VEH-05, BLD-08/09, DOC-02 |
| **M3 Embedded network slice** | pm_port, UWB adapters, role firmware, perfboard nodes, multi-hop and age experiments, nine-node mesh, dedicated bridge, gateway observer | G09 G10 G11 G19 G31 | 25 / 95.0 | FW-02…11/15, NET-11/12/13/16, BRG-09, LOC-07, APP-04, ELEC-08/09, DASH-06/08/12, EVAL-05/06, SYS-13 |
| **M4 Spatial slice** | Interop decision at the timebox, custom route completion, scheduler, calibration, arena survey, proximity experiment | G05 G06 G12 G13 | 18 / 77.0 | UWB-08/10…15/18…21/23, MECH-06/07, EVAL-04/13, LOC-10, APP-08 |
| **M5 Coordination and car** | Car controller, chassis, bench safety, motion authorisation, static accuracy (ROUTE_1D on the lane), embedded coordinator, coordination experiments | G14 G15 G16 | 12 / 60.0 | VEH-03/04/06/07/08/10, CRD-06/07/09/10, LOC-13/14 |
| **M6 External integration** | Linux runtime with direct Qorvo, local API, UGV regression gate, shared-controller bridge path, ROS 2 live integration | G18 | 21 / 74.5 | LNX-04…09/11, LOC-08, BRG-03…07/10, ROS-01…03/07, CRD-08, MECH-08, BLD-07 |
| **MA Configuration A acceptance** | Integrated rehearsal, P0 campaign audit, A dispositions, release PR | G25 | 3 / 20.0 | SYS-06, EVAL-08, DOC-03 |
| **MB Configuration B acceptance** | PCB, enclosures, B software and dashboard, P1 experiments, documentation | G20–G24 G26 | 26 / 106.0 | ELEC-10…14, MECH-04/05/09, SYS-07, DASH-09/10/13, SIM-*, LNX-10, ROS-04…06, BRG-08, APP-06/07, EVAL-11 |
| **MF Final submission** | Evidence freeze, claims freeze and review, report, deck, run-sheet, release; the reduced submission for a horizon that ends short of MF | G27 G28 G29 | 9 / 30.5 | DOC-04…10, DASH-11, SYS-09 |
| **MC Configuration C** | Gated research per extension | G30 | 9 / 40.5 | SYS-08, EVAL-12, NET-15, LOC-17, CRD-11…13, APP-05, SIM-07 |

Milestones are capability sets: M2 starts with M1, and M3–M6 overlap. MF follows MA when the horizon is short and MB otherwise (ED-01). A horizon that ends at CUT-3W or at a tranche short of MF submits through DOC-09 and DOC-10 instead (§9.1, FINAL-SUBMISSION-PLAN.md).

## 7. Parallel lanes and work-in-progress limits

| Lane | Who | Runs | WIP limit (proposed) |
|---|---|---|---|
| Software lane | Producer sessions with independent reviewer and QA sessions (AGENT-AND-GIT-EXECUTION.md) | M2 host work, contracts, dashboard, tooling, analysis; firmware code ahead of bench time | One task per session; at most four concurrent producer sessions, each in its own worktree with disjoint allowed paths. CUT-3W is sized to this limit; raising it adds host-only work, not bench work (ED-01) |
| Bench lane | Maintainer (all flashing, battery, fabrication, motion and UGV steps need maintainer presence) | M1 bring-up, M3 network slice, M4 spatial, M5 car | One live campaign at a time; software lane prepares scripts, manifests and analysis before each bench session |
| External lane | UGV maintainer, course staff, facilities | G17 answers, Jetson access, venue booking, rubric | Questions issued at M0 so answers arrive before M3 |

Rules: contract changes go through their defining task and SYS-03; a session never edits outside its task's allowed paths; integration happens on `integration/<milestone>` branches that are never merged.

## 8. Gates (summary)

| Gate | Name | Type | Approver |
|---|---|---|---|
| G00 | Plan acceptance | governance | Maintainer |
| G01 | Workstation and toolchain readiness | tooling | QA |
| G02 | Hardware readiness and battery safety | safety | Maintainer |
| G03 | Glyph, display and ESP-NOW bring-up | feasibility | QA |
| G04 | UWB inventory and homogeneous baselines | feasibility | QA + radio reviewer |
| G05 | Mixed-vendor interoperability decision point (A02) | decision | Maintainer |
| G06 | Ranging scheduler capacity | feasibility | QA + radio reviewer |
| G07 | Node power | safety | Maintainer |
| G08 | Host-verified core | software | QA + software/systems reviewer |
| G09 | Embedded resources and timing | performance | QA |
| G10 | Network link, multi-hop and recovery | performance | Evidence auditor |
| G11 | Age accounting | performance | Evidence auditor |
| G12 | Venue and arena survey | evaluation | Maintainer + evidence auditor |
| G13 | Calibration accepted for deployed configuration | evaluation | Radio reviewer + auditor |
| G14 | VALID integrity | evaluation | Systems reviewer |
| G15 | Vehicle bench safety | safety | QA + vehicle reviewer |
| G16 | Vehicle motion authorisation and first-motion verification | safety | Maintainer |
| G17 | UGV integration agreement | external | Maintainer + UGV maintainer |
| G18 | UGV no-regression | external | Maintainer + UGV maintainer + integration reviewer |
| G19 | Perfboard node | hardware | Electrical reviewer + QA |
| G20 | PCB process | hardware | Electrical reviewer |
| G21 | PCB rev A fabrication release | approval | Maintainer |
| G22 | PCB rev A bring-up | hardware | Electrical reviewer + QA |
| G23 | Mechanical fit and antenna clearance | hardware | Mechanical + radio reviewer |
| G24 | File-sharing resource go/no-go (X08) | decision | Maintainer |
| G25 | Configuration A acceptance | acceptance | Maintainer + integration reviewer |
| G26 | Configuration B acceptance | acceptance | Maintainer + integration reviewer |
| G27 | Evidence freeze (T−5 days) | governance | Evidence auditor |
| G28 | Claims freeze and independent claim review (T−3) | governance | Claim reviewer |
| G29 | Release verification (T−1) | governance | Release reviewer + Maintainer |
| G30 | Configuration C entry (per extension) | governance | Maintainer |
| G31 | Observer independence | performance | QA + evidence auditor |

Pass criteria, pass/fail actions and evidence tasks are in [registers/milestones.json](registers/milestones.json). All thresholds are proposals until frozen in a reviewed commit before the first attempt: EVAL-14 for the bench gates, EVAL-01 for the venue experiments and the venue gates G12 and G14, and SYS-08 for Configuration C (G30) ([EVALUATION-PLAN.md](EVALUATION-PLAN.md) rule 1). Every measurement-gate evidence task depends on that gate's own root, apart from readouts and records that have no run definition. The validator checks that each root names its gates and lies upstream of their evidence.

## 9. Horizons, time budgets and cut-line

The deadline is unknown (Q17). Today is 2026-12-07 and the midterm was submitted on 2026-10-18, so the **≤3-week horizon is the planning default** until Q17 is answered (ASSUMPTION).

**Effort to time (AS14, ASSUMPTION).**
- 1 EU ≈ one focused person-day, including review loops.
- About 40% of a bench-bound task's EU needs the maintainer at the bench. Bench-bound tasks are the hardware, live, mixed and software-then-hardware kinds; the rest of their EU is preparation, scripting and analysis, which can run in software sessions.
- Maintainer review of software work comes on top of bench time.
- SYS-12 replaces both figures with the velocity and bench share measured in M0–M1.

| Tier | Meaning | Tasks | EU | Bench-bound EU | Maintainer bench days |
|---|---|---|---|---|---|
| H1 | The shortest route to MA and MF, which every horizon works towards in critical-path order: the fallback-route closure of MA and MF, all other A·P0 work outside M6, the timeboxed custom-route attempt that feeds G05 (UWB-06…11, UWB-22, UWB-23), the nine-node mesh (SYS-13), the reduced-submission tasks (DOC-09, DOC-10), and the governance and CI enablers | 144 | 475.5 | 262 | ≈104.8 |
| H2 | Added only once SYS-12 shows H1 fits: the custom-route scheduler, the shared-controller bridge path, ROS 2 live integration, Linux core integration, remaining A·P1 | 26 | 104.5 | 65 | ≈26 |
| H3 | Configuration B | 33 | 124 | 81 | ≈32.4 |
| GATED | Configuration C (needs G30) | 10 | 42 | 16 | ≈6.4 |

The figures are stored in [registers/milestones.json](registers/milestones.json) (`horizon_summary`), and the validator recomputes them, producer-session EU included.

**Consequence.** These are the plan's own numbers: G00 first (4.5 working days), then the maintainer's bench days in series at five a week.

| Scope | Maintainer bench days | Approximate weeks |
|---|---|---|
| H1 alone | about 105 | 22 |
| Full A compliance (H1 + H2) | about 131 | 27 |
| Configuration B (H1 + H2 + H3) | about 163 | 34 |

Full Configuration A therefore fits neither a ≤3-week nor a 4–6-week horizon. Any horizon shorter than about 22 weeks needs a cut-line, unless the bench share measured in M0–M1 is much lower or bench work can be shared. ED-01 asks the maintainer to approve the default cut-line CUT-3W (§9.1) now, and SYS-12 to re-baseline at the end of M1.

| Horizon | Plan | What is reported |
|---|---|---|
| **≤3 weeks** | CUT-3W (§9.1). Work starts after G00; evidence freezes at T−5; DOC-09 and DOC-10 produce the reduced submission. No custom-route or F1 work and no G05 decision fall inside the window. | Per §9.1. No A item is demonstrated live: A01 bench; A14 partial; A06 host-tested only. A02, A03, A04, A05, A07, A08, A09, A10, A11, A12, A13, A15, A16, A17 and X02 are NOT ACHIEVED. B and C are deferred with dispositions |
| **4–6 weeks** | CUT-3W, then the tranches in order (§9.2), in reduced depth. Four weeks reach only CUT-3W; six weeks reach TR1 (28.5 working days) at any session count. SYS-12 re-baselines at the end of M1 | Each A item reported at the depth reached, through a reduced submission after the last evidence; P0 tasks outside H1 (below) are NOT ACHIEVED |
| **≥8 weeks** | The tranches in order: eight weeks reach TR2 with four producer sessions (38.2 working days) and TR3 with six (38.3); all of H1 (TR10) is about 109 working days, roughly 22 weeks. Reduced depth until SYS-12 shows from measured velocity that full depth fits. H2, then H3, only after that | Full A compliance only if the bench budget holds; B partial at best below about 34 weeks |

**P0 tasks outside H1.** These 13 A·P0 tasks (47.5 EU) are in H2. A horizon that does not reach them reports them as follows:

| Tasks | Work | EU | Scope | Disposition |
|---|---|---|---|---|
| UWB-14, UWB-15 | Custom-route scheduler and its capacity check | 12 | A05 (and A02, A07) | NOT_RUN. A05 NOT ACHIEVED; A02 is reported from G05 (F1 deployed, or mixed if UWB-11 and UWB-23 met every criterion); A07 as ROUTE_1D + 2-D (Q31) if G14 passes |
| CRD-08, LNX-06, LNX-09, LOC-08 | UGV constraint semantics, Linux core integration, time and age accounting, Jetson build | 17.5 | A10 (and A08, A11, A14, X11) | A10 is reported from the host-side runtime and API (LNX-04/05/07, in H1). The Jetson build and age accounting are NOT ACHIEVED |
| LNX-08, LNX-11, MECH-08, ROS-01, ROS-02, ROS-03, ROS-07 | Jetson deployment and load, UGV tag mount, ROS 2 interfaces, adapter, frames, live integration | 18 | A11 (and X14) | A11 NOT ACHIEVED (external dependency); the dedicated-bridge result (BRG-09) is reported |

**Reduced depth** applies to any horizon that runs H1 tasks before SYS-12 shows full depth fits. Scope items stay; depth shrinks, and every shrink is disclosed:

- Experiments: P0 set only (EXP-00, 01, 02, 03 attempt, 05, 06, 09, 10, 11, 12, 15 if G07 passes, 16, 17, 18, 19 subset, 22 ×2); minimum sample plans; EXP-07 as cross-track on the lane; EXP-04/08/13/14 (beyond counters)/20/21/23 deferred with NOT_RUN dispositions.
- Dashboard: P0 panels, provenance band, stale/disconnected states, recorder + manifest + hashes, play/stop replay; no command channel, experiment console, tablet view or animated routing layer (manual fault injection logged in as-run records).
- Simulation: none beyond the LOC-12 HDOP tool; X06 deferred.
- Hardware: perfboard or loose-wired nodes on USB power banks (disclosed) if G07 is not passed; temporary car platform instead of the printed chassis; tripods at fixed heights instead of enclosures.
- Documentation: condensed design chapters, single independent claim review, run-sheet with recorded fallbacks.

The tranche figures in §9.2 are computed at full depth, so they are conservative: reduced depth shortens the work but is not credited in any week estimate.

### 9.1 Default ≤3-week cut-line (CUT-3W)

CUT-3W is the fallback-route dependency closure of the terminal tasks recorded in [registers/milestones.json](registers/milestones.json) (`cut_lines`): DOC-10, the reduced submission, and SYS-11. Every task in it has an earliest finish of at most 15 EU and, apart from the submission task, at most 10 EU (the T−5 evidence freeze). The validator recomputes the figures and checks the windows below.

| Tasks | EU | Bench-bound EU | Maintainer bench days | Software/documentation EU | Producer-session EU | Earliest finish |
|---|---|---|---|---|---|---|
| 19 | 38 | 17.5 | ≈7 | 20.5 | 31 | 15 (evidence frozen at 10) |

Producer-session EU is all the EU that does not need the maintainer at the bench: the software and documentation EU plus the 60% of bench-bound EU that is preparation, scripting and analysis (AS14).

| Window | Working days | Maintainer bench days | Producer EU (capacity at 4 sessions) |
|---|---|---|---|
| G00: plan accepted, first issue wave (SYS-01, SYS-04, SYS-11, SYS-12, SYS-02) | 0–4.5 | — (governance rulings) | — |
| Evidence | 4.5–10 (5.5) | 5 of 5.5 | 20.5 of 22 |
| Reduced submission (DOC-10, T−5 to T) | 10–15 (5) | 2 of 5 | 3 of 20 |

- **Zero float.** The earliest finish equals the 15-day limit, so any slip on CUT-3W's longest chain moves it past three weeks.
- **Sized to the windows, not only to the earliest finish.** Only governance runs before G00, and evidence stops at the freeze, so the evidence work must fit 5.5 working days. It fits the proposed four producer sessions and the maintainer's single bench lane with 1.5 EU and 0.5 bench days to spare.
- **The maintainer's time is the tightest constraint.** The first 4.5 days are G00 rulings and almost all of the evidence window is bench work, so reviewing the producers' output must fit the remaining half day and the submission window. If G00 finishes sooner than its estimate, the evidence window grows day for day.
- **More sessions add host-only work.** Each extra producer session adds 5.5 EU of host work inside the window (for example LOC-02 and LOC-04 to complete A06's host evidence, then CRD-05 and APP-01). They cannot add bench work.

Tasks: DOC-01, DOC-09, DOC-10, ELEC-01, EVAL-10, EVAL-14, LOC-01, LOC-03, SYS-01, SYS-02, SYS-04, SYS-05, SYS-11, SYS-12, UWB-01, UWB-02, UWB-03, UWB-04, UWB-05.

**The reduced submission.** DOC-09 drafts the report, deck and demonstration plan from the dispositions while the evidence runs (after DOC-01 and SYS-12). DOC-10 runs from T−5 to T: results from the frozen evidence (G27 applied to the cut-line), claims frozen and independently reviewed at T−3 (G28), release verified at T−1 (G29), the bench or recorded demonstration per the run-sheet, and the GitHub Release, which is a remote write needing the maintainer's approval. Neither task needs MA ([FINAL-SUBMISSION-PLAN.md](FINAL-SUBMISSION-PLAN.md)).

| Scope item | CUT-3W disposition | Evidence tasks | Note |
|---|---|---|---|
| A01 Six UWB-equipped nodes | Bench evidence | ELEC-01, UWB-02, UWB-03, UWB-04, UWB-05, SYS-05 | Six boards inspected, brought up and allocated; stock Qorvo and BU03 baseline ranging on the bench. Calibration (UWB-12) and venue use NOT ACHIEVED. |
| A02 Mixed-vendor UWB interoperability | NOT ACHIEVED | — | Neither the stock characterisation (UWB-06), the BU03 restore proof (UWB-09), the custom route nor the G05 decision point is reached. |
| A03 Peer discovery and node configuration | NOT ACHIEVED | — | Protocol v2 (NET-01), discovery, node configuration and the role applications are not reached. |
| A04 Reliable multi-hop mesh networking | NOT ACHIEVED | — | Protocol v2 (NET-01), codec, forwarding and multi-hop characterisation are not reached. |
| A05 Multi-node ranging scheduler | NOT ACHIEVED | — | Needs the custom-firmware scheduler (UWB-14/15). |
| A06 Position estimation and tracking quality | Host-tested only | LOC-01, LOC-03 | Spatial contracts and range ingest and validation verified on the host. Synthetic generator (LOC-02), snapshot solver (LOC-04), tracker and live positions NOT ACHIEVED. |
| A07 Two tracked mobile platforms | NOT ACHIEVED | — | No mobile platform is tracked. |
| A08 Shared-zone coordination | NOT ACHIEVED | — | Coordination protocol (CRD-01), occupancy predicate (CRD-05) and coordinator are not reached. |
| A09 Simple fixed-route demonstration car | NOT ACHIEVED | — | Motor characterisation (VEH-01), vehicle interface (VEH-05) and the car are not reached. |
| A10 UGV raw-data and service API | NOT ACHIEVED | — | Host parsers (UWB-16), the Linux runtime and the API are not reached. |
| A11 UGV live tracking and integration | NOT ACHIEVED | — | Bridge protocol (BRG-01) not reached (external dependency). |
| A12 Perfboard integration | NOT ACHIEVED | — | Perfboard integration not started (P1). |
| A13 Monitoring dashboard | NOT ACHIEVED | — | Event envelope (DASH-01), evidence tooling (EVAL-02) and dashboard are not reached. |
| A14 Quantitative evaluation | Partial (bench) | EVAL-14, UWB-03, UWB-05 | Frozen bench-gate definitions and the stock ranging baselines are the only quantitative hardware results. Venue experiments NOT ACHIEVED. |
| A15 Nine-node communication mesh | NOT ACHIEVED | — | Nine-node mesh (SYS-13) not reached. |
| A16 Nine UWB-equipped nodes | NOT ACHIEVED | — | Expansion; hardware not held. |
| A17 Three simultaneous mobile participants | NOT ACHIEVED | — | Expansion; hardware not held. |
| X02 Proximity-gated messaging / bounded payloads | NOT ACHIEVED | — | Proximity policy (APP-01) and evaluator (APP-02) are not reached. |

The maintainer accepts or changes CUT-3W at G00 (ED-01); SYS-12 records the result and the dated timeboxes.

### 9.2 Tranches beyond the cut-line

The tranches answer what each further week buys. Each adds the fallback-route dependency closure of its terminal tasks to CUT-3W and the tranches before it, so every row is cumulative. The order follows the critical path on the fallback route and the A items each tranche unlocks. The terminals and figures are in [registers/milestones.json](registers/milestones.json) (`tranches`); the validator recomputes them, including the week bounds, and checks that the last tranche equals H1.

Weeks are a window-aware lower bound in working days ÷ 5. Nothing but governance runs before G00 (4.5 days); the maintainer's bench work runs in series; and a horizon that ends at a tranche short of MF adds a five-day reduced submission after its last evidence. For such a tranche the bound is the largest of its last evidence finish, 4.5 + its bench days and 4.5 + its producer EU ÷ sessions, plus five days; for TR9 and TR10, which reach MF, it is the largest of the MF finish, 4.5 + bench days and 4.5 + producer EU ÷ sessions. The bench days and producer EU exclude governance and the submission window's own work. The figures are at full depth, so they are conservative, and maintainer review comes on top. The reduced submission at the end of a tranche reuses DOC-10: its window is added to the time, but its 5 EU are counted once.

| Tranche | Adds | Tasks | EU | Maintainer bench days | Producer-session EU | Earliest finish (with submission) | Weeks, 4 sessions | Weeks, 6 sessions | Weeks, 8 sessions |
|---|---|---|---|---|---|---|---|---|---|
| CUT-3W | Default ≤3-week cut-line (§9.1) | 19 | 38 | ≈7 | 31 | 15 | 3.0 | 3.0 | 3.0 |
| TR1 | G05 decided on F1 (fallback package and decision record) | 26 | 61 | ≈12.4 | 48.6 | 23.5 (28.5) | 5.7 | 5.7 | 5.7 |
| TR2 | Multi-hop characterisation and nine-node mesh | 58 | 156 | ≈29.2 | 126.8 | 33 (38) | 7.6 | 7.6 | 7.6 |
| TR3 | Proximity-gated service over the mesh | 62 | 169.5 | ≈30.8 | 138.7 | 33 (38) | 8.2 | 7.7 | 7.7 |
| TR4 | Embedded coordinator with fault injection | 67 | 187 | ≈34 | 153 | 35.5 (40.5) | 9.0 | 8.3 | 8.3 |
| TR5 | Car controller and bench safety (wheels off) | 73 | 206 | ≈41.6 | 164.4 | 35.5 (40.5) | 9.8 | 9.8 | 9.8 |
| TR6 | Venue, calibration, lane build and static accuracy (the ROUTE_1D run of LOC-13 needs the lane, VEH-07) | 91 | 269.5 | ≈62 | 207.5 | 35.5 (40.5) | 13.9 | 13.9 | 13.9 |
| TR7 | Car in the coordination loop and coordination experiments | 93 | 281.5 | ≈66.8 | 214.7 | 43.5 (48.5) | 14.9 | 14.9 | 14.9 |
| TR8 | Linux API and dedicated bridge | 100 | 309.5 | ≈71.6 | 237.9 | 43.5 (48.5) | 15.8 | 15.8 | 15.8 |
| TR9 | MA and MF closure on the fallback route | 127 | 417.5 | ≈96.2 | 321.3 | 71 | 20.1 | 20.1 | 20.1 |
| TR10 | Rest of H1, listed last for accounting only: the timeboxed custom-route attempt (EARLY wave, run alongside TR1–TR6 when bench time allows), CI and build enablers, design chapters, node schematic, the synthetic ranging generator, Jetson discovery and UGV engagement | 144 | 475.5 | ≈104.8 | 370.7 | 71 | 21.9 | 21.9 | 21.9 |

TR9 already contains everything on the fallback-route path to MA and MF (127 tasks). TR10 adds the other 17 H1 tasks (58 EU, 21.5 of it bench-bound): BLD-03, BLD-05, BLD-06, BLD-09, BRG-02, DOC-03, ELEC-08, FW-13, LNX-01, LOC-02, LOC-18, UWB-07, UWB-08, UWB-10, UWB-11, UWB-22, UWB-23. It is listed last for accounting only. Its custom-route part is in the EARLY issue wave and runs alongside TR1–TR6 whenever bench time allows; its bench days then come out of the same budget earlier.

From TR5 on, the bound is the same at four, six and eight sessions: the maintainer's bench time binds, not session throughput.

A horizon reports every A item at the depth of the last tranche it completes, through a reduced submission after that tranche's last evidence. Items that tranche does not reach keep their CUT-3W disposition (§9.1) or the P0-outside-H1 disposition above.

## 10. Resources and schedule assumptions

- **People.** One maintainer does every hardware, flashing, battery, fabrication, motion and external-communication step (AS02). Software runs in parallel producer sessions with independent review and QA (section H). The UGV maintainer participates in G17/G18 and any UGV motion.
- **Hardware allocation** ([registers/hardware.json](registers/hardware.json)): Glyph G01–G04 reference hosts, G05 car spatial node, G06 car controller, G07 coordinator/relay, G08 gateway/relay, G09 relay (nine mesh participants), G10 dedicated bridge/timing observer, G11 spare. In the preferred deployment, Qorvo Q1/Q2 are references, Q3 the UGV mobile and Q4 the car mobile, and BU03 B1/B2 are references. Under F1, Q4 is reassigned as a third reference, and the car is tracked by the BU03 pair: B1 is the lane-end reference and B2 the car's reporting board. SYS-05 binds serials and MACs to roles; calibration records follow the board.
- **Tools** ([registers/tools.json](registers/tools.json)): everything installs on the data volume under ED-46 after approval (KiCad when ELEC-08 starts); container and virtual-machine storage moves there first. Free tools only; vendor tools that are free with registration are recorded with their licence (AS11). MCP servers or skills for CAD/EDA are adopted only after a capability record shows they work and are never required for acceptance.
- **Calendar mapping.** SYS-12 converts EU to dates using AS14 until the velocity and bench share observed in M0–M1 replace it, together with the maintainer's stated bench availability.

## 11. Fallbacks

| Area | Primary | Fallback ladder | Decision |
|---|---|---|---|
| UWB interop (A02) | Custom DS-TWR both vendors | F1 route-1D BU03 + Qorvo 2-D → F2 half-plane → F3 Qorvo-only single mobile | ED-20 at G05 |
| Two-mobile rate (A05) | Beacon TDMA, 100 ms superframe | 200 ms superframe → fewer references per mobile → report measured rate | G06 |
| Framework | ESP-IDF v6.1.1 | v5.5.6 | G01/G03 |
| Node power | Glyph charger + protected 18650 | HW-465A → USB power banks (disclosed) | ED-29 at G07 |
| Carrier (B01) | Laser-processed single-layer PCB | Perfboard (A12); outsourced PCB only with Q42 exception | G20–G22 |
| Enclosures (B03) | Parametric printed enclosures | Open trays / tripods | G23 |
| Car (A09) | Printed 2WD chassis | Temporary platform; bench-only if motion not authorised | G15/G16 |
| UGV link (A11, X13) | Shared UGV controller bridge | Dedicated bridge (BRG-09) → standalone node → Linux consumer on laptop + disposition | G17/G18 |
| Venue | 4×4 m LOS area | 3×3 m indoor; portable references | G12 |
| Dashboard in demo | Live | Reduced live → recorded replay → MP4 → screenshots | DEMO-PLAN |

## 12. Software-only versus hardware validation

- **Software-only (92 tasks):** contracts, codec and vectors, forwarding and freshness, estimator, registration tools, coordination model check, proximity policy, Linux runtime skeleton, dashboard on fixtures, evidence tooling, analysis, CI. Their acceptance is host tests and review; they never claim hardware behaviour (compile ≠ hardware verified).
- **Software then hardware (11), hardware (70), live (16), mixed (8):** need the bench or venue; each names its approvals (flash, battery, fabrication, vehicle motion, UGV hardware, people recording). The remaining governance (8) and documentation (8) tasks are reviews and records.
- **Virtual-first rule.** Every embedded behaviour is first verified on host against the same pure functions (core-in-the-loop harness NET-09, explorer CRD-03, estimator NEES/NIS), so bench time is spent on measurement rather than debugging logic. The task graph encodes it: the bench tasks NET-12 and FW-15 depend on NET-09, and the embedded coordinator CRD-06 depends on CRD-03.

## 13. Governance of this plan

1. Independent review of this package (G00); findings are kept separate from producer rationale.
2. Maintainer approval of the plan and the Tier-1 decisions in [DECISION-BRIEF.md](DECISION-BRIEF.md).
3. Landing (SYS-01): issue → `docs/<issue#>-master-implementation-plan` from `develop` → PR with `Closes #<issue#>` → merge commit.
4. Promotion (SYS-11): approved `ED-*` become `D28+`; question statuses change; amendment tags approved — in their own PR.
5. Issue waves (SYS-02): epics and milestone trackers, then task issues for M0–M2 together with the EARLY wave (UWB-06…11/18/19/22/23, LOC-15, NET-11, BRG-09, DOC-09 and DOC-10: work that must start before its milestone, chiefly the custom route and F1 for G05, and the reduced submission a short horizon needs). Later waves open as milestones approach ([registers/issues.json](registers/issues.json)).
6. Changes after approval: a plan revision PR updates registers and documents together and re-runs the validator; a changed decision or threshold invalidates dependent evidence only if that evidence has not been frozen against the earlier definition.
