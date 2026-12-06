# Demonstrations, dashboard and simulation

Current engineering context derived from the reviewed archive, 2026-12-06. Baseline `e768de90d778c6c234ebf7894ed15da9180b4a33`. Source IDs in PROVENANCE.md. Existing implementation facts refer to that baseline, not future code.

## Physical feasibility and fallback register
Lab or open lawn candidates; no survey. Original smart intersection/warehouse idea: surveyed anchors, one UGV and one simple fixed-route car, shared zone and wait/proceed, dashboard shows position quality and permissions. Lab multipath/obstacles, open lawn mobility/portable power; actual area, heights, mounting, RF coverage and ground truth open. With two Qorvo + two BU03 references and two Qorvo mobiles, mixed interoperability critical. Range alone is circle in 2D; two generally ambiguous intersections; three non-collinear fresh independent ranges with known heights needed for ordinary unconstrained 2D. Four can add robustness; bad geometry, height uncertainty, antenna offsets, NLOS and age degrade estimates. Forty usable range observations/s if four references × 2 mobiles × 5 Hz; 30 if three each. Derived demand only; transaction/retry cost, scheduling and real capacity unknown. Pairwise ranging not absolute position.

| Scenario | Prerequisites and evidence |
|---|---|
| Discovery, live direct BU03 range | Existing historical prototype; verify physical configurations |
| Gated direct message or file | Valid source time/quality and gate; file conditional resource budget |
| Multi-hop messages/telemetry/commands | General IDs, routing/forwarding, hop limits, duplicates, expiry, ACK where needed; demonstrate actual forwarding distinct from direct reachable path |
| Relay failure and alternate path | Alternative reachable route, bounded failure detection, explicit unavailable state |
| Single mobile tracking | 3 Qorvo references + 1 Qorvo mobile fallback; independent BU03 pair available |
| Dual tracking | Mixed hardware compatibility, geometry, concurrency, observed rate; no guaranteed success |
| Zone service | Trusted fresh state, intentions, confirmed clearance, expiry; coordinator loss inhibits grants, local watchdog |
| UGV integration | Native runtime/bridge validated or fallback; external dependency |
| Sensor telemetry | Available sensors, valid data schema/time, actual values only |
| Recorded replay | Versioned trace with original conditions, explicitly not live |
| Simulation | Clearly labeled assumptions and results, not physical scalability claim |

Six mixed UWB nodes + up to 3 comm-only relays candidate. If mixed interoperability fails use three Qorvo anchors/one mobile + separate BU03 gate demonstration; two anchors plus two mobiles cannot uniquely establish unconstrained absolute 2D independently. Can demonstrate verified subsystems separately and replay/simulate non-live scenarios; do not imply integration or dual tracking succeeded. Proximity-gated multi-hop semantics unresolved: end-to-end distance, each hop, zones/context or other policy. Maintain independent physical-vs-network-vs-policy graphs. No requirement for general file transfers to prove multi-hop.

## Unified laptop dashboard
Desired functions: node discovery/status, topology paths and forwarding events, spatial frame/tracks, raw range and quality/age, sensor/power/diagnostics, communication progress/gate decisions, coordination, orchestration and experiment monitoring, logs/replay, interactive application simulations, presentation mode. Professional coherent visual identity, clear data provenance on every panel: LIVE_HARDWARE, DERIVED (from identified source), RECORDED, SIMULATED/ILLUSTRATIVE. Missing or stale distinct. Do not visually conflate mock data with live. Laptop can coordinate demonstrations/configuration, but not central dependency of underlying embedded operation. Existing v0.4 Tkinter is precursor, no final dashboard stack selected.

S10 FleetMesh presentation snapshot SHA identified in source manifest; no exact full-tree commit, README demo reference `8e274bd` not whole-tree proof. Prior source audit: `demo/server.py` event ingestion/WebSockets/control, `demo/common.py` telemetry, `demo/record.py` recordings, `demo/mock.py`, `demo/SCHEMA.md`, `demo/static/index.html`, `sim/fleetmesh_sim/engine.py` seeded event model, `sim-view/app.js` playback and embedding, `deck/`, `STYLE.md`, `tokens.css`. Reuse separation of runtime, event backend, recorder, simulation/model, rendering, design tokens and presentation embedding, not inference-specific schemas. FleetMesh demo requester not identical to evaluated runtime. UGV `firmware/web/app.js` transport abstraction WebSocket/Web Serial, reconnect, telemetry; mock rover supports UI dev. No copied code or assumed compatibility. No reference dashboards executed in audit.

## Simulation context
Three purposes: illustrative application visualization (not evidence); engineering model evaluation with explicit assumptions, seed, workload and failure model; experimentally calibrated model with independent physical validation and documented limits. Desired mobile/stationary dynamic network, range and position, communication topology, intermittent nodes, multiple concurrent transfers/workloads, policies, multi-hop and failure. Historical application ideas S06: AirDrop-like data, self-organizing sensor network, greenhouse environmental monitoring, emergency propagation, collaborative robots, navigation-assistance beacons, smart warehouse/intersection, infrastructure-free messaging. Retain as scenario catalog, not eight mandatory apps. No selected simulation framework, parameters, topology/experiment matrix. Separate physical measurements, model outputs, inferred positions and illustrations. Simulated scale does not demonstrate hardware scalability. Reuse portable algorithms only if behavior/assumptions match validated core.
