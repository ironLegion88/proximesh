# Workspace and ownership

Three sibling repositories, no parent Git repo or submodules: `proximesh/` (this repository, public), `proximesh-archive/` (private: the knowledge archive under `knowledge/`, the immutable original-source bundle under `original-sources/` and the planning and review records under `planning/`) and `UGV/` (live external repository). The active repo must be self-contained for normal development. Never copy archive content into this repository. Do not nest or recreate repositories, and do not publish the archive without the maintainer's approval.

| Existing path in proximesh | Role |
|---|---|
| `firmware/ProxiMesh/ProxiMesh.ino` | Legacy v0.4 implementation; preserve behavior |
| `host/` | Serial GUI/CLI, BU03 setup and launch tools |
| `tests/` | Four existing mocked host tests and binary fixtures |
| `docs/midterm/` | Historical submitted/recovered artifacts; identity limitations apply |
| `docs/final-project/` | Original specification and planned BoM; immutable historical input |
| `docs/engineering/` | Current requirements/context after approval; new work only under plan |
| `protocol/` | Wire codec: C99 `pm_wire/`, Python mirror `python/pm_wire.py`, shared `vectors/`, tests; see `protocol/README.md` |
| `apps/node/` | ESP-IDF application skeleton for the esp32s3 mesh node (links `pm_wire`) |
| `platform/esp-idf/components/` | ESP-IDF component wrappers over portable code (`pm_wire`) |
| `CMakeLists.txt`, `CMakePresets.json` | Host-side build and CTest entry point for portable code |

Future code, PCB, CAD, dashboard, simulator, experiments, report/deck paths to be selected by reviewed plan; do not create empty directory trees just to impose architecture. Reusable bridge, protocol, Qorvo firmware, portable core, Linux runtime and adapters owned by proximesh. UGV-specific integration and regression tests in UGV via narrow PR, never transplant ProxiMesh Git rules. Actual UGV remote permissions unknown; use collaborator branch or fork with upstream remote once approved. Combined-system results in proximesh, cite both exact revisions. Immutable UGV ZIP not live clone. No direct external protected branch edits. Preserve original rover files in local bundle; derived CAD licensing distinct.
