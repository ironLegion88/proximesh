# Independent multidisciplinary engineering workflow

## Roles and authority
Logical roles, not permanent vendor agents. Primary orchestrator can be Antigravity Gemini; Codex and Claude Code available for fresh independent sessions, interchange freely. Verify actual delegation capabilities. If unavailable, separate sessions and transfer artifacts rather than simulated subagents. Human maintainer approves consequential choices and scope, test methodology, hardware/fabrication, safety, publication and release. No role may approve its own artifact.

| Role | Output | Independent check |
|---|---|---|
| Orchestrator | Task graph, issue IDs, interface dependencies, allowed paths, handoff tracking | Human scope gate |
| Architect / planner | Alternatives, constraints, decision proposals, dependencies, test/acceptance criteria | Fresh plan reviewer |
| UWB firmware / interoperability | SDK record, ranging firmware, calibration, raw protocol | Radio reviewer + hardware QA |
| Embedded / network / protocol | Portable logic, runtime, bounded queues and wire contracts | Software reviewer + QA |
| Spatial / coordination | Estimation, freshness, zone policy and local failsafe interface | Systems reviewer + scenario QA |
| Electrical / PCB | Pin/power budget, native schematic/layout, manufacturing files | Independent electrical reviewer and ERC/DRC + bench QA |
| Mechanical / CAD | Native parametric designs, assembly, mounts, fit/antenna | Mechanical reviewer + fit QA |
| Vehicle / external integration | Car response and watchdog; Linux/ROS; reusable bridge and UGV integration | System reviewer + upstream maintainer + regression QA |
| Host / dashboard / simulation | Live gateway, UI, replay, model and reproducible scenarios | Independent reviewer + UI/model QA |
| Experiment methodology / operator | Frozen run definition, raw traces, exclusions, execution | Independent evidence auditor |
| Report author / presentation producer | Evidence-linked report/deck/demo | Independent claim and visual reviewer |
| Release preparer | Exact artifacts, hashes, reproduction instructions | Independent extraction/reproduction verifier |

## Lifecycle and gates
1. Orientation: verify working tree, actual revision, tools and approved scope; load minimal context. Before work identify issue per Git policy and base SHA; define bounded task packet, inputs, allowed paths, forbidden actions, acceptance and dependencies. Do not invent completed tasks.
2. Plan: architect proposes alternatives with tradeoffs, including validation and fallback; independent plan reviewer challenges assumptions. Human chooses consequential options. Approved master plan is separate deliverable; no detailed implementation planning until authorized. Existing approved plans can be reused; update when interface/scope changes.
3. Produce: assigned producer implements only bounded artifact; no unapproved changes to other areas. Parallel tasks only with distinct paths/contracts or separate worktrees and controlled integration; no simultaneous edits to shared files. Record base/candidate SHA or design hash and commands/results. Preserve handoff.
4. Review: fresh reviewer reads task packet, actual diff/artifact, source contracts and producer handoff; checks correctness, scope and evidence, records severity and exact revision. No silent edits or self-approval. Producer fixes; reviewer rechecks changed artifact. Blocking high findings unresolved means no acceptance.
5. QA: separate session independently executes relevant checks against exact candidate, not merely producer output. Mark NOT_RUN/BLOCKED explicitly. Offline, source, hardware, simulation claims distinct. Hardware-dependent tasks cannot become hardware-verified via compile or simulation alone.
6. Integrate: verify cross-workstream interface compatibility and combined candidate. UGV requires separate PR review and baseline/disabled/enabled/load/fault regression evidence. Any changed candidate invalidates applicable earlier verification. Human approves fabrication, unsafe or irreversible operations and release.
7. Evidence, documentation and release: freeze run configs before execution; keep raw data/failed runs and hashes. Report and deck authors use approved claim ledger, review by independent reader; release verifier independently checks packaged outputs. No report/deck claims based on unvalidated assumptions.

## Progressive context
L0 AGENTS + START-HERE + task; L1 applicable requirements/scope/decisions; L2 source/interfaces and task plan; L3 tests/evidence/hardware/dependencies; L4 specific historical sources only where needed. Orchestrator passes task packet and relevant paths, not entire history; avoid duplicating large transcripts, redundant agent re-discovery and unnecessary token usage. Store durable decisions and brief handoffs; no secrets. Reviewers independently inspect actual sources, not just summary. Do not turn archive into a mandatory runtime dependency.

## Artifact gates
Firmware/protocol: compile exact dependencies, unit/parser/state/fault tests, time/heap/queue measurements and physical interoperability as applicable. EDA: datasheets/footprint pinout, independent power/ground/RF/rating check, ERC/DRC and fabrication process test, actual bring-up. CAD: native editable source, dimensions/clearance, fit/assembly and licensing, not only STL. Simulation: model assumptions, seed, validated boundary and physical calibration if claimed. Dashboard: actual data provenance, stale/disconnected/replay cases and independent visual checks. Experiment: immutable run ID, exact SHA, hardware/env, acceptance, failed attempts and analysis. Report/release: trace every claim to evidence, package exact reviewed versions, render and inspect.

Tool registry records available vs verified operations and versions, permissions, limitations and evidence. Free tools only; no paid or assumed MCPs. Use templates in `templates/`. Record agent roles in private operational handoffs; public commits/issues/PRs follow project perspective and academic disclosure policy. Do not remove required academic disclosure.
