# Current engineering specification — candidate for onboarding acceptance

Derived from the submitted final specification S02 and approved subsequent amendments S05/S12/S18; independent review S19. This is the proposed single active requirements authority after maintainer acceptance, not a replacement for submitted historical files. Exact historical scope wording/tags below are unchanged. Proposed tags do not establish new approved priorities. Configuration B desired; prioritize working evaluated course outcome. A/B/C cumulative; P0 critical, P1 high-priority, P2 desirable, P3 research/stretch.

## Problem and objectives
Fleet coordination requires fresh, geometrically useful spatial observations despite mobility, obstructed radio paths, packet loss and constrained resources. ProxiMesh maps physical measurements to distributed communication and coordination decisions. Establish direct mixed-hardware ranging, local frame tracking, autonomous forwarding and explicit failures, shared-zone coordination and a documented external API; measure accuracy, age, delivery, timing, energy and resource use. Operate independently of campus Wi-Fi, internet, external routers/servers and the laptop. Core embedded functions remain demonstrable without UGV integration.

## Baseline and common hardware
Six UWB boards (four Qorvo DWM3001CDK, two BU03-Kit); target nine communication nodes using up to three ESP32-only participants. One UGV and one fixed-route car. Candidate four references (two each vendor), two Qorvo mobiles; fallback three Qorvo references/one Qorvo mobile and independent BU03 pair. No permanent allocation before compatibility and geometry tests. Standalone node: Glyph ESP32-S3, UWB where applicable, graphical display, two buttons, protected rechargeable power/USB-C charging, battery monitoring, status, configuration and bounded diagnostic storage. Common mounts/connectors where feasible; configurable roles respect actual capabilities and surveyed reference registration. External UGV native runtime/bridge is a distinct deployment variant. Optional bulk storage/files do not define core. Legacy file transfer remains preserved. See HARDWARE and UGV-INTEGRATION.

## Functional requirements (S02 IDs retained; current interpretation)
| ID | Requirement |
|---|---|
| FR-01 | Unique identity, peer discovery, configurable reference/mobile/relay/coordinator roles. |
| FR-02 | Direct Qorvo–BU03 TWR with compatible PHY, packets and timing; verify role reversal, repeatability and calibration before expansion. |
| FR-03 | Store surveyed reference coordinates and antenna heights; invalidate registration on movement until updated. |
| FR-04 | Estimate two mobile positions from sufficient fresh geometrically suitable ranges, accounting for known antenna heights in initial 2D model. |
| FR-05 | Retain raw ranges; reject malformed/implausible observations; report valid/degraded/lost tracking; cached values must not refresh acquisition age. |
| FR-06 | Maintain local peer availability, available distances, age and communication quality; missing observations explicit. |
| FR-07 | Multi-hop forwarding, sequence identifiers, duplicate suppression, hop limits, expiry and bounded queues. |
| FR-08 | Exchange identity, position, quality, timestamps, route intentions and health; coordination commands include identifiers, expiry, ACK. |
| FR-09 | Designated embedded coordinator manages crossing/passage from state/intentions; conflicting new permission requires confirmed clearance. |
| FR-10 | Fixed-route car obeys wait/proceed; local watchdog stops when required permission/control messages expire. |
| FR-11 | Document raw ranges, timing, estimates, quality and coordination constraints for UGV navigation; native Linux runtime and bridge preferred conditional option. |
| FR-12 | Screens expose identity, role, power, peers, positioning health; laptop/tablet shows tracks, network and decisions through existing node. |
| FR-13 | Record sensing, timing, forwarding, power and coordination for export/analysis; bounded local plus host recording candidate. |

## Non-functional requirements and targets
Sensing, forwarding, estimation, display and coordination remain responsive through explicit scheduling and bounded memory. Expose queue drops, processing delay, missed updates and health. Recover lost relay where alternate path exists; degrade explicitly on insufficient ranges. Coordinator loss inhibits new permissions; uncertain occupancy unresolved until confirmed clearance. Automatic replacement extension. Operator disconnect does not interrupt tracking/coordination. Targets, not results: two simultaneous tracked mobiles (historical three); ≥5 Hz/mobile; unobstructed median error ≤0.25 m, p95 ≤0.50 m; observation age at consumer p95 ≤250 ms accounting for clock uncertainty; expiry initially 500 ms configurable; ≥30 minutes continuous battery operation. Coverage from useful ranges/geometry, not advertised maximum. Obstructed tests separately report error, availability and recovery. Freeze conditions and record shortfalls rather than adjusting targets after runs. Report/presentation/demo required; official rubric/deadline open. UGV remains responsible for SLAM, obstacle detection, trajectory and motor control. No claim of safety certification or novelty.

## Historical scope (49 entries, exact deliverable wording and tags)

| ID | Tag | Deliverable | Original classification |
|---|---|---|---|
| A01 | A · P0 | Six UWB-equipped nodes | Revised baseline |
| A02 | A · P0 | Mixed-vendor UWB interoperability | Core |
| A03 | A · P0 | Peer discovery and node configuration | Core |
| A04 | A · P0 | Reliable multi-hop mesh networking | Core |
| A05 | A · P0 | Multi-node ranging scheduler | Core |
| A06 | A · P0 | Position estimation and tracking quality | Core |
| A07 | A · P0 | Two tracked mobile platforms | Revised baseline |
| A08 | A · P0 | Shared-zone coordination | Core |
| A09 | A · P0 | Simple fixed-route demonstration car | Revised baseline |
| A10 | A · P0 | UGV raw-data and service API | Core |
| A11 | A · P0 | UGV live tracking and integration | External dependency |
| A12 | A · P1 | Perfboard integration | Fallback hardware |
| A13 | A · P1 | Monitoring dashboard | Core |
| A14 | A · P1 | Quantitative evaluation | Core |
| A15 | A · P1 | Nine-node communication mesh | Inventory dependent |
| A16 | A · P2 | Nine UWB-equipped nodes | Expansion |
| A17 | A · P2 | Three simultaneous mobile participants | Expansion |
| B01 | B · P1 | Universal custom carrier PCB |  |
| B02 | B · P1 | Variant-specific UWB adapters, if needed |  |
| B03 | B · P1 | Modular 3D-printed enclosures |  |
| B04 | B · P1 | Rechargeable self-contained nodes |  |
| B05 | B · P1 | Battery monitoring and protection |  |
| B06 | B · P1 | Standardized connectors and mounting |  |
| B07 | B · P1 | Physical smart-intersection arena |  |
| B08 | B · P1 | Custom demonstration vehicle chassis |  |
| B09 | B · P1 | Structured FreeRTOS firmware architecture |  |
| B10 | B · P1 | Hardware abstraction layer |  |
| B11 | B · P1 | Documented communication protocols |  |
| B12 | B · P1 | Versioned external API and client SDK |  |
| B13 | B · P1 | Repeatable fault-recovery demonstrations |  |
| B14 | B · P1 | Advanced monitoring and diagnostics |  |
| B15 | B · P1 | Hardware design and fabrication documentation |  |
| B16 | B · P1 | Assembly and deployment documentation |  |
| B17 | B · P2 | Additional lightweight applications |  |
| C01 | C · P2 | Locally computed k-nearest neighbours |  |
| C02 | C · P2 | Adaptive reference selection |  |
| C03 | C · P2 | Geometry-aware ranging selection |  |
| C04 | C · P3 | Adaptive ranging schedules |  |
| C05 | C · P3 | Spatially informed routing |  |
| C06 | C · P3 | Link-quality-aware forwarding |  |
| C07 | C · P3 | Energy-aware networking and operation |  |
| C08 | C · P3 | Comparative coordination strategies |  |
| C09 | C · P3 | Uncertainty-aware coordination |  |
| C10 | C · P3 | Automatic coordinator failover |  |
| C11 | C · P3 | Tighter UWB–SLAM fusion |  |
| C12 | C · P3 | All-UWB communication architecture |  |
| C13 | C · P3 | Consolidation onto UWB controllers |  |
| C14 | C · P3 | Extended experimental characterization |  |
| C15 | C · P3 | Research paper preparation |  |

Source: S05, lines 2260–2330. Original user acceptance precedes the revised table (lines 1796 onward).

## Subsequent amendments and candidate tags

| ID | Tag | Deliverable | Disposition |
|---|---|---|---|
| X01 | B · P2 | Vehicle interface PCB | conditional |
| X02 | A · P0 | Proximity-gated messaging / bounded payloads | core policy; exact tag synthesized |
| X03 | B · P1 | Unified demonstration dashboard and live topology / spatial visualizations | expanded monitoring |
| X04 | B · P1 | Demonstration orchestration | expanded monitoring |
| X05 | B · P2 | Recorded demonstration replay | expanded monitoring |
| X06 | B · P2 | Illustrative large-scale application simulations | approved workstream; proposed tag |
| X07 | C · P3 | Engineering and experimentally calibrated simulation | conditional on physical data for calibration |
| X08 | B · P2 | Direct / multi-hop file sharing | conditional, may be dropped for final |
| X09 | B · P2 | SD storage and extended autonomous logging | optional only if justified |
| X10 | C · P3 | Store-carry-forward | suggestion only |
| X11 | B · P1 | Portable ProxiMesh core and OS abstraction | approved direction, implementation unselected |
| X12 | B · P1 | Linux / ARM64 runtime and common Qorvo host protocol | approved direction, physical validation pending |
| X13 | B · P1 | Reusable ESP-NOW bridge and shared UGV controller integration | preferred conditional architecture; preserve UGV behavior |
| X14 | B · P1 | ROS 2 adapter and cross-platform protocol verification | preferred candidate interfaces, exact contracts open |
| X15 | C · P3 | Native Linux ESP-NOW and comparative heterogeneous evaluation | research only |

These are distinct from the original table; tag suggestions are not independently approved individual priorities. The shared-bridge direction and no-regression constraint are explicitly approved. General file sharing and storage are conditional; multi-hop remains core. Nine UWB nodes/three mobiles remain expansion, not the current baseline.


## Acceptance boundary
Scope register `registers/scope.json` is the machine-readable mirror of the table; update together under review. The FR requirements and constraints above govern active design. No final SDK, wire format, localization placement, routing algorithm, CAD dimensions, power wiring or simulation stack selected. Consult open questions before decisions. Detailed work breakdown and test procedures require a separately reviewed master plan.
