# Demo-day runbook

Start order, tablet access and fallbacks for the live talk. Commands are run on the presenting laptop; `<...>` are
values from the day. Details of each tool are in `deck/README.md`, `sim-view/README.md` and `../dashboard/README.md`.

## The night before

The fonts, CAD renders and sprites the deck, the dashboard and the simulation viewer use are in the repository, so
there is nothing to fetch.

1. **Build photos.** Put them in `presentation/assets/photos/` (git-ignored): `car-controller.jpg`, `node-carrier.jpg`,
   `node-keys.jpg`, `demo-car.jpg`, `anchor.jpg`, `node-box.jpg`.
2. **PDF backup.** With the deck served (below):
   `msedge --headless --print-to-pdf=<backup folder>\proximesh-deck.pdf "http://localhost:8080/presentation/deck/index.html?print=1"`.
   Keep it outside the repository and on a USB stick. Scene slides show `assets/print/*.png` in print mode, so capture
   those first (see "Rehearsal" below).

## At the venue, in this order

### 1. Network

- Turn on the UGV hotspot (channel 1; the mesh stays on ESP-NOW channel 1 with or without it).
- Join it from the laptop and the tablet. Set the laptop's connection to **Private** (Settings > Network > Wi-Fi > the
  hotspot > Private network).
- Laptop address: `ipconfig`, the IPv4 address of the Wi-Fi adapter. Call it `<laptop IP>`.
- Allow the dashboard port, once, from an administrator PowerShell:

  ```powershell
  New-NetFirewallRule -DisplayName "ProxiMesh dashboard" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
  ```

  Remove it afterwards with `Remove-NetFirewallRule -DisplayName "ProxiMesh dashboard"`.

### 2. USB

- Plug in the bridge Glyph and, for calibration, the Qorvo tag. List the ports from the project venv:
  `python -m serial.tools.list_ports -v`. Note `<bridge port>` and `<tag port>`.
- The tag's port can be open by one program at a time: stop anything else holding it first.

### 3. Dashboard (laptop, serves the tablet too)

From `dashboard/`, in the project venv:

```
python -m proximesh_dashboard --serial <bridge port> --host 0.0.0.0 --pin <PIN> --tag-port <tag port> --record-dir <record folder> --arena venue.json
```

- `--host 0.0.0.0` lets the tablet connect; without it only the laptop can.
- Without `--pin` the bridge commands and both calibrators are off.
- Every session is recorded to a new JSONL file in `<record folder>`. Keep that folder outside the repository.
- Leave out `--arena venue.json` until the venue file exists (next section); the map then shows the placeholders.

### 4. Deck (laptop only)

From the repository root: `python presentation/deck/serve.py`, then open
http://localhost:8080/presentation/deck/ in Edge. F for fullscreen, S for the presenter window (notes, timer, pace).
The simulation viewer is served by the same server; it needs nothing else. Slides 9 to 11 (demo car, car controller
PCB, anchors and nodes) are optional, with no time in the plan: show them only when ahead, or type 12 and Enter on
slide 8 to go straight to the live demo.

### 5. Tablet

- Dashboard: `http://<laptop IP>:8000/`
- Calibrators: `http://<laptop IP>:8000/calibrate`
- Type the PIN on the tablet only when a command or calibrator needs it.

### 6. Check before the audience arrives

- Slide 12 shows the dashboard with **LINK OK**, and its provenance label is LIVE, not MOCK.
- Slides 7 and 13 play the simulations.
- The tablet shows the same live state as the laptop.
- The map shows every fixed node, none grey, with links between them, and the car and UGV with state VALID.
- A STOP from any node shows the red banner naming that node, and it clears when `run_enable` returns.

## Full demo: the car and the UGV

The demo car drives its lane and asks the coordinator for the zone; the UGV, driven by its operator, is tracked by
UWB on its own Jetson; the fixed nodes form a ring shown live on the map. The tabletop demo further down is the
fallback.

### Boards

| Board | Firmware | Node | Role | `links` | Power | Where |
|---|---|---:|---|---|---|---|
| Glyph `AC:98` | `apps/node`, bridge | 1 | dashboard bridge (B) | `2,3` | laptop USB | at the laptop |
| Glyph `AD:F0` | `apps/node`, relay | 2 | relay R1 | `1,7` | HW-465A | between the laptop and the zone |
| spare Glyph | `apps/node`, relay | 3 | relay R2 | `1,4` | HW-465A | on the other side of the room |
| spare Glyph | `apps/node`, relay, emergency button on | 4 | far node F | `3,7` | HW-465A | far corner, in view of the audience |
| Glyph `AD:D4` | `apps/coordinator` | 7 | zone coordinator C | `2,4,6,30` | HW-465A | beside the zone |
| Glyph `AC:90` | `apps/car` | 6 | demo car | `all` (default) | 3S pack | on the car |
| the UGV's Glyph | UGV firmware, `glyph_mesh_zone` | 30 | UGV | none (its own firmware) | UGV | on the UGV |
| Glyph `AC:B8` | UGV firmware, `glyph_mesh_zone_bench` | 30 | bench stand-in for the UGV | none | laptop USB | **off** whenever the UGV is on the mesh |
| DWM3001CDK A1, A2, A3 | stock, anchor roles saved | | UWB anchors | | HW-465A | tables of one height, around the area |
| DWM3001CDK tag | stock, tag role saved | | the UGV's position | | Jetson USB | on the UGV, antenna up, clear of metal |
| BU03-Kit, `Role:1` | stock | | the car's ranging board | | car 5 V | on the car's mast |
| BU03-Kit, `Role:0` | stock | | lane reference | | HW-465A | in line with the lane, past its end |

- Find a Glyph's port by its MAC: `python -m serial.tools.list_ports -v` (the MAC is the `SER=` value).
- Node app: `set node_id <n>`, `set role relay|bridge`, `reboot`; then `links <list>`, which applies at once and is
  saved. The coordinator takes `links` on its console too. The ring and the reasons for it are in
  [`apps/node/README.md`](../apps/node/README.md).
- Emergency button: `set estop on` on F (stored; off by default on every other node). `estop fire` on its console
  sends the same STOP as the button.
- The two BU03-Kits look alike: `AT+GETCFG` on the TTL port answers `Role:1` for the car's board.
- The bench stand-in and the UGV are both node 30: never power both on the mesh.

### Floor layout

- **Lane.** The car drives straight (it has no steering), so tape a straight lane: start mark (s = 0), request
  point, stop line, the 0.8 m zone square, exit line, end. These positions are compiled into the coordinator
  (`apps/coordinator/main/zone_config.h`) and the car (`apps/common/demo_registration.h`,
  `apps/car/main/car_config.h`): measure the room first, set them, then build and flash both. The stop line must be
  at least 0.69 m before the entry line (front length plus the largest position error, the X-02 check).
- **UGV path.** The UGV crosses the square at right angles to the lane, like a crossroads.
- **Anchors.** On three sides, so that the area is inside their triangle, each at least 1.5 m from the zone. Put
  each at the table edge, antenna up, about 20 cm clear of metal, with a clear view down to the floor. Measure each
  antenna's height and the tag's height on the UGV; the solver uses both.
- **Lane reference.** The `Role:0` BU03-Kit in line with the lane past its end, at a measured height.
- **Nodes.** B at the laptop, R1 and R2 on either side, C beside the zone, F in the far corner.

### Setup, in this order

1. Power the anchors, the lane reference, the nodes and the coordinator. Set the node IDs, roles and `links` (table
   above).
2. Start the dashboard with the tag on the laptop (section 3 above, with `--tag-port <tag port>` and
   `--arena venue.json`).
3. Anchors: `/calibrate`, Anchors (see [Venue geometry and calibration](#venue-geometry-and-calibration)). Save.
4. Fixed nodes: `/calibrate?tab=nodes`. Put the tag antenna on each node's antenna, Capture for 5 s, check the spread
   is at most 150 mm, Save ([`dashboard/README.md`](../dashboard/README.md)). Reload `/`: every node is placed, the
   ring and the hop counts are drawn.
5. Car lane reference: `/calibrate`, Car lane reference.
6. UGV: move the tag to the UGV's Jetson and copy the saved anchor configuration there. The UGV's operator starts
   `teleop_web.py --mesh-relay` (or `teleop.py --mesh-relay`); then start our runner as in "UGV on the Jetson" in
   [`platform/ros2/proximesh_ros/README.md`](../platform/ros2/proximesh_ros/README.md). Check `valid n=3 filter=ok`,
   `pos_fwd` rising and `status_age` under 1 s; the UGV moves on the map.
7. Switch the coordinator off and on with both position sources running: FREE after its 9 s boot grace
   (`UNCERTAIN`: hold its BOOT button for 2 s). Its status lines must end in `estop=0`: a stop latched at a
   rehearsal is stored and survives the restart, so clear it with `resume` (or BOOT held for 2 s).
8. Car on its start mark: arm it with a short press of its Glyph's BOOT button (or `arm` on its console; SW1 on
   the car controller is optional). Holding BOOT for 1.5 s disarms. Never hold BOOT while switching the car on: the
   Glyph then starts in download mode instead of the car firmware.

### Demo sequence

Each step is the live counterpart of a simulated scenario; the deck then plays the large simulation of the same
scenario.

1. **Map.** Every node at its surveyed place with its role, the ring and the hop counts; both vehicles live.
2. **Shared zone (crossroads).** The car runs its lane: request, GRANT, cross, release, CLEARANCE. Next pass, the
   UGV drives into the square first: INTRUSION, and the car waits at the stop line. The UGV leaves: GRANT within
   about a second.
3. **Mesh failure.** Switch relay R1 off (power). The coordinator's traffic reroutes through F and R2 in about 1 s
   (measured), and the dashboard's hop count for it goes from 2 to 3. R1 turns grey after 5 s. Switch R1 on: the
   route comes back and the hop count returns to 2.
4. **Emergency.** Press the far node's BOOT button: the STOP banner names node 4, and the car and the UGV stop
   within 0.5 s. Resume: hold the coordinator's BOOT button for 2 s (or `resume` on its console), then arm the
   car with a short press of its BOOT button (or `arm`).
5. **Coordinator lost.** With the car cruising, switch the coordinator off: the car stops as its `run_enable`
   lapses, and the UGV is held. Switch it on: boot grace, then FREE.
6. **Stuck in the zone (warehouse).** Only if it worked at the rehearsal. Cutting the car's motors does not make it
   stuck: a stopped car keeps renewing its lease (RENEW every 4 s) and the coordinator keeps granting. The car's
   position has to go away, so switch the whole car off (main switch) while it is inside the zone. Its lease runs
   out, the coordinator raises STUCK_IN_ZONE and keeps the zone reserved, and other requests are refused. The
   dashboard shows a CRIT alert "STUCK_IN_ZONE: node 6 lost inside the zone; zone stays reserved" in the alerts
   panel and the event log, with the zone card at UNCERTAIN, holder 6 and no lease time. Switching the car back on
   does not free the zone: a restarted car holds no lease (it keeps it in RAM only), so the coordinator answers its
   request with WAIT and the zone stays reserved. Carry the car past the exit line, then hold the coordinator's BOOT
   button for 2 s (operator clear): the zone goes FREE and the alert closes. There is no console command for it.
   A car whose position drops out and comes back without restarting is given an evacuation GRANT (GRANT_EVAC)
   instead.
7. **Proximity share.** Simulation only (ILLUSTRATIVE).

### Fallback ladder

| Level | What runs | Use it when |
|---|---|---|
| Full | the car drives itself; the UGV is tracked on its Jetson | everything works |
| Car and hand-held tag | the real car; the tag on the laptop stands in for the UGV through the bench Glyph (`proximesh_ros.bench --tag <tag port> --glyph <bench port>`), the UGV off | the UGV or its Jetson fails |
| Tabletop | the section below: the no-wheels car image, stepped by the injector | the car fails |
| Replay | the rehearsal recording | the mesh fails |

## Fallback: tabletop demo (bare boards)

For a room without the enclosures, the demo car or the UGV. Every board runs bare; the laptop stands in for the
UGV's Jetson (same solver package) and steps the car controller along its lane.

| Board | Role | Power |
|---|---|---|
| Glyph, `apps/coordinator` | coordinator, node 7 | HW-465A |
| Glyph, `apps/car` no-wheels image (`-DCAR_NO_WHEELS=1`), `uwb off` | car controller, node 6 | laptop USB |
| Glyph `AC:B8`, UGV firmware `glyph_mesh_zone_bench` | stands in for the UGV's mesh link, node 30 | laptop USB |
| Glyph, `apps/node`, role relay, node 1 | sends the car's progress (`pm_inject_pose.py`) | laptop USB |
| Glyph, `apps/node`, role bridge | dashboard bridge | laptop USB |
| DWM3001CDK anchors 1, 2, 3 | UWB anchors | HW-465A each |
| DWM3001CDK tag | the UGV, carried by hand | laptop USB |

- **Power leads:** HW-465A OUT+ through a 1N4740A to 1N4756A (band toward the board) to the board's 5 V, OUT- to
  GND. Glyph: VB (pin 10) and GND (pin 16). DWM3001CDK: J10 pin 2 (5 V) and pin 6 (GND). Measure about 4.1 V
  before connecting.
- **Drive light (optional):** an LED and 330 ohm from the car Glyph's A6 (nSLEEP, pin 5) to GND. It is lit while the
  car's motor drivers would be enabled.
- **Layout:** the coordinator's zone is x 2.6 to 3.4 m, y 1.1 to 1.9 m. Tape that 0.8 m square. Anchors 1 and 2 go
  3.2 m apart on a line 1.1 m in front of the square, centred on it (x 1.4 and 4.6, y 0); anchor 3 goes 3.0 m out
  from their midpoint (x 3.0, y 3.0). All anchors at one height. The anchor config (`ugv_uwb.json`) and the map
  (`--arena`) both carry these numbers: change both if the room needs other positions. The map draws the car's
  lane as an L ending through the zone; it is a drawing only.
- **Tag cable:** the tag must reach the middle of the square and a spot about 1 m outside it.

Start, each in its own terminal in the project venv (after the network steps below if the tablet is used):

```
cd dashboard
python -m proximesh_dashboard --serial <bridge port> --pin <PIN> --record-dir <record folder> --arena <venue.json>

cd platform/ros2/proximesh_ros
$env:PM_LOC_LIB = "<folder>\libpmloc.dll"
python -m proximesh_ros.bench --tag <tag port> --glyph <UGV Glyph port> --config <ugv_uwb.json>

python apps/node/tools/pm_inject_pose.py <injector port> --s 1.0
```

Then on the car console, `status` shows node 6, channel 1 and the BU03 reader off. Switch the coordinator off and
on with both position sources running: after its 9 s boot grace it shows FREE (`UNCERTAIN` means an estimate was
missing: hold its BOOT button for 2 s). Then arm the car: `arm`, or a short press of its BOOT button.

Before the sequence, type `uwb off` on the car's console and reset it (stored; the default is off). With `uwb on`
the no-wheels car publishes its own LOST position, which fights the injector. After the tabletop, on the real car
type `uwb on` and reset it again, so it is its own position source for the full demo.

The car's lane lines are at s = 3.0 m (stop line), 3.8 m (entry) and 4.6 m (exit), from `DEMO_ROUTE_STOP_MM`,
`DEMO_ROUTE_ENTRY_MM` and `DEMO_ROUTE_EXIT_MM` in `apps/common/demo_registration.h`.

Sequence (type the numbers into the injector):

1. **Live position:** walk with the tag; the UGV follows on the map.
2. **Clear pass:** `2.0` (approaching), `2.95` (at the stop line): the car requests and is granted. `4.2` (inside
   the zone), then `5.0` (past the exit): it crosses, exits and releases; the zone card shows GRANT, then CLEARANCE.
   `5.6` ends the pass.
3. **Contested pass:** `0.5` starts a new pass. Stand in the square with the tag, then `2.95`: INTRUSION, and the
   car waits at the line. Step out: GRANT within about a second. `4.2`, `5.0`, `5.6`.
4. **Coordinator off:** with the car cruising (`1.5`), switch the coordinator off. The car's run_enable lapses
   within 0.5 s. Switch it on: boot grace, then FREE.
5. **Emergency stop:** before the demo, type `set estop on` on one `apps/node` board (stored; the relay node 1
   works, before the injector takes its port). With the car cruising, press that board's BOOT button: the car
   logs `EMERGENCY STOP`, drops its drivers and disarms; the coordinator logs `ESTOP LATCH` and sends run_enable 0,
   which holds the UGV. To resume: hold the coordinator's BOOT button for 2 s (or type `resume` on its console),
   then arm the car (`arm`, or a short press of its BOOT button). The latch survives a coordinator restart; no
   message clears it.
6. **Stuck in the zone:** only if it worked at the rehearsal. `0.5`, `2.95`, then `4.2`: the car is granted and
   inside the zone. Unplug the car Glyph's USB lead (it renews nothing while off; `uwb off` is stored, so it comes
   back the same). Its lease runs out: the alerts panel shows STUCK_IN_ZONE for node 6 and the zone card stays
   UNCERTAIN with holder 6; a request from the UGV is refused. Plugging it back in does not free the zone: a
   restarted car holds no lease. Type `5.0` (past the exit), then hold the coordinator's BOOT button for 2 s
   (operator clear): the zone goes FREE. A car whose position pauses and returns without restarting is given an
   evacuation GRANT instead.

If the tag chain fails, stop `proximesh_ros.bench` and restart the injector with `--ugv 1.0,0.5` (then
`ugv <x>,<y>` moves the UGV); say that the UGV position is stepped. If more fails, use Replay (below).

## Venue geometry and calibration

1. Anchors in their final positions. On `/calibrate` (Anchors): Connect the tag, set the marked points (metres, zone
   frame, at least 4 not on one line), Capture each, Solve. The page shows the pass limits (RMS 0.15 m, spread
   0.2 m). Save, and copy the saved config to the UGV's Jetson.
2. Car lane reference: on `/calibrate` (Car lane reference), as described in `../dashboard/README.md`.
3. Map: copy `dashboard/arena.example.json` to `dashboard/venue.json` and fill it from the same numbers the nodes use
   (anchors from the saved calibration, zone from `zone_config.h`, stop/entry/exit from `demo_registration.h`, route
   from the taped line). Restart the dashboard with `--arena venue.json`. The file only changes the drawing.
4. Nodes: list every mesh node in `nodes` of `venue.json` (ID, label, role; the car is 6, the UGV 30, the coordinator 7)
   with `"x_mm": null, "y_mm": null`. Calibrate the anchors first (step 1), then on `/calibrate` (Nodes): Connect the
   tag, pick a node, put the tag on it, Capture 5 s, check the spread (at most 150 mm), Save (PIN). Repeat for each fixed
   node. The map shows each position as soon as it is saved. The anchors' calibrated config must be the one the page
   holds: solve on the Anchors tab in the same session, or start with `--cal-config <calibrated config>`.

## Rehearsal (this is the fallback)

1. Run the whole demo once with the dashboard recording (`--record-dir`).
2. During it, capture slide 12 at 1920x1080 for print mode: save it as `presentation/assets/print/live-replay.png`.
3. **Restart the dashboard after the rehearsal.** Replay plays the newest recording with at least 10 events that is
   not the file currently being written. While the rehearsal is still the active file, Replay would pick an older one.
4. Move failed or short runs out of `<record folder>`, so the newest file is the good rehearsal.

## If something fails during the talk

| What fails | Do this | Label the audience sees |
|---|---|---|
| Mesh or vehicles misbehave | On slide 12, switch the deck to **Replay**: it plays the rehearsal | RECORDED |
| Dashboard not running | The slide shows an offline panel: start the dashboard, press Retry, or press Show replay once it is up | RECORDED |
| Laptop cannot serve | Present from the PDF backup; scene slides show the captured images | as printed |
| Tablet cannot connect | Check it is on the hotspot, the firewall rule, and `--host 0.0.0.0` | n/a |

Never switch to `--mock` for the talk: its pages are labelled MOCK and show no ProxiMesh behaviour.

## Afterwards

Stop the dashboard and the deck server (Ctrl+C), remove the firewall rule, and keep `<record folder>` as the
evidence of the run.
