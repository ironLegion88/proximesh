# Final submission strategy

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** The course deadline, rubric, report length, talk length and demonstration format are unknown (Q17); AI-use disclosure and reuse policy are unknown (Q32). This plan is modular so it can be re-cut when those are known. Course deliverables are a report, a presentation and a demonstration (D19).

## 1. Deliverables

| Deliverable | Source of truth | Owner task | Gate |
|---|---|---|---|
| Report (PDF; DOCX if required) | Markdown sources under `docs/report/`, rendered with pandoc (ED-44) | DOC-01…04 | G28 |
| Presentation deck (PPTX and PDF) | Outline below; figures regenerated from analysis code | DOC-05 | G28 |
| Demonstration | [DEMO-PLAN.md](DEMO-PLAN.md) run-sheet and fallback kit | DOC-06 | G25 / rehearsal |
| Evidence bundle | Run manifests, raw-data hashes, analysis code, claim ledger | EVAL-08, EVAL-09 | G27 |
| Release | `develop` → `main` PR, tag and GitHub Release on the maintainer's request | DOC-08, SYS-09 | G29 |
| Reduced submission (a horizon that ends short of MF) | Report, deck and demonstration built from the cut-line or tranche dispositions (section 2.1) | DOC-09, DOC-10 | G27–G29 |

## 2. Timeline relative to submission day T

| When | Step | Gate |
|---|---|---|
| Week 1 of any horizon | Report skeleton with requirement mapping and disclosure placeholder; document toolchain; design chapters drafted from approved contracts as they land | — |
| T−5 days | **Evidence freeze:** every evidence run references frozen SHAs; no firmware change without re-running the affected experiments | G27 |
| T−3 | **Claims freeze** and independent claim review (fresh reviewer receives report/deck, ledger and evidence paths, not the producer's summary); visual review of every figure and screenshot | G28 |
| T−2 | Final venue rehearsal on the evaluated build, recorded as the L2 fallback | EXP-22 |
| T−1 | Release package assembled; release verifier extracts it, checks hashes and reproduces the documented commands | G29 |
| T | Submission; release PR merged only with maintainer approval | — |

If MF follows MA directly (short horizon), the same steps apply with the Configuration B items reported as deferred.

### 2.1 Reduced submission (a horizon that ends short of MF)

A horizon that ends at the default cut-line CUT-3W or at a tranche short of MF (MASTER-PLAN §9.1–9.2) cannot use the DOC-02…08 chain, because its results chapters depend on the MA campaign (EVAL-08). It uses the reduced submission instead, which needs neither MA nor MF:

- **DOC-09, while the evidence runs:** the report built from the dispositions (condensed design and method chapters, a disposition for every A item, limitations), the deck, the demonstration plan (bench session or recording) and its run-sheet.
- **DOC-10, T−5 to T:** the same evidence freeze (G27), claims freeze and independent claim review at T−3 (G28) and release verification at T−1 (G29), applied to the cut-line or tranche evidence; the bench or recorded demonstration per the run-sheet; the release on the maintainer's request.
- **No venue rehearsal under CUT-3W:** it has no venue work, so the T−2 rehearsal does not apply, and the demonstration is a bench session or a recording, disclosed as such.

Every A item the horizon does not reach is reported with its disposition, never omitted.

## 3. Report structure (requirement-mapped)

| § | Section | Scope / requirements | Evidence |
|---|---|---|---|
| — | Front matter: reporting-convention box (implemented / observed / measured / derived / simulated / proposed); disclosure | STYLE-AND-GIT conventions | — |
| 1 | Introduction and problem | Specification objectives | — |
| 2 | Requirements and scope status (FR table with implementation and verification level; A/B/C status) | All FR, scope register | QA register |
| 3 | Architecture: planes, observer boundary, deployments | X11–X14, CON-04 | Source review |
| 4 | Hardware and physical integration | A01, A12, B01–B08 | Bring-up records |
| 5 | Embedded runtime, protocol and resource budgets | B09–B11, NFR-01 | EXP-14 |
| 6 | Monitoring dashboard, recording and replay | A13, X03–X05, B14, FR-12/13 | EXP-18, EXP-19 |
| 7 | Simulation (tier-labelled) | X06, X07 | Simulation verification |
| 8 | Evaluation methodology: ground truth, clocks, statistics, exclusions, freeze | A14 | EXP-00 |
| 9 | Results by family: ranging/interop; localization; age/expiry; proximity gate; multi-hop/recovery; coordination/vehicle; timing/resources; power; UGV integration | FR-02–FR-11, X02, B13 | EXP-01…EXP-21 |
| 10 | Target compliance table: target, result, conditions, n, MET / NOT MET / NOT EVALUATED, claim ID | T-01…T-07 | Claim ledger |
| 11 | Demonstration summary (as presented; recorded runs referenced) | B13, D19 | D-runs |
| 12 | Limitations, shortfalls, threats to validity (including every fallback invoked and every NOT_RUN) | — | — |
| 13 | Future work (Configuration C, research directions without novelty claims) | C01–C15 | — |
| 14 | Conclusion | — | — |
| App. | Evidence index (claim → runs → figure → script); run manifests including failed and excluded attempts; QA register; reproduction instructions; scope register status; third-party attribution | — | — |

## 4. Presentation outline (15-minute baseline; 10- and 20-minute variants)

| # | Slide | Point | 15 min | 10 min | 20 min |
|---|---|---|---|---|---|
| 1 | Title | Project, course, one-line system statement | 0:20 | 0:15 | 0:20 |
| 2 | Problem | Fresh, geometrically useful spatial observations for coordination under loss and constraints | 0:40 | 0:30 | 0:50 |
| 3 | Scope delivered | A/B/C status: implemented / verified level / not done | 0:40 | 0:30 | 0:50 |
| 4 | Architecture | Planes, embedded coordinator, observer boundary | 0:50 | 0:40 | 1:00 |
| 5 | Nodes and hardware | Roles, allocation, photos | 0:30 | drop | 0:40 |
| 6 | Ranging and interoperability | EXP-01–03; fallback configuration if used | 0:40 | 0:30 | 0:50 |
| 7 | Localization against targets | EXP-05/06/09 with MET / NOT MET / NOT EVALUATED | 0:50 | 0:40 | 1:00 |
| 8 | Multi-hop and recovery | EXP-11/12 with topology mode | 0:40 | 0:30 | 0:50 |
| 9 | Gate and coordination | EXP-10/16/17 | 0:40 | 0:30 | 0:50 |
| 10 | Live demonstration | Compressed run-sheet (S2, S3, S6 + replay) | 6:00 | 4:00 | 8:00 |
| 11 | Simulation (labelled) | Tier and assumptions; no scale claim | 0:30 | drop | 0:50 |
| 12 | Evaluation summary | Target compliance table | 0:40 | 0:30 | 0:50 |
| 13 | Limitations and shortfalls | Stated plainly, with consequences | 0:40 | 0:30 | 0:50 |
| 14 | Conclusion | Two or three supported statements; C as future work | 0:20 | 0:15 | 0:30 |
| — | Buffer and transitions | | 1:00 | 0:40 | 1:50 |

Every number on a slide carries its evidence class and a run-ID footnote; limitations get their own slide. Overtime: drop slides 5 and 11, then shorten the demonstration by the run-sheet drop order.

## 5. Disclosure and attribution

- A section "Use of AI-assisted tools and reuse of prior work" is completed under the actual course policy (Q32); the release checklist fails while it is a placeholder.
- Third-party attribution: reference rover design (CC BY-NC-SA 4.0, D27, with derived parts in a separately licensed folder), Qorvo SDK-derived code under its licence terms (Q20), UGV repository contributions under the UGV project's terms, open-source tools and libraries used.
- Publication of raw evidence, trajectories and videos follows Q33; nothing showing identifiable people is published without consent.

## 6. Release package

| Item | Content |
|---|---|
| Source | Repository at the release tag (merge commit on `main`) |
| Report and deck | Rendered PDF/DOCX/PPTX with source hashes |
| Evidence | Run manifests, hashes, analysis outputs; large raw data as hashed release assets (ED-42) |
| Demonstration kit | Run-sheet, rehearsal recordings, MP4s, screenshots |
| Reproduction | Commands to rebuild firmware in the pinned container, re-run host tests and regenerate figures from raw data |
| Registers | Final scope status, decisions, questions, QA register, claim ledger |

Tags and GitHub Releases are created only when the maintainer asks; merging `develop` into `main` always needs maintainer approval.
