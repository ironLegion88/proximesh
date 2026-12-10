# Demo-day runbook

Start order, tablet access and fallbacks for the live talk. Commands are run on the presenting laptop; `<...>` are
values from the day. Details of each tool are in `deck/README.md`, `sim-view/README.md` and `../dashboard/README.md`.

## The night before

1. **Local assets.** `python presentation/tools/fetch_local_assets.py <FleetMesh presentation folder>` copies the cat
   stickers and paper tiles (git-ignored). Without them everything still renders, plainer.
2. **Build photos.** Put them in `presentation/assets/photos/` (git-ignored): `car-controller.jpg`, `node-carrier.jpg`,
   `node-keys.jpg`, `demo-car.jpg`, `anchor.jpg`, `node-box.jpg`.
3. **PDF backup.** With the deck served (below):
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
The simulation viewer is served by the same server; it needs nothing else.

### 5. Tablet

- Dashboard: `http://<laptop IP>:8000/`
- Calibrators: `http://<laptop IP>:8000/calibrate`
- Type the PIN on the tablet only when a command or calibrator needs it.

### 6. Check before the audience arrives

- Slide 9 shows the dashboard with **LINK OK**, and its provenance stamp is LIVE, not MOCK.
- Slides 7 and 10 play the simulations.
- The tablet shows the same live state as the laptop.
- The map shows every fixed node, none grey, with links between them, and the car and UGV with state VALID.
- A STOP from any node shows the red banner naming that node, and it clears when `run_enable` returns.

## Tabletop demo (bare boards)

For a room without the enclosures, the demo car or the UGV. Every board runs bare; the laptop stands in for the
UGV's Jetson (same solver package) and steps the car controller along its lane.

| Board | Role | Power |
|---|---|---|
| Glyph, `apps/coordinator` | coordinator, node 7 | HW-465A |
| Glyph, `apps/car` no-wheels image (`-DCAR_NO_WHEELS=1`), `uwb off` | car controller, node 6 | laptop USB |
| Glyph, UGV firmware `glyph_mesh_zone` | the UGV's mesh link, node 30 | laptop USB |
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
missing: hold its BOOT button for 2 s). Then `arm` the car.

Sequence (type the numbers into the injector):

1. **Live position:** walk with the tag; the UGV follows on the map.
2. **Clear pass:** `2.0`, `2.95`: the car requests and is granted. `3.5`, then `5.0`: it crosses, exits and
   releases; the zone card shows GRANT, then CLEARANCE. `5.6` ends the pass.
3. **Contested pass:** `0.5` starts a new pass. Stand in the square with the tag, then `2.95`: INTRUSION, and the
   car waits at the line. Step out: GRANT within about a second. `3.5`, `5.0`, `5.6`.
4. **Coordinator off:** with the car cruising (`1.5`), switch the coordinator off. The car's run_enable lapses
   within 0.5 s. Switch it on: boot grace, then FREE.
5. **Emergency stop:** before the demo, type `set estop on` on one `apps/node` board (stored; the relay node 1
   works, before the injector takes its port). With the car cruising, press that board's BOOT button: the car
   logs `EMERGENCY STOP`, drops its drivers and disarms; the coordinator logs `ESTOP LATCH` and sends run_enable 0,
   which holds the UGV. To resume: hold the coordinator's BOOT button for 2 s (or type `resume` on its console),
   then `arm` the car. The latch survives a coordinator restart; no message clears it.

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
2. During it, capture slide 9 at 1920x1080 for print mode: save it as `presentation/assets/print/live-replay.png`.
3. **Restart the dashboard after the rehearsal.** Replay plays the newest recording with at least 10 events that is
   not the file currently being written. While the rehearsal is still the active file, Replay would pick an older one.
4. Move failed or short runs out of `<record folder>`, so the newest file is the good rehearsal.

## If something fails during the talk

| What fails | Do this | Stamp the audience sees |
|---|---|---|
| Mesh or vehicles misbehave | On slide 9, switch the deck to **Replay**: it plays the rehearsal | RECORDED |
| Dashboard not running | The slide shows an offline panel: start the dashboard, press Retry, or press Show replay once it is up | RECORDED |
| Laptop cannot serve | Present from the PDF backup; scene slides show the captured images | as printed |
| Tablet cannot connect | Check it is on the hotspot, the firewall rule, and `--host 0.0.0.0` | n/a |

Never switch to `--mock` for the talk: its pages are stamped MOCK and show no ProxiMesh behaviour.

## Afterwards

Stop the dashboard and the deck server (Ctrl+C), remove the firewall rule, and keep `<record folder>` as the
evidence of the run.
