# Agent workflow and Git execution strategy

Status: PROPOSED as part of the candidate master implementation plan. Extends `WORKFLOW.md` and `STYLE-AND-GIT.md`; it does not replace them. Where this document and those files differ, those files govern until the maintainer approves a change.

## 1. Roles and ownership boundaries

Roles are logical. Any of Claude Code, Codex or Antigravity Gemini may fill a role, but no session may review, QA or accept an artifact it produced. "Fresh" means a new session that receives the task packet and the artifact, not the producer's conversation.

| Role | Owns | May write | Must not | Independent check |
|---|---|---|---|---|
| Orchestrator | Task graph, issue mapping, task packets, integration order, register updates after acceptance | `docs/engineering/plan/registers/*`, issue bodies (after approval) | Produce and accept the same artifact; change requirements | Maintainer scope gate |
| Architect / planner | Decision proposals, interface contracts, alternatives | `docs/engineering/plan/` including `plan/interfaces/` (proposed) | Mark a proposal approved | Fresh plan/design reviewer |
| Task producer | One bounded artifact per task | Only the task's allowed paths | Touch shared contracts, registers or other workstreams' paths | Technical reviewer + QA |
| Independent design reviewer | Challenges a design or contract before implementation | Review record only | Edit the artifact | — |
| Technical reviewer | Diff/artifact correctness against packet and contracts | Review record; PR review comments | Silent fixes | Producer fixes, reviewer re-checks |
| QA agent | Executes predeclared checks against the exact candidate | QA record, raw outputs | Rely on producer output; mark NOT_RUN as PASS | — |
| Integration reviewer | Cross-workstream compatibility of a combined candidate; UGV regression gate | Integration record | Accept own integration branch | Maintainer, UGV maintainer for UGV |
| Evidence reviewer (auditor) | Run definitions, raw data, exclusions, analysis reproducibility | Evidence audit record | Run the experiment they audit | Maintainer owns methodology |
| Report/claim reviewer | Claim ledger to evidence, wording, figures | Claim review record | Author the claims reviewed | — |
| Release reviewer | Extracts packaged artifacts, verifies hashes, reproduces commands | Release verification record | Prepare the release reviewed | Maintainer approves release |
| Maintainer (human) | Scope, consequential decisions, methodology, hardware, fabrication, battery wiring, vehicle motion, safety, publication, merges into `main`, release | Everything | — | — |

## 2. Task contract

Every implementation assignment is issued as a task packet based on `templates/task.md`, extended with the fields below. A packet that lacks any field is not ready for assignment.

| Field | Content |
|---|---|
| Task ID / issue | Plan task ID (for example `NET-03`) and GitHub issue number once created |
| Repository / base SHA | Exact commit the work starts from |
| Branch / worktree | Branch name per policy; worktree path if parallel |
| Requirements and decisions | FR/scope IDs, approved decision IDs, applicable constraints (for UGV: F1–F6) |
| Objective / non-goals | One verifiable outcome; explicit exclusions |
| Allowed paths | Exhaustive list or glob; everything else is read-only |
| Interfaces consumed / produced | Contract IDs and versions (for example `IF-WIRE v0.2 PROPOSED`) |
| Inputs | Exact files, datasheets, measurements, previous handoffs |
| Deliverables | Files, build outputs, records |
| Acceptance criteria | Predeclared, measurable; which are offline, source-level, hardware or simulation |
| Verification obligations | Commands for producer self-check; QA checks; hardware gate if any |
| Dependencies | Task IDs that must be accepted first |
| Forbidden actions | For example: flashing, motion, battery wiring, remote writes, toolchain changes, edits to UGV behaviour |
| Approvals required | Maintainer / UGV maintainer items; the task's `approvals` tags in `registers/tasks.json` (tool install, flash, restorable third-party flash, battery, fabrication, vehicle motion, UGV hardware, remote write, people recording) — see DECISION-BRIEF §3 |
| Handoff destination | Path of the handoff record; named reviewer and QA roles |

Context is passed progressively (L0–L4 in `WORKFLOW.md`). A packet links to the applicable workstream plan section and contracts rather than copying history.

## 3. Git execution in `proximesh`

- Issues: one GitHub issue per task or tightly coupled task group (see `registers/issues.json`). Epics are tracking issues with task lists; they are closed only by the maintainer. Issues open in waves after plan approval: epics and milestone trackers first, then the task issues of M0–M2 together with the EARLY wave (the G05 inputs on both routes, LOC-15, NET-11, BRG-09 and the reduced-submission tasks DOC-09 and DOC-10, which must start before their milestones), then each later milestone's issues as it approaches.
- Branches: from `develop`, named `feat/<issue#>-<topic>`, `fix/<issue#>-<topic>`, `docs/<issue#>-<topic>` or `chore/<issue#>-<topic>`, the repository's existing set. A task whose deliverable is tests uses `feat/` (tests for a capability) or `chore/` (CI). Each task issue in `registers/issues.json` carries its branch pattern, and the validator checks the prefix against this set.
- Commits: Conventional Commits, fine-grained by concern; each commit builds and passes the tests that exist at that point. No AI attribution trailer. Messages describe the change from the project perspective.
- Pull requests into `develop` with `Closes #N`, the verification summary (commands and outcomes, exact SHAs) and links to evidence. PR bodies are passed with `--body-file` to avoid shell mangling (BV-03).
- Merging: on GitHub with a merge commit (`gh pr merge --merge --delete-branch`) after independent review and QA records exist for the exact head SHA. Any push after review invalidates the review for the changed paths.
- Updating a feature branch: merge `develop` into the feature branch; no rebase of published branches; no force push without approval.
- Releases: `develop` → `main` PR with merge commit at each configuration milestone (MA, MB, final). Tags and GitHub Releases only on maintainer request.
- Issue closure: issues closed by PRs into `develop` do not auto-close (non-default branch). The orchestrator closes them after merge with a reference to the merge commit, or the maintainer adopts release-time closure. This resolves BV-01 for future work.

### 3.1 Parallel work

- One worktree per active task: `git worktree add ../proximesh-wt/<issue#> -b <branch> develop`. Worktrees live outside the repository directory, on the data volume.
- Path ownership: each concurrently active task has a disjoint allowed-path set. Shared files are owned by exactly one task at a time:
  - interface contracts under `docs/engineering/plan/interfaces/` — changed only by their defining task (`registers/interfaces.json`), with the SYS-03 consistency review, and merged before dependents start;
  - registers under `docs/engineering/registers/` and `docs/engineering/plan/registers/` — changed only by orchestrator bookkeeping PRs;
  - `REPOSITORY-MAP.md` — changed in the PR that creates a new top-level path.
- Contract-first integration: a producer that needs a contract change stops and raises it; it does not edit the contract in its own branch.
- Integration branches: when two or more accepted branches must be exercised together on hardware before merge, an `integration/<milestone>` branch may be created from `develop` and merged into from the feature branches; it is never merged into `develop` itself. The feature PRs are merged individually afterwards.

## 4. Git execution in `UGV`

The UGV repository is governed by its maintainer. ProxiMesh conventions are not imposed on it.

- Access: contributions go through a fork and pull request (Amendment 01). The fork is created only after approval, with `upstream` pointing to the UGV repository.
- Conventions observed in history: Conventional Commit subjects with plain-language descriptions (for example `feat(firmware): …`, `revert(firmware): …`). No CI or test suite was found. Confirm branch and review expectations with the UGV maintainer before the first PR.
- Each UGV PR records the upstream base SHA and the candidate SHA, the ProxiMesh issue it serves, and links to the regression evidence held in `proximesh` (combined-system results live in `proximesh`, citing both revisions).
- The bridge remains compiled out or disabled by default until the UGV maintainer approves enablement. No change to Wi-Fi behaviour, GPIO allocation, framework, partitions, motor control or protection without separate explicit approval.

## 5. Records and their locations (proposal; decision ED-45)

| Record | Proposed location | Public? |
|---|---|---|
| Task packets, producer handoffs, review and QA records naming agent roles | Private sibling directory `proximesh-ops/` (local, not published) | No |
| Neutral verification summaries | PR descriptions and `docs/engineering/plan/registers/` status fields | Yes |
| Experiment definitions, run manifests, raw-data hashes, analysis sources | `proximesh` under the evidence path selected by EVAL-01 | Yes (raw data size and publication policy per ED-42) |
| Claim ledger | `proximesh` (report source tree) | Yes |
| Decisions and questions | `docs/engineering/registers/` after approval | Yes |

## 6. Gate sequence per artifact class

| Artifact | Producer self-check | Independent review | QA | Hardware / external gate |
|---|---|---|---|---|
| Portable core / protocol code | host build, unit tests, static analysis | software reviewer | QA reruns tests on exact SHA, sanitizer build | none for offline claims |
| ESP32 firmware | build for every target, size report | firmware reviewer | QA build from clean checkout with pinned toolchain | bench run with predeclared checks before any hardware claim |
| Qorvo / BU03 firmware | build or flash-image hash | radio reviewer | QA reproduces range check | interop decision point G05; calibration G13 |
| UGV bridge | builds under UGV's pinned toolchain; size and RAM delta | firmware reviewer + UGV maintainer | regression QA (baseline/disabled/enabled/load/fault) | UGV maintainer approval, bench safety approval |
| KiCad design | ERC/DRC clean, netlist export | independent electrical reviewer | QA re-runs ERC/DRC on exact files | maintainer approves fabrication; bring-up record |
| CAD | native source + STEP export, dimension table | mechanical reviewer | fit check record against measured parts | maintainer approves prints where material or safety relevant |
| Dashboard | tests on recorded and mock data | UI reviewer | provenance/stale/disconnect checks | live check with hardware for LIVE claims |
| Simulation | seeded runs reproducible | model reviewer | QA reruns seeds | calibration evidence for "calibrated" label |
| Experiment | frozen definition approved | evidence auditor | — | maintainer approves methodology |
| Report / deck | claim ledger complete | claim and visual reviewer | rendered output inspection | maintainer approves submission |
| Release | hashes, reproduction commands | release reviewer | extraction test | maintainer approves |

## 7. Tool and agent capability rules

- Claude Code in this environment supports native subagents and worktree isolation; Codex and Antigravity Gemini are available as separate sessions. Independence is achieved by fresh sessions with packets, regardless of vendor.
- MCP servers, skills and plugins are added only if free, from a trustworthy source, with a recorded capability check (`templates/capability.md`) before agents depend on them. Candidate additions are listed in `registers/tools.json`.
- Hardware-touching steps (flashing, power-on of new wiring, battery charging, motor power, vehicle motion) are executed by the maintainer or under the maintainer's direct supervision; agents prepare procedures and analyse outputs.
