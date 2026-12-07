# Master implementation plan (candidate)

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** Nothing described here is implemented or measured.

Start with [MASTER-PLAN.md](MASTER-PLAN.md): it holds the navigation index for every document, register and diagram in this directory. Maintainer decisions are collected in [DECISION-BRIEF.md](DECISION-BRIEF.md); the verified planning base is in [BASELINE-VERIFICATION.md](BASELINE-VERIFICATION.md).

Integrity checks, from this directory with the Python standard library only:

- `python -I tools/validate_plan.py` checks register integrity and cross-references. It recomputes every task's earliest finish on both routes, the stored critical chains link by link, the milestone closures and MA-closure counts, the horizon figures (producer-session EU included), the default cut-line (its evidence freeze, submission task and capacity windows) and the tranches with their week bounds (the last must equal H1). It checks that horizons are nested (one named custom-route exception), that every non-governance task waits on G00 (SYS-02), that each measurement gate's own freeze root names it and lies upstream of its evidence (the naming check is a text match on the root's deliverable), approvals, that EARLY-wave work waits only on first-wave work and every other issue opens with its milestone, and it verifies markdown links and the file hashes in `MANIFEST.sha256`. Any-of dependency groups follow one rule everywhere: the member that finishes earliest on the route.
- `sha256sum -c MANIFEST.sha256` checks the file hashes alone.
