# ProxiMesh

**Can a handful of ESP32-S3 boards, with no laptop, router or server in the loop, let two very different vehicles
share one stretch of floor?**

ProxiMesh is a distributed spatial networking and coordination system for small embedded nodes. Glyph S3
(ESP32-S3) boards form an ESP-NOW mesh. UWB ranging gives each vehicle its own position. A zone coordinator node
lets a small 4WD demonstration car and a separate, independently built UGV take turns through a shared zone,
and the permission to move lapses on its own when the coordinator goes quiet. The vehicles compute their own
positions; a laptop dashboard only watches.

![The demonstration car: 4WD printed chassis, car controller board and BU03 UWB mast](hardware/cad/demo-car/out/preview-assembly-front-left.png)

## What it does

- **Multi-hop ESP-NOW mesh.** A portable C99 library (`core/net`) handles duplicate suppression, flooding,
  unicast routing and end-to-end acknowledged commands. Every node stays on one fixed Wi-Fi channel, so the UGV's
  own Wi-Fi and the mesh can share its radio.
- **Zone coordination with leases.** A coordinator node grants a time-limited lease on the shared zone. The car
  stops at the zone's stop line unless it holds the lease. A lease that is not renewed expires, so a silent
  coordinator stops granting motion instead of leaving it granted.
- **Positions on the vehicles, not on a server.** The UGV ranges a Qorvo DWM3001CDK tag to three Qorvo anchors and
  solves its 2-D position on its Jetson. The car ranges an Ai-Thinker BU03-Kit to one lane reference and fuses
  that range with its wheel encoders along a fixed taped route (ROUTE_1D). Anchors are calibrated in place, not
  surveyed.
- **Mixed vehicles on one mesh.** The UGV ([SanchakGarg/UGV](https://github.com/SanchakGarg/UGV)) keeps its own
  firmware and motor control. It joins through its Jetson's teleop link, and the only thing on the UGV that acts
  on the mesh is a hold in its own firmware.
- **An observer, not a controller.** The dashboard (FastAPI with plain HTML and JS) shows nodes, positions and
  zone state from a bridge node, records every event to JSONL, and can stream to [Rerun](https://rerun.io).
- **Hardware made in the lab.** Three single-sided boards are generated from Python into KiCad and laser-etched
  in-house. The car chassis, the UWB anchor boxes and stands, and the node box are parametric build123d models
  with interference checks.

## Architecture

```mermaid
flowchart LR
  subgraph UGV["UGV (separate repository)"]
    QT[Qorvo tag] -->|USB| J["Jetson: proximesh_ros<br/>2-D solve"]
    J -->|USB, teleop relay| UG[UGV Glyph]
  end
  subgraph CAR[Demo car]
    BU[BU03-Kit] -->|UART| CG["Car Glyph<br/>ROUTE_1D + encoders"]
  end
  AN[Qorvo anchors A1-A3] -. UWB .- QT
  LR[BU03 lane reference] -. UWB .- BU
  UG <-->|ESP-NOW, channel 1| MESH((Relay nodes))
  CG <-->|ESP-NOW| MESH
  MESH <--> CO[Zone coordinator]
  MESH --> BR[Bridge node] -->|USB| DB[Dashboard, observer only]
```

- **Nodes** are Glyph S3 boards running ESP-IDF v6.1.1 firmware from [`apps/`](apps/): mesh relay and bridge
  ([`apps/node`](apps/node/)), zone coordinator ([`apps/coordinator`](apps/coordinator/)) and the car controller
  ([`apps/car`](apps/car/)).
- **Portable logic** lives in host-tested C99 libraries: the mesh ([`core/net`](core/net/)), zone coordination and
  the vehicle client ([`core/coord`](core/coord/)), and positioning and calibration ([`core/loc`](core/loc/)). The
  wire codec has a C99 and a Python form with shared test vectors ([`protocol/`](protocol/)).
- **UWB boards run stock vendor firmware.** Their output is parsed on the receiving side
  ([`host/uwb`](host/uwb/), [`platform/ros2/proximesh_ros`](platform/ros2/proximesh_ros/)); the Qorvo and BU03
  boards do not range to each other.
- **The UGV link** is [`platform/ros2/proximesh_ros`](platform/ros2/proximesh_ros/). It parses the tag, solves the
  position through `core/loc`, hands it to the UGV's Glyph for the mesh, and publishes ROS 2 topics. It publishes
  estimates and constraints only, never motion commands.

## Hardware

### Demo car

| Rear right | Deck removed |
|:---:|:---:|
| ![Demo car, rear right](hardware/cad/demo-car/out/preview-assembly-rear-right.png) | ![Demo car with the deck removed](hardware/cad/demo-car/out/preview-chassis-open.png) |

- Printed 4WD skid-steer chassis: four 12 V 120 rpm N20 encoder motors, a 3S 2600 mAh pack, main and motor-kill
  switches, and a BU03 mast with the antenna 160 mm above the floor.
- Every dimension is in one `params.py`; `build_all.py` writes the STEP and STL files, runs the interference
  checks and renders the previews.
- Adapted from gokux's 4x4 rover under CC BY-NC-SA 4.0.
- [Car README](hardware/cad/demo-car/README.md) (parts, print settings, assembly steps).

### Car controller board (rev A)

| Component side | Copper side |
|:---:|:---:|
| ![Car controller, component side](hardware/pcb/car-controller/docs/car-controller-top.png) | ![Car controller, copper side](hardware/pcb/car-controller/docs/car-controller-bottom.png) |

- 100 x 70 mm, single-sided FR4, every part on top and all copper on the back.
- A Glyph S3 on sockets, two DRV8833 modules (one per side), three MP1584 bucks (5 V logic and a 10 V motor rail
  per side), battery and kill-switch sensing, four encoder headers, an ARM button, a status LED and a BU03 UART
  port.
- [Board README](hardware/pcb/car-controller/README.md) · [netlist](hardware/pcb/car-controller/netlist.md) ·
  [laser files](hardware/pcb/car-controller/fab/) · [STEP](hardware/pcb/car-controller/docs/car-controller.step)

### Node carrier (rev B) and keys board

| Carrier, component side | Carrier, copper side | Keys board |
|:---:|:---:|:---:|
| ![Node carrier, component side](hardware/pcb/node-carrier/docs/node-carrier-top.png) | ![Node carrier, copper side](hardware/pcb/node-carrier/docs/node-carrier-bottom.png) | ![Node keys board](hardware/pcb/node-keys/docs/node-keys-top.png) |

- The carrier (46 x 66 mm) holds a Glyph S3 upright on sockets, the 2.8 in touch TFT lead, the keys lead, the
  HW-465A UPS input and an optional UART port for a UWB kit.
- The keys board puts four keys on one ADC line through a resistor ladder, plus the status LED, so it needs only
  four wires to the carrier.
- [Carrier README](hardware/pcb/node-carrier/README.md) · [pin map](hardware/pcb/node-carrier/PINS.md) ·
  [keys README](hardware/pcb/node-keys/README.md) · [board generator](hardware/pcb/tools/README.md)

### UWB anchor boxes and node box

| Anchor on its stand | Qorvo kit box | Node box |
|:---:|:---:|:---:|
| ![Anchor box on a printed stand](hardware/cad/uwb-mounts/out/preview/anchor_A1_assembly.png) | ![Qorvo kit box, open](hardware/cad/uwb-mounts/out/preview/kit_box_dwm_open.png) | ![Closed node box](hardware/cad/node-box/out/preview/assembly.png) |

- Each UWB box holds one board and an HW-465A UPS on a single 18650, with a power switch in the UPS output and an
  RF keep-out around the antenna. The anchors sit 500 mm up and the BU03 lane reference at 160 mm.
- The node box holds a carrier, the touch TFT and the keys board, under a lid with an engraved role label.
- [UWB mounts README](hardware/cad/uwb-mounts/README.md) · [node box README](hardware/cad/node-box/README.md)

## Repository layout

| Path | Content |
|---|---|
| [`apps/node/`](apps/node/) | Mesh node firmware: relay and bridge roles, USB CLI, NVS settings |
| [`apps/coordinator/`](apps/coordinator/) | Zone coordinator firmware |
| [`apps/car/`](apps/car/) | Car controller firmware: motor safety, zone client, BU03 reader, own route position, lane reference calibration |
| [`apps/display-check/`](apps/display-check/) | Bench check for the touch TFT and the keys board |
| [`apps/common/`](apps/common/) | Demonstration registration shared by the apps: node IDs, zone, route lines |
| [`core/`](core/) | Portable C99 libraries: `net` (mesh), `coord` (zone coordination), `loc` (positioning and calibration) |
| [`protocol/`](protocol/) | Wire codec in C99 and Python, with shared test vectors |
| [`platform/esp-idf/`](platform/esp-idf/) | ESP-IDF components: `pm_wire`, `pm_net`, `pm_espnow` |
| [`platform/arduino-bridge/`](platform/arduino-bridge/) | Arduino-ESP32 leaf client for existing firmware |
| [`platform/ros2/proximesh_ros/`](platform/ros2/proximesh_ros/) | UGV position on its Jetson: tag parsing, 2-D solve, anchor calibration, ROS 2 topics |
| [`dashboard/`](dashboard/) | Observer dashboard: serial or mock input, JSONL recorder, optional Rerun |
| [`host/`](host/) | UWB parsers and BU03 setup (`host/uwb/`), and the legacy v0.4 GUI and CLI |
| [`hardware/pcb/`](hardware/pcb/) | Car controller, node carrier and keys boards, and the generator that builds them |
| [`hardware/cad/`](hardware/cad/) | Demo car, UWB anchor boxes and stands, node box (build123d) |
| [`firmware/ProxiMesh/`](firmware/ProxiMesh/) | Legacy v0.4 Arduino prototype, preserved |
| [`docs/engineering/`](docs/engineering/) | Specification, engineering context and the frozen master plan (`plan/`) |

The full map, with ownership rules, is [docs/engineering/REPOSITORY-MAP.md](docs/engineering/REPOSITORY-MAP.md).

## Getting started

Portable C code on the host (CMake 3.16+ and a C99 compiler). This covers `protocol`, `core/net` and
`core/coord`; `core/loc` and `apps/car/tests` build on their own (see their READMEs).

```sh
cmake --preset host
cmake --build --preset host
ctest --preset host
```

Firmware (ESP-IDF v6.1.1, target `esp32s3`), from the repository root:

```sh
idf.py -C apps/node build
idf.py -C apps/coordinator build
idf.py -C apps/car build
```

Dashboard (Python 3.10+), with a mock mesh or a bridge node on a serial port:

```sh
cd dashboard
pip install -r requirements.txt
python -m proximesh_dashboard --mock          # or --serial <bridge port>
python -m pytest tests
```

Hardware: each board is regenerated with KiCad's bundled Python
(`<KiCad>/bin/python hardware/pcb/<board>/build.py`), and each CAD folder with `python build_all.py` in an
environment with build123d. `host/uwb` and `protocol/python` use the standard library only; their READMEs give
the test commands.

## Where to read next

- [START-HERE.md](START-HERE.md) and [AGENTS.md](AGENTS.md): how the repository is run and what needs approval.
- [docs/engineering/SPECIFICATION.md](docs/engineering/SPECIFICATION.md) and
  [ARCHITECTURE.md](docs/engineering/ARCHITECTURE.md): requirements and system design.
- [docs/engineering/plan/](docs/engineering/plan/): the master plan, interface contracts and decisions.
- Bench procedures: [nodes](apps/node/BENCH-CHECKLIST.md), [car](apps/car/BENCH-CHECKLIST.md),
  [UWB](host/uwb/BENCH-CHECKLIST.md).
- UGV integration: [proximesh_ros](platform/ros2/proximesh_ros/README.md) and its
  [teleop relay notes](platform/ros2/proximesh_ros/integration/TELEOP-INTEGRATION.md).
- The original two-node prototype: [firmware/ProxiMesh/README.md](firmware/ProxiMesh/README.md).

## Status

Course demonstration build. The portable libraries and the car's control logic are host-tested. The boards and
printed parts are designed and pass DRC and the CAD interference checks, and are being built for the
demonstration. Each component README records what has been checked on the bench and what has not; nothing here is
a performance claim. The car runs with its wheels off the ground until floor motion is authorised.

## Licence

No licence has been chosen yet; all rights are reserved until one is added. The demo car chassis is adapted from
gokux's 4x4 rover and stays under CC BY-NC-SA 4.0 (see
[hardware/cad/demo-car/LICENSE.md](hardware/cad/demo-car/LICENSE.md)).
