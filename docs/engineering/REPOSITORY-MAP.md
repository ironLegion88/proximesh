# Workspace and ownership

Three sibling repositories, no parent Git repo or submodules: `proximesh/` (this repository, public), `proximesh-archive/` (private: the knowledge archive under `knowledge/`, the immutable original-source bundle under `original-sources/` and the planning and review records under `planning/`) and `UGV/` (live external repository). The active repo must be self-contained for normal development. Never copy archive content into this repository. Do not nest or recreate repositories, and do not publish the archive without the maintainer's approval.

| Existing path in proximesh | Role |
|---|---|
| `firmware/ProxiMesh/ProxiMesh.ino` | Legacy v0.4 implementation; preserve behavior |
| `host/` | Serial GUI/CLI, BU03 setup and launch tools |
| `dashboard/` | Observer-only live dashboard (FastAPI, plain HTML/JS): serial and mock ingest, state model, JSONL recorder, optional Rerun sink; run `python -m proximesh_dashboard --mock` |
| `tests/` | Four existing mocked host tests and binary fixtures |
| `core/loc/` | Positioning library (C99): range ingest, 2-D snapshot solver, ROUTE_1D estimator and its reference calibration fit; standalone CMake and CTest |
| `core/net/` | Portable C99 ESP-NOW mesh library (`pm_net`): dedup, flooding, unicast routing, E2E-acked commands; fixed-size, host-tested |
| `core/coord/` | Zone coordinator and vehicle client kernels (C99, host-tested), including a seeded random-walk explorer in `tests/explore.c` |
| `host/uwb/` | UWB tooling: stock-output parsers (BU03 UART2 and AT reply, Qorvo CLI; both checked against bench captures), synthetic range generator, bench checklist |
| `docs/midterm/` | Historical submitted/recovered artifacts; identity limitations apply |
| `docs/final-project/` | Original specification and planned BoM; immutable historical input |
| `docs/engineering/` | Current requirements/context after approval; new work only under plan |
| `protocol/` | Wire codec: C99 `pm_wire/`, Python mirror `python/pm_wire.py`, shared `vectors/`, tests; see `protocol/README.md` |
| `apps/node/` | ESP-IDF mesh node firmware for the esp32s3 (relay and bridge roles, USB CLI, NVS settings) with a bridge dump tool in `tools/` |
| `apps/car/` | ESP-IDF demonstration car controller firmware for the Glyph S3: motor safety, zone client, BU03 reader, own ROUTE_1D position, lane reference calibration; host tests in `tests/` |
| `apps/common/` | `demo_registration.h`: node IDs, zone and route lines shared by the coordinator, car and UGV link |
| `apps/coordinator/` | ESP-IDF zone coordinator firmware over `core/coord/` |
| `platform/esp-idf/components/` | ESP-IDF component wrappers over portable code (`pm_wire`) |
| `platform/esp-idf/components/pm_net/` | ESP-IDF component wrapping the portable `core/net/` mesh library |
| `platform/esp-idf/components/pm_espnow/` | ESP-IDF ESP-NOW radio adapter for `pm_net`: broadcast send, receive queue, NVS channel |
| `platform/arduino-bridge/` | Arduino-ESP32 `ProxiMeshBridge` leaf client; vendored `pm_wire` copy checked by `tools/sync_pm_wire.py --check` |
| `platform/ros2/proximesh_ros/` | ROS 2 package for the UGV's Jetson: Qorvo tag parsing, 2-D solve through `core/loc`, `mesh pos` to the UGV Glyph, anchor calibration in place; runs and tests without ROS |
| `hardware/pcb/node-carrier/` | Node carrier PCB rev A: KiCad project, pin map, fabrication files, ERC/DRC reports; not yet fabricated |
| `CMakeLists.txt`, `CMakePresets.json` | Host-side build and CTest entry point for portable code |

Future code, PCB, CAD, dashboard, simulator, experiments, report/deck paths to be selected by reviewed plan; do not create empty directory trees just to impose architecture. Reusable bridge, protocol, Qorvo firmware, portable core, Linux runtime and adapters owned by proximesh. UGV-specific integration and regression tests in UGV via narrow PR, never transplant ProxiMesh Git rules. Actual UGV remote permissions unknown; use collaborator branch or fork with upstream remote once approved. Combined-system results in proximesh, cite both exact revisions. Immutable UGV ZIP not live clone. No direct external protected branch edits. Preserve original rover files in local bundle; derived CAD licensing distinct.
