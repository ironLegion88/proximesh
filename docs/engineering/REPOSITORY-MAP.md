# Workspace and ownership

Sibling directories, no parent Git repo or submodules assumed: `proximesh/` active, `proximesh-archive/` private historical reference (not initialized at independent review), `UGV/` live external repository, `proximesh-original-sources/` immutable local source bundle, `proximesh-onboarding/` local staging only. Active repo must be self-contained for normal development. Do not nest, move or recreate repositories. Do not initialize or publish archive without approval.

| Existing path in proximesh | Role |
|---|---|
| `firmware/ProxiMesh/ProxiMesh.ino` | Legacy v0.4 implementation; preserve behavior |
| `host/` | Serial GUI/CLI, BU03 setup and launch tools |
| `tests/` | Four existing mocked host tests and binary fixtures |
| `docs/midterm/` | Historical submitted/recovered artifacts; identity limitations apply |
| `docs/final-project/` | Original specification and planned BoM; immutable historical input |
| `docs/engineering/` | Current requirements/context after approval; new work only under plan |

Future code, PCB, CAD, dashboard, simulator, experiments, report/deck paths to be selected by reviewed plan; do not create empty directory trees just to impose architecture. Reusable bridge, protocol, Qorvo firmware, portable core, Linux runtime and adapters owned by proximesh. UGV-specific integration and regression tests in UGV via narrow PR, never transplant ProxiMesh Git rules. Actual UGV remote permissions unknown; use collaborator branch or fork with upstream remote once approved. Combined-system results in proximesh, cite both exact revisions. Immutable UGV ZIP not live clone. No direct external protected branch edits. Preserve original rover files in local bundle; derived CAD licensing distinct.
