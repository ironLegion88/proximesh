# ProxiMesh talk: structure

A 15-minute talk followed by 5 minutes of questions. It tells the project as one argument: can a handful of ESP32-S3 boards, with no laptop, router or server in the loop, let two very different vehicles share one stretch of floor? Timings are the `budget` fields in `deck/slides.json` and add to exactly 15:00. Every slide carries a provenance stamp.

| # | Slide | Point | Stamps | Time |
| --- | --- | --- | --- | --- |
| 1 | ProxiMesh | The question, and the four things the system does | HOST-TESTED, DESIGNED | 0:30 |
| 2 | The problem | Mixed vehicles from different builders on one floor; a central server is a single point of failure; no GPS indoors | ILLUSTRATIVE | 0:50 |
| 3 | From v0.4 to now | Two nodes and a firmware-enforced 2 m UWB gate, grown into a mesh with positions and coordination | ILLUSTRATIVE | 0:45 |
| 4 | System architecture | Five planes: UWB ranging, mesh, positions on the vehicles, coordination, observer; two UWB families, one shared frame | DESIGNED, HOST-TESTED | 1:00 |
| 5 | The mesh | Duplicate suppression, flooding, unicast routing, acknowledged commands, one fixed channel; pm_net 141 checks, 0 failed | HOST-TESTED, DESIGNED | 0:55 |
| 6 | Positions on the vehicles | UGV 2-D from three Qorvo anchors on its Jetson; car range plus encoders along a route; calibrated in place; BU03 bench capture of 174 frames | DESIGNED, HOST-TESTED, RECORDED | 1:00 |
| 7 | Leases, not locks | Simulation viewer, crossroads: no lease, the car stops at the line; a lapsed lease never frees the zone | SIMULATED | 1:30 |
| 8 | Made in the lab | Three boards generated into KiCad with gerbers and laser files (DRC 0 violations) and printed parts (interference checks pass), as polaroids | DESIGNED | 0:50 |
| 9 | Live demo | On the table: coordinator and three anchors on batteries, the UGV's tag carried by hand, the car controller stepped along its lane; clear pass, contested pass, coordinator switched off | LIVE, RECORDED | 4:00 |
| 10 | Applications | Scenario tabs in the viewer: crossroads, warehouse, mesh failure, emergency, proximity share | SIMULATED | 1:10 |
| 11 | What we checked | 7,101 host checks, 0 failures at a510a56; DRC 0; CAD interference none; bench checks; calibrators on synthetic captures | HOST-TESTED, DESIGNED | 1:10 |
| 12 | Future work | The one slide for what is not done: etch and assemble, car wheels-down, tag on the UGV, calibration at marked points; then cross-vendor ranging, evaluation, gateway Glyph, mesh commands to vehicles | PLANNED | 0:40 |
| 13 | Questions | Three numbers: 7,101 checks, 0 DRC violations, 2 vehicles on one zone | HOST-TESTED, DESIGNED | 0:25 |
| 14 | Thank you | | ILLUSTRATIVE | 0:15 |

If the talk runs late, drop slide 10 (applications) first, then trim the live demo to the stop-line beat.

Slides 7, 9 and 10 embed live pages (the simulation viewer and the dashboard). Each shows a fallback panel with Retry when the page is not running, and a captured image in the PDF.
