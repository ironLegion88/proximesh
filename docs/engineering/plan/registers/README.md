# Planning registers

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** These registers belong to the master implementation plan. They do not replace the accepted registers in [`../../registers/`](../../registers/) (scope, decisions D01–D27, questions Q01–Q17, evidence, tool capabilities); approved planning entries are promoted there by SYS-11 in a separate PR.

Every file has the envelope `{"schema": "proximesh.plan.<name>/1", "status", "description", "planning_base", "items"}`. Validate with `python -I tools/validate_plan.py` from the plan directory.

| File | Items | Key fields |
|---|---|---|
| `tasks.json` | 211 tasks | `id`, `objective`, `deliverable`, `depends_on`, `deps_any` (one group member suffices), `deps_route` (route-conditional dependencies: the CUSTOM or FALLBACK set that matches the G05 decision applies), `evidence_inputs` (used when complete, never blocking), `earliest_finish_pd` (per route), `milestone`, `priority`, `configuration`, `horizon` (H1/H2/H3/GATED), `route` (COMMON/CUSTOM/FALLBACK/OPTIONAL), `workstream`, `scope_refs`, `decision_refs`, `gate_refs`, `approvals`, `allowed_paths`, `effort_pd` (effort units), `kind`, `acceptance`, `verification`, `review`, `timeboxed`, `absorbs`, `source_dependency_text` |
| `traceability.json` | `scope` (64 items) and `requirements` (FR, NFR, T, CON) | Scope: plan class, inventory, validation type, target milestone, disposition/fallback, workstreams, tasks, gates, decisions, experiments. Requirements: experiments, test levels, decisions |
| `decisions.json` | ED-01…ED-48 | Classification (mandatory, reversible, hardware-gated, externally constrained), alternatives with pros/cons, feasibility, resources, risks, compatibility, evaluation/demo/extensibility impact, recommendation, rationale, required validation, approval, needed-by |
| `questions.json` | Q01…Q45 | Q01–Q17 unchanged from the accepted register with a planning position; Q18–Q45 proposed, with owner |
| `milestones.json` | 11 milestones, 32 gates, route analysis, horizon summary, cut-lines, tranches | Milestone exit criteria, gate criteria, pass/fail actions, approver, evidence tasks; per route, SYS-06 earliest finish, MA/MB/MF closures and critical chains; per horizon, effort, bench-bound effort and maintainer bench days (AS14); the default cut-line CUT-3W with its task set, figures, evidence freeze, submission task, capacity windows (G00, evidence and submission, against the stated producer sessions and the maintainer's bench lane) and a disposition for every Configuration A scope item; tranches TR1–TR10, each cumulative from CUT-3W, with the same figures plus producer-session EU, earliest finish, finish with the reduced submission and window-aware lower-bound working days at four, six and eight sessions |
| `hardware.json` | Inventory allocation | Preferred and F1 allocations, verification needed |
| `risks.json` | Risks RK01–RK36, assumptions AS01–AS14, external dependencies EXT01–EXT10 | Likelihood/impact, mitigation, owner task, trigger |
| `tools.json` | TL01–TL20 | Licence/cost, disk, notes. Each tool is installed and given a capability record by the task that first needs it (ED-46); workstation inventories are not kept in the public plan |
| `tests.json` | Levels T0–T15 and coverage | PRIMARY/SUPPORTING per requirement and level |
| `experiments.json` | EXP-00…EXP-24, EXP-C1…EXP-C5 | Requirements, priority, environment, executing tasks, gate, proposed acceptance |
| `claims.json` | CL-01…CL-25 | Planned claims with required evidence class; all `PLANNED — NOT EVIDENCED` |
| `interfaces.json` | IF-01…IF-13 | Owner, defining task, document, consumers; all PROPOSED |
| `issues.json` | 14 epics, 11 milestone trackers, 211 task issues | Title, labels, `wave` (the milestone, or EARLY for work that opens with the first wave), blockers (`blocked_by`, `blocked_by_any`, `blocked_by_route`), branch pattern (`feat/`, `fix/`, `docs/` or `chore/`), allowed paths; **not to be created before plan approval** |
| `workstreams.json` | WS01…WS14 | Tasks, effort, document |

Effort units (EU): S=1.5, M=4, L=8, intermediate sizes interpolated. Until SYS-12 measures velocity, AS14 converts them: 1 EU ≈ one focused person-day, and about 40% of a bench-bound task's EU (hardware, live, mixed, software-then-hardware) needs the maintainer at the bench. Earliest-finish values assume unlimited parallelism and are lower bounds.
