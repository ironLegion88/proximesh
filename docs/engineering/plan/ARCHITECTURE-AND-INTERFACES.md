# Architecture and interfaces

Status: **CANDIDATE — PROPOSED, NOT APPROVED.** Binding requirements are those in [SPECIFICATION.md](../SPECIFICATION.md); this document proposes the structure that satisfies them. Every contract linked here is PROPOSED until its defining task is reviewed and merged. Diagram sources are editable Mermaid files in [diagrams/](diagrams/).

## 1. Planes

| Plane | Responsibility | Runs on | Owner | Must never |
|---|---|---|---|---|
| UWB ranging | Two-way ranging, scheduling, module-clock timestamps, calibration constants | Qorvo nRF52833 / BU03 STM32F103 | WS03 | Depend on ESP-NOW timing at run time |
| Mesh networking | Discovery, neighbour state, flooding with duplicate suppression, reverse-path unicast with ACK, transmit classes, age accounting | Glyph ESP32-S3 (pm_core + ESP-NOW), Linux (pm_core + bridge) | WS04, WS02 | Refresh age on retransmission; grow queues without bound |
| Spatial estimation | Registration, solver, tracker, validity, ROUTE_1D/HALFPLANE fallbacks | Mobile's host (car spatial Glyph, UGV Jetson) | WS05 | Mark a 2-D estimate VALID with fewer than three fresh independent ranges (the labelled route-constrained mode ROUTE_1D has its own VALID criteria, [IF-SPATIAL](interfaces/IF-SPATIAL.md) §4.5); run in the laptop |
| Coordination and applications | Zone leases, safety kernel, confirmed clearance, car client watchdog, proximity policy, gated messaging | Coordinator Glyph, car controller, Linux runtime | WS06, WS10 | Grant without a live coordinator epoch; clear uncertain occupancy automatically |
| External integration | Linux runtime, local API, Python SDK, bridge, ROS 2 adapter | Jetson / Linux host, UGV controller (gated) | WS09 | Publish motion commands (`/cmd_vel`); change UGV behaviour without approval |
| Observation | Gateway export, dashboard, recorder, replay, evidence, simulations | Laptop, gateway Glyph (non-critical) | WS11, WS12 | Feed time, configuration or estimates back into the other planes |

Diagram source: [system-context.mmd](diagrams/system-context.mmd).

## 2. Node roles and images

| Role | Hardware (preferred allocation) | Image | Notes |
|---|---|---|---|
| Reference host R1–R4 | G01–G04 + Q1, Q2, B1, B2 | Node application, role `reference` | Holds registration; R1 is the UWB timing master when the custom scheduler is deployed |
| Relay | G08, G09 (G07 also relays) | Node application, role `relay` | G08 also acts as gateway |
| Coordinator host | G07 | Node application, role `coordinator` | Embedded coordinator (CRD-06); heartbeat 150 ms carrying the car's `run_enable` |
| Car spatial node | G05 + Q4 | Node application, role `car-spatial` | Runs the estimator for the car; publishes POSE + RANGE_SET |
| Car controller | G06 | Car controller image (VEH-10) | PWM, encoders, stop line, arming, watchdog; separate from the spatial node |
| Gateway | G08 | Node application, role `gateway` | Exports events to the dashboard over the host link; non-critical by design |
| UGV participant | UGV controller (gated) or G10 dedicated bridge; Jetson + Q3 | `pmbridge` in UGV firmware, or bridge image; `proximeshd` | Qorvo ranges reach the Jetson directly over USB |
| Spare / observer | G11 (and G10 when not bridging) | Sniffer or GPIO timing observer | Evaluation only |

SYS-05 binds board serials, MACs and node IDs (Q34) to these roles and re-freezes the allocation after G05.

## 3. Deployments

- **Preferred (positive G05):** four references (two Qorvo, two BU03) at the corners of a 4×4 m arena, two mobiles (car Q4, UGV Q3) with beacon-synchronised TDMA windows. Source: [deployment-preferred.mmd](diagrams/deployment-preferred.mmd).
- **Fallback F1 (ED-20):** three Qorvo references (Q1, Q2 and Q4, which moves from car mobile to reference because the car uses the BU03 pair; its calibration ID follows the board) in stock one-to-many mode tracking one mobile in 2-D (UGV Q3, as in every deployment, or a surrogate cart); BU03 pair as a route-constrained 1-D system for the car, labelled ROUTE_1D: the reporting board (anchor 0, B2) rides on the car with the car spatial Glyph so ranges arrive where the estimate is computed (ED-11), and B1 sits on the lane extension as the route reference; encoder odometry completes the estimate. Source: [deployment-f1.mmd](diagrams/deployment-f1.mmd).
- **UGV options (ED-35):** shared UGV controller bridge after G17 and G18; dedicated bridge Glyph on the Jetson's USB; standalone node; Linux consumer on a laptop if the UGV is unavailable. Source: [ugv-integration.mmd](diagrams/ugv-integration.mmd).

## 4. Data flows

1. **Ranging → estimate.** The UWB module emits RANGE records (module-clock acquisition and output times, raw range, status) over UART/USB ([IF-UWB-HOST](interfaces/IF-UWB-HOST.md)). The mobile's host validates, applies calibration, estimates position and publishes POSE plus the raw RANGE_SET ([IF-SPATIAL](interfaces/IF-SPATIAL.md)).
2. **Estimate → mesh.** POSE and RANGE_SET travel as flooded state with duplicate suppression, hop limit and expiry; age accumulates per hop ([IF-WIRE](interfaces/IF-WIRE.md), [dataflow-age.mmd](diagrams/dataflow-age.mmd)).
3. **Coordination.** Mobiles request zones; the coordinator grants leases by reverse-path unicast with ACK; clearance needs release AND three fresh VALID poses outside the inflated zone (after a coordinator restart, every registered mobile confirmed outside; otherwise a logged operator clear), and every path to FREE emits CLEARANCE; the lease reserves the zone and authorises entry, while motion permission is a separate `run_enable` (expires 500 ms after the coordinator created it, refreshed by the 150 ms heartbeat), so on lease or permission expiry and on coordinator loss the car's local watchdog disables its motors within T_ctl + T_stop of the last heartbeat and brings it to a standstill within T_ctl + T_halt, wherever it is. Renewal and evacuation grants go only to the recorded holder (HolderPredicate, against a two-slot holder record persisted before each grant), and a late duplicate request never revives a released lease ([IF-COORDINATION](interfaces/IF-COORDINATION.md), [coordination-sequence.mmd](diagrams/coordination-sequence.mmd)).
4. **UGV.** `proximeshd` receives Qorvo ranges over USB and mesh traffic through the bridge (`pm.*` lines ≤448 B or COBS frames), runs the same core, and serves a local API and ROS 2 topics ([IF-UGV-LINUX-ROS](interfaces/IF-UGV-LINUX-ROS.md)). It publishes constraints and estimates, never motion commands.
5. **Observation.** The gateway exports events one way to the dashboard in the `proximesh.event/1` envelope; the recorder writes JSONL.gz with a raw serial tap and a run manifest ([IF-EVENT-EVIDENCE](interfaces/IF-EVENT-EVIDENCE.md)).

## 5. Time and clock domains

- Each UWB module has its own monotonic clock; the 40-bit DW time base wraps about every 17 s and is unwrapped on the module.
- Each Glyph and the Jetson have independent monotonic clocks. There is **no runtime dependency on global time synchronisation**: age is the sum of measured local intervals (module output delay, host processing, per-hop residence) with an explicit uncertainty bound (ED-09).
- A diagnostics-only time beacon and a GPIO timing observer provide ground truth for evaluation (G11); they are never inputs to decisions.
- Consumers use an observation only if `age + uncertainty ≤ expiry` (500 ms default, configurable, T-05); duplicates and retransmissions never reset age.

## 6. What a value means

The architecture keeps three kinds of spatial information distinct in every record, panel and claim:

| Kind | Example | Label |
|---|---|---|
| Measured distance | Range between two UWB antennas from DS-TWR or FiRa | `RANGE` with method and status |
| Derived position | Estimator output with covariance, validity and age | `POSE` with mode `MULTILAT_2D`, `ROUTE_1D` or `HALFPLANE_2D` |
| Inferred proximity | Gate decision from a policy (DIRECT range, DERIVED from two poses, or ZONE membership) | Policy decision with kind and reason |

Topology claims are similarly labelled PHYSICAL, RF_REDUCED, RSSI_FILTER or LINK_MASK (ED-08), and every dashboard panel carries a provenance class (ED-40).

## 7. Safety architecture

- **Car:** drivers default-off at boot, reset and brown-out; arming step; local permission watchdog; e-stop on the motor bus; fuse; stall detection; low speed in a guided lane; G15 before any motion and G16 authorisation.
- **Coordination:** invariants S1, S2a, S2b, S3–S6, S8 and S9 checked exhaustively (S7 by unit and property tests) on the same transition functions that run on the coordinator (ED-24); coordinator loss stops new grants (NFR-03); uncertain occupancy stays unresolved until confirmed clearance or explicit operator CLEAR.
- **UGV:** fail-closed constraint semantics (ED-23); ProxiMesh never publishes motion; the bridge is compiled out by default and enabled only after G18; no change to UGV Wi-Fi, GPIO, framework, partitions or motor control without approval; host software must not toggle DTR/RTS on the controller's USB port.
- **Batteries:** G02 inspection and quarantine; protected cells; one charger per cell; no 3S use without confirmed BMS and charger.

## 8. Resource budgets (proposed; verified at G09)

| Budget | Value |
|---|---|
| ESP-NOW RX callback | ≤20 µs p99 (copy + enqueue only) |
| Core event processing | ≤1 ms p99 |
| Forwarding residence | ≤10 ms p95 per hop |
| Free internal heap after 30 min saturation | ≥48 KB, largest block ≥16 KB, every stack high-water mark ≥512 B |
| Estimator | ≤1 ms CPU and ≤4 KB RAM per mobile-round on ESP32-S3 |
| UWB channel occupancy | ≈15% for 2 mobiles × 5 Hz × 15 ms windows (DERIVED) |
| ESP-NOW frame | ≤250 B including the 20-byte header v2 |
| UGV bridge line | ≤448 B payload per `pm.*` line (UGV line buffer 512 B) |

## 9. Interface index

| ID | Interface | Owner | Defining task | Document | Status |
|---|---|---|---|---|---|
| IF-01 | Frame header v2 and message registry | WS04 | NET-01 | [IF-WIRE](interfaces/IF-WIRE.md) | PROPOSED |
| IF-02 | Observation, position-estimate and registration records | WS05 | LOC-01 | [IF-SPATIAL](interfaces/IF-SPATIAL.md) | PROPOSED |
| IF-03 | Coordination messages, state machines, invariants, timing | WS06 | CRD-01 | [IF-COORDINATION](interfaces/IF-COORDINATION.md) | PROPOSED |
| IF-04 | UWB module-to-host contract (custom v1 + stock profiles) | WS03 | UWB-16 | [IF-UWB-HOST](interfaces/IF-UWB-HOST.md) | PROPOSED |
| IF-05 | Bridge protocol `pm.*` v1 | WS09 | BRG-01 | [IF-UGV-LINUX-ROS](interfaces/IF-UGV-LINUX-ROS.md) | PROPOSED |
| IF-06 | Linux runtime local API v1 and Python SDK | WS09 | LNX-07 | [IF-UGV-LINUX-ROS](interfaces/IF-UGV-LINUX-ROS.md) | PROPOSED |
| IF-07 | ROS 2 interface (`proximesh_msgs`, topics, frames, QoS) | WS09 | ROS-01 | [IF-UGV-LINUX-ROS](interfaces/IF-UGV-LINUX-ROS.md) | PROPOSED |
| IF-08 | Event envelope, provenance rules, command envelope | WS11 | DASH-01 | [IF-EVENT-EVIDENCE](interfaces/IF-EVENT-EVIDENCE.md) | PROPOSED |
| IF-09 | Run manifest, claim ledger, recording layout | WS12 | EVAL-02 | [IF-EVENT-EVIDENCE](interfaces/IF-EVENT-EVIDENCE.md) | PROPOSED |
| IF-10 | Node host-link protocol (gateway export, CLI) | WS02 | FW-10 | [IF-WIRE](interfaces/IF-WIRE.md) | PROPOSED |
| IF-11 | Vehicle interface (grants, expiry, stop, arming, telemetry) | WS10 | VEH-05 | [IF-COORDINATION](interfaces/IF-COORDINATION.md) | PROPOSED |
| IF-12 | Node pin budget, power tree, connector standard; car pins | WS07 | ELEC-08 | [IF-HARDWARE](interfaces/IF-HARDWARE.md) | PROPOSED |
| IF-13 | Core/platform adapter API (`pm_port`) and node queues | WS02 | FW-02 | [IF-WIRE](interfaces/IF-WIRE.md) | PROPOSED |

Before embedded integration, SYS-03 reviews the wire, spatial, coordination, envelope, UWB-host, bridge, evidence (IF-09) and vehicle-interface (IF-11) contracts together for units, clock domains, ID spaces, version fields and field sizes, and records an interface index with versions. The later contracts IF-06, IF-07, IF-10, IF-12 and IF-13 are checked against that index by their defining task's independent review. Contracts may move to a top-level location (for example `docs/engineering/interfaces/` or `protocol/`) when their defining task lands; REPOSITORY-MAP is updated in that PR.

## 10. Diagrams

| Source | Shows |
|---|---|
| [system-context.mmd](diagrams/system-context.mmd) | Planes, boards and interface IDs |
| [deployment-preferred.mmd](diagrams/deployment-preferred.mmd) | Mixed four-reference, two-mobile deployment |
| [deployment-f1.mmd](diagrams/deployment-f1.mmd) | ED-20 fallback F1 |
| [ugv-integration.mmd](diagrams/ugv-integration.mmd) | UGV bridge options |
| [dataflow-age.mmd](diagrams/dataflow-age.mmd) | Age accumulation across module, host and hops |
| [coordination-sequence.mmd](diagrams/coordination-sequence.mmd) | Lease, clearance and coordinator loss |
| [node-firmware.mmd](diagrams/node-firmware.mmd) | Node task and queue structure |
| [milestone-flow.mmd](diagrams/milestone-flow.mmd) | Milestones and gates (generated) |
| [critical-chains.mmd](diagrams/critical-chains.mmd) | Critical spine and near-critical chains (generated) |
