# ProxiMesh talk: structure

A 15-minute talk followed by 5 minutes of questions. It tells the project as one argument: can a handful of ESP32-S3 boards, with no laptop, router or server in the loop, let two very different vehicles share one stretch of floor? Timings are the `budget` fields in `deck/slides.json` and add to exactly 15:00. Every slide carries provenance LEDs. Slides 8 to 11 use the PCB scheme; every other slide uses the datasheet scheme (`STYLE.md`).

| # | Slide | Point | LEDs | Time |
| --- | --- | --- | --- | --- |
| 1 | ProxiMesh | The question, and the four things the system does | HOST-TESTED, DESIGNED | 0:30 |
| 2 | The problem | Mixed vehicles from different builders on one floor; a central server is a single point of failure; no GPS indoors | ILLUSTRATIVE | 0:50 |
| 3 | From v0.4 to now | Two nodes and a firmware-enforced 2 m UWB gate, grown into a mesh with positions and coordination | ILLUSTRATIVE | 0:45 |
| 4 | System architecture | Five planes: UWB ranging, mesh, positions on the vehicles, coordination, observer; two UWB families, one shared frame; the fixed-node ring runs on the boards with allowed-link lists; a timing capture of the STOP drawn to the spec | DESIGNED, HOST-TESTED | 1:00 |
| 5 | The mesh | Duplicate suppression, flooding, unicast routing, acknowledged commands, one fixed channel; pm_net 141 checks, 0 failed; the same library runs the fixed-node ring on the boards | HOST-TESTED, DESIGNED | 0:55 |
| 6 | Positions on the vehicles | UGV 2-D from three Qorvo anchors on its Jetson; car range plus encoders along a route; calibrated in place; BU03 bench capture of 174 frames | DESIGNED, HOST-TESTED, RECORDED | 1:00 |
| 7 | Leases, not locks | Simulation viewer, crossroads: no lease, the car stops at the line; a lapsed lease never frees the zone | SIMULATED | 1:30 |
| 8 | Made in the lab | Three boards generated into KiCad with gerbers and laser files (DRC 0 violations), all etched and being assembled; printed parts (interference checks pass). Opens the hardware section in the PCB scheme | DESIGNED | 0:50 |
| 9 | Demo car (optional) | The car exploded, with callouts: controller board, Glyph S3 (its BOOT button arms the car), DRV8833 drivers, MP1584 bucks, kill switch, BU03 on the mast, battery, N20 motors; the lattice cover is optional and not fitted for the demo | DESIGNED | 0:00 |
| 10 | Car controller PCB (optional) | Rev A board render with callouts: Glyph on sockets, two drivers, 5 V and two 10 V rails, kill switch on the motor rails, BU03 port, encoder headers | DESIGNED | 0:00 |
| 11 | Anchors and nodes (optional) | Anchor, lane-reference and node boxes open without stands: DWM3001CDK, BU03-Kit, Glyph on its carrier, each on one 18650 with a UPS board | DESIGNED | 0:00 |
| 12 | Live demo | On the table: coordinator and three anchors on batteries, the UGV's tag carried by hand, the car controller stepped along its lane; clear pass, contested pass, coordinator switched off | LIVE, RECORDED | 4:00 |
| 13 | Applications | Scenario tabs in the viewer: crossroads, warehouse, mesh failure, emergency, proximity share | SIMULATED | 1:10 |
| 14 | What we checked | 7,101 host checks, 0 failures at a510a56; DRC 0; CAD interference none; bench checks, including the emergency stop end to end from a node's BOOT button; calibrators on synthetic captures | HOST-TESTED, DESIGNED, RECORDED | 1:10 |
| 15 | Future work | The one slide for what is not done: finish assembling the etched boards, boxes, stands and car, car wheels-down, tag on the UGV, calibration at marked points; then cross-vendor ranging, evaluation, gateway Glyph, mesh commands to vehicles | PLANNED | 0:40 |
| 16 | Questions | Three numbers: 7,101 checks, 0 DRC violations, 2 vehicles on one zone | HOST-TESTED, DESIGNED | 0:25 |
| 17 | Thank you | | DESIGNED | 0:15 |

Slides 9 to 11 are optional hardware sheets with a 0:00 budget, so the talk still adds to 15:00: show them only when ahead, or skip them with the slide number and Enter. If the talk runs late, skip slides 9 to 11 first, then drop slide 13 (applications), then trim the live demo to the stop-line beat.

Slides 7, 12 and 13 embed live pages (the simulation viewer and the dashboard). Each shows a fallback panel with Retry when the page is not running, and a captured image in the PDF.
