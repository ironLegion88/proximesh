# Planning baseline verification — 2026-12-07

Status: **CANDIDATE planning record.** Observations as of the date above; they are not approvals and not hardware evidence.

Record type: producer-side verification of the workspace at the start of master implementation planning. Read-only checks only; no build, flash, hardware, CAD or PCB operation was performed. Results below are offline or source-level observations, not hardware evidence.

## Repository revisions

| Repository | Ref | Expected | Observed | Working tree |
|---|---|---|---|---|
| proximesh | `develop` | `865d11e50edc82ba557bc97e33258b673a8f48ab` | `865d11e` = `origin/develop` | clean |
| proximesh | `main` | `87395ce776a518876c4b5cc62aa0924f2ca5c888` | `87395ce` = `origin/main` | — |
| UGV | `main` | `996ad7ac738fb95154acea464272d281e3fe7c22` | `996ad7a` = `origin/main` | clean |
| proximesh-archive | — | not a Git repository (by design, pending approval) | not a Git repository | — |

No revision drift. The engineering documents cite `e768de9` as the archive-derivation baseline; `865d11e` adds the onboarding context on top of it and does not change implementation files.

### Minor governance observations (no action taken)

| ID | Observation | Suggested disposition |
|---|---|---|
| BV-01 | Issue #10 remains OPEN although PR #11 (into `develop`) and release PR #12 (into `main`) are merged. | Maintainer closes #10 manually or confirms intended closure semantics. |
| BV-02 | Branch `docs/10-onboard-implementation-context` still exists locally and on `origin` after merge. | Delete on GitHub only with maintainer approval (remote branch deletion requires approval). |
| BV-03 | PR #12 body shows shell-mangled inline code (`\docs/engineering/\`, `\irmware/...`). | Cosmetic; optionally edit the PR description. Future PR bodies should be passed through a file (`gh pr create --body-file`). |
| BV-04 | `SPECIFICATION.md` heading still reads "candidate for onboarding acceptance" after PR #11/#12 merged. | Update the status line in the first docs change after plan approval. |
| BV-05 | `UGV` tracks 198 `firmware/.cache/clangd` index files. | External repository; no ProxiMesh action. Mention to the UGV maintainer only if relevant to a PR. |

## Accepted engineering context counts

| Item | Expected | Observed | Source |
|---|---:|---:|---|
| Historical scope entries (A01–A17, B01–B17, C01–C15) | 49 | 49 | `registers/scope.json` |
| Subsequent amendments (X01–X15) | 15 | 15 | `registers/scope.json` |
| Recorded decisions (D01–D27) | 27 | 27 | `registers/decisions.json` |
| Open questions (Q01–Q17) | 17 | 17, all `OPEN` | `registers/questions.json` |
| Evidence entries (E01–E17) | — | 17 | `registers/evidence.json` |

## Archive and original-source integrity

| Check | Command | Result |
|---|---|---|
| Archive manifest and checksums | `python -I -B proximesh-archive/tools/verify_archive.py` | `PASS: 61 files verified`; manifest amendment revision `02`, scope 49, amendments 15 |
| Original-source companion | `sha256sum -c SHA256SUMS.txt` in `proximesh-original-sources/` | 7/7 `OK` (S01, S04, S08, S09, S10, S11, S17) |
| Final specification PDF | `sha256sum docs/final-project/ProxiMesh_Final_Project_Specification.pdf` | `0e404e33…393d61c`, matches S19 record |

## Offline tests

| Check | Command | Result |
|---|---|---|
| Four mocked host protocol tests | `python -B -m unittest -v tests/test_protocol.py` (in `proximesh/`) | 4/4 PASS (0.044 s). `pyserial` is not installed in the system interpreter, so the test module's built-in `serial` mock was used. |
| Fixture parity | `sha256sum tests/fixtures/*` | both `c0cc2217…675411`, 21,494 bytes |

## Implementation status (source-level)

| Area | Status | Basis |
|---|---|---|
| v0.4 two-node ESP-NOW discovery and stop-and-wait file transfer | IMPLEMENTED, SOURCE_REVIEWED | `firmware/ProxiMesh/ProxiMesh.ino` (899 lines; Arduino-ESP32 3.x; ESP-NOW ch 6; 12-byte packed header; `peers[3]`) |
| BU03 37-byte UART range parsing, EMA, 2 m gate | IMPLEMENTED; physical behaviour BENCH_OBSERVED_REPORTED only | same file; `UWB_STRICT_CHECKSUM=false`, `NODE_ID 2` compile-time |
| Host GUI/CLI/BU03 AT tools | IMPLEMENTED; parsers OFFLINE_VERIFIED | `host/*.py` (947 lines) and the four tests |
| Multi-hop routing, localization, coordination, Qorvo firmware, Linux runtime, bridge, dashboard, PCB, CAD, car | NOT_IMPLEMENTED | absence in source tree |
| CI | NOT_PRESENT | no `.github/` directory |

## UGV integration surface (source-level confirmation of F1–F3)

| Finding | Observation at `996ad7a` |
|---|---|
| F1 | `firmware/platformio.ini`: `platform = espressif32@^6.9.0`, `framework = arduino`, `board_build.flash_size = 4MB`, `board_upload.maximum_size = 1966080`, `min_spiffs.csv`, `ARDUINO_USB_CDC_ON_BOOT=1`, `CONFIG_ASYNC_TCP_RUNNING_CORE=0`, firmware version `1.1.0` |
| F2 | `firmware/src/net.cpp`: 60 000 ms AP retry (`nextApRetry`), 15 000 ms station-loss threshold before rescan, asynchronous `WiFi.scanNetworks(true, false)`, mode switches among `WIFI_AP`, `WIFI_STA`, `WIFI_AP_STA` |
| F3 | `firmware/src/pins.h`: motor PWM includes 43/44; I2C 14/16; J6 `PORT_A`=17, `PORT_B`=18 (CAN/UART1/I2C-slave); `EXP_IO`=35 spare; NeoPixels 36/37; BTS7960 drivers |
| Link | `firmware/src/port.cpp` opens `Serial1` on J6 (RX buffer 1024, TX buffer 4096) at the configured baud; USB CDC is `Serial` |
| ESP-NOW | No ESP-NOW usage anywhere in the UGV repository |
| ROS 2 | `simulation/` targets ROS 2 Jazzy (`/opt/ros/jazzy`); README states the same stack is meant to run on a Jetson Orin Nano |
| Access | Upstream contributions go through a fork and pull request under the UGV maintainer's rules (STYLE-AND-GIT Amendment 01). |

## Toolchain prerequisites

Tool needs per workstream are in [registers/tools.json](registers/tools.json); each is installed by the task that first needs it, under ED-46, and recorded with a capability check. Observed at planning time:

| Need | State at planning | Installed by |
|---|---|---|
| Git and GitHub CLI; Python 3 with the scientific stack; Node.js; CMake and a host C/C++ compiler; Docker with WSL 2; VS Code | Available | — (project venv and pins created by BLD-01) |
| ESP-IDF container image, Arduino-ESP32 2.0.17 with arduino-cli, esptool; PlatformIO | To install | BLD-01 (ESP-IDF image, Arduino-ESP32 and esptool); BRG-03 (PlatformIO, recording the UGV's lock). BLD-05 and BLD-06 build in CI |
| SEGGER J-Link software, nRF command-line tools, Qorvo SDK, Arm GNU toolchain, STM32 flasher, OpenOCD | To install | UWB-01 |
| KiCad, FreeCAD | To install | ELEC-08, MECH-02 |
| ROS 2 containers, OpenCV, pandoc and diagram renderers | To install | ROS-04, EVAL-04, DOC-02 |
| MCP servers or skills for engineering tools | None configured | Adopted only after a capability record (TL20) |

Disk: the system volume has limited free space, so toolchains, SDKs, container images and WSL distributions are installed on a separate data volume or explicitly budgeted (ED-46, RK29).

Installation authority: D17 approves free additional tools with verified MCPs. ED-46 proposes recording a standing approval for free, trustworthy tools under D17's criteria as an accepted decision (SYS-11); until then each task tagged `TOOL_INSTALL` asks for approval. No installation is part of this planning phase.
