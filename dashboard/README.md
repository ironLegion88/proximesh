# ProxiMesh dashboard

Observer dashboard: ingests mesh wire frames (serial or mock) into a state model and serves a web UI. Every event is also written to a JSONL file in `--record-dir`. The only write paths are the PIN-gated bridge commands and the calibrators below, both off without a PIN.

```
pip install -r requirements.txt
python -m proximesh_dashboard --mock            # or --serial <bridge port>
python -m pytest tests
```

## Run modes

```
python -m proximesh_dashboard --mock                         # seeded demonstration feed, always labelled MOCK
python -m proximesh_dashboard --serial <bridge port>         # live bridge, labelled LIVE
python -m proximesh_dashboard --mock --host 0.0.0.0 --port 8000   # reachable from a tablet
```

The server listens on `--host` (default `127.0.0.1`, so only this machine) and `--port` (default 8000). To open the dashboard on a tablet, start it with `--host 0.0.0.0` and browse to `http://<laptop IP>:8000/` on the same network (allow Python through the firewall on first start). Every event is also recorded as JSONL in `--record-dir` (default `recordings/`).

The page is laid out for a 1920x1080 projector, a 1600x900 iframe and a tablet in either orientation (touch targets are at least 44 px; portrait stacks the panels and scrolls). It shows the arena map (anchors, the hatched zone and its stop line, the car's taped route, the fixed nodes and the direct links between them, the UGV with its uncertainty circle and a 10 s trail, the car on its route, each vehicle with quality VALID, DEGRADED, LOST or STALE, its age and its zone role), the zone card (state, holder, lease countdown, coordinator heartbeat, epoch and recent WAIT, GRANT and CLEARANCE), the mesh (node role, up/stale/offline, last seen, neighbour links), alerts and the event log. Map geometry comes from `/api/config`.

### Map layers

All layers come from the same event stream, so Replay reproduces them (the recorder stores decoded events with the frame header's hop count).

- **Room** (`room` in the venue file, below): the walls and furniture, drawn first, faint, under the grid and every live layer. It is static context from the venue file, not from the event stream. The map's extent is the `width_mm` x `height_mm` box from the frame's origin, grown to take in the room, so a room around a calibrated frame (origin away from the room's corner, negative coordinates) is drawn whole.

- **Fixed nodes** (`nodes` in the venue file, below): role glyph, label, time since the node last originated a frame, and its hops to the bridge. A node not heard for more than 5 s (or never) is grey. The bridge is the link everything arrives through, so it counts as heard whenever any event arrives. Hops are the shortest route: the bridge passes every flood copy of a frame, so the value is the fewest `hop_count + 1` over the frames that origin sent in the last 1.5 s (`hop_count` is incremented by each forwarder, so 1 means heard directly by the bridge). On a healthy ring it holds steady; when a relay on the short route fails it rises cleanly once the window has passed (about 2 s, plus the mesh's own reroute time) and falls again as soon as a short copy returns. Replay applies the same rule to the recorded header hop counts. The legend notes that fixed nodes have no UWB radio and were placed by UWB survey, while vehicles are tracked live.
- **STUCK_IN_ZONE.** The coordinator logs this alert on its console but does not send it over the mesh, so the model derives it from the zone status: zone `UNCERTAIN`, a holder, and no lease time left (the holder's lease ran out while it was inside). It raises a CRIT alert, "STUCK_IN_ZONE: node N lost inside the zone; zone stays reserved", in the alerts panel and the event log. It closes when the zone leaves that state (an evacuation GRANT, the operator clear). Replay derives it the same way.
- **Links.** Each node sends NEIGHBOR_REPORT (type 0x02) every 2 s. Entries with `hops = 1` are direct neighbours and are drawn between nodes that have a position (a vehicle counts at its live position when its estimate is at most 5 s old); entries with `hops >= 2` are routing-table entries and are not drawn. The line is coloured by RSSI (at least -60 dBm, -75 to -60, below -75, unknown) and widened with it; the two directions of a pair are merged, using the strongest RSSI and the freshest report. A link whose latest report is older than 5 s is grey and dashed, and it is removed after 20 s. Nodes in a report that have no position are listed in the snapshot's `graph.unplaced`. The legend says links are limited in firmware to fit the room.
- **Vehicles.** The UGV (node 30, 2-D estimates) keeps a trail of the last 10 s. The car (node 6, ROUTE_1D) is drawn at its along-route `s` mapped onto the venue `route.points` (held at the end of the route and flagged when `s` is outside it). Both show the estimate state, the zone state and their role in it (HOLDER, QUEUED, WAITING, IDLE), and the coordinator's own health view from ZONE_STATUS. Node IDs 6 and 30 are the defaults from `apps/common/demo_registration.h`; the venue file's `car` and `ugv` nodes override them.
- **Emergency stop.** A COMMAND (type 0x34) with opcode 1 shows a banner naming the sending node ("PRESSED") and, once ZONE_STATUS arrives with `run_enable = 0`, "STOP" until `run_enable` returns. A STOP command that the coordinator does not act on within 5 s disappears. `run_enable = 0` with no STOP command shows "RUN OFF" without a node.

The Events panel lists mesh events and alerts. The bridge writes a LOG record for every frame it hears; these are kept out of the panel, still recorded, and shown (with their text) as `bridge_log` in the snapshot and behind the panel's "bridge debug" toggle. Unrecognised frames appear as one line naming the link or frame type and its length.

The coloured band in the header says where the data comes from: `LIVE`, `RECORDED <run id>`, `MOCK` (also shown for a recorded mock run), and a separate striped `DISCONNECTED` when the browser has no data (the panels dim). Mock data is always labelled.

The style comes from `presentation/` (`tokens.css`, `fonts.css`, `assets/`), served at `/tokens.css`, `/fonts.css` and `/assets`. The cat stickers and paper tiles are local-only; see `presentation/README.md`. The page is readable without them.

## Venue geometry (`--arena`)

The map's anchors, zone, car route and nodes default to the placeholders in `proximesh_dashboard/config.py`. At the venue,
copy `arena.example.json`, set it from the same numbers the nodes use, and start with `--arena venue.json`:
- anchors: `x` and `y` from the calibrated UGV config (metres there, millimetres here);
- zone rectangle: `x_min_mm` to `y_max_mm` from `apps/coordinator/main/zone_config.h`;
- `s_stop_line_mm`, `s_entry_mm`, `s_exit_mm`: `DEMO_ROUTE_STOP_MM`, `DEMO_ROUTE_ENTRY_MM`, `DEMO_ROUTE_EXIT_MM` in
  `apps/common/demo_registration.h`;
- route `points`: the taped route in the arena frame, starting where the car's `s = 0` is;
- `nodes`: one entry per mesh node, `{"id", "label", "role", "x_mm", "y_mm"}`. `id` is the node ID the frames carry (1 to 239), `role` is one of `coordinator`, `bridge`, `relay`, `far`, `anchor`, `lane_ref`, `car`, `ugv`. Leave `x_mm` and `y_mm` as `null` until the node is surveyed (it is listed but not drawn); the survey on `/calibrate` fills them. `car` and `ugv` nodes keep `null`: vehicles are drawn at their live position.
- `room` (optional): the room in the same frame, in millimetres. `walls` is the wall polygon, `[[x, y], ...]` (at least three points). `items` lists furniture and fixtures, each `{"kind", "label", ...}` with `kind` one of `table`, `bench`, `shelf`, `door`, `window`, `pillar`, an optional `label`, and either a rectangle (`x_min_mm`, `y_min_mm`, `x_max_mm`, `y_max_mm`) or a polygon (`points`, at least three). Unknown keys in `room` or an item are refused when the file loads. `/api/config` returns every item as a polygon (`points`).

```json
"room": {
  "walls": [[4600, 3100], [-2000, 3100], [-2000, -3500], [4600, -3500]],
  "items": [
    {"kind": "table", "label": "Arena", "x_min_mm": 250, "y_min_mm": -1550, "x_max_mm": 2550, "y_max_mm": 650},
    {"kind": "door", "label": "Door", "x_min_mm": 4500, "y_min_mm": 1850, "x_max_mm": 4600, "y_max_mm": 3000}
  ]
}
```

The file only changes what the map draws; nodes never read it. The survey is the only thing that writes to it (see Calibrators).

`venue.json` is the demo lab: a 6.6 m x 6.6 m room whose zone frame has +x toward the door wall and +y toward the whiteboard wall, with its origin 4.6 m from the door wall and 3.1 m from the whiteboard wall, so the zone square (`zone_config.h`) sits at the mouth of the aisle by the door-wall bench and the car's lane runs 1.6 m from the whiteboard wall. Its anchors are the planned positions until the calibration replaces them, its furniture is estimated from photos (to about 0.3 m), and its nodes are listed without positions for the survey.

## Replay

`Replay` in the header (or `?mode=replay`) plays a recorded session in a loop at 1x, labelled `RECORDED <run id>`. Replay runs per browser connection: live ingest and any other client (for example the tablet) are not affected.

- `?mode=replay&rec=<file>` selects a file from the record directory; without `rec` the newest recording in `--record-dir` is used (not the file currently being written). The drop-down in the header lists the same files; `GET /api/recordings` returns them.
- With no recording in the record directory, the bundled `proximesh_dashboard/samples/sample-mock.jsonl` plays. It is made from the mock source and labelled MOCK. Rebuild it with `python tools/make_mock_recording.py`.
- `?speed=<x>` changes the playback speed (default 1).

## Embedding in the deck

`?embed=1` drops the page title and fills the frame. The deck switches the source with `postMessage({type: 'proximesh-deck', cmd: 'live'})` or `cmd: 'replay'` (`?rec=` picks the file). ArrowLeft, ArrowRight, PageUp, PageDown, Home, End, Escape, `o` and `f` are forwarded to the parent as `{type: 'proximesh-key', key}` so a clicker keeps working while the frame has focus. See `presentation/README.md`.

## Commands drawer

If `GET /api/commands` reports `enabled: true`, a `Commands` button opens a drawer to send allow-listed commands with `POST /api/cmd` (contract in `presentation/README.md`). The PIN is typed once and kept in `sessionStorage` for the browser session; replies come from the snapshot's `commands` list. Without the endpoint, or with commands disabled, the drawer is hidden. Commands are off while replaying. Other panels can hook in with `window.PM.onSnapshot(fn)` and the `#drawer-extra` container.

## Style audit

`python presentation/tools/contrast_check.py` checks the scrapbook tokens and `static/dashboard.css` against WCAG contrast (text 4.5:1, graphics 3:1).

## Bridge commands (PIN)

With `--serial <bridge port>` and a PIN (`--pin 1234` or `PROXIMESH_PIN`), the dashboard can send the bridge node four bridge-local commands as HOST_CMD frames on the port it already reads: `ping <node 1-239>`, `flood [hops 1-16]`, `neighbors`, `status`. Nothing else is accepted (no zone grants, run_enable, positions or anything that moves a vehicle). The contract is in `../presentation/README.md`.

- `GET /api/commands` lists the commands and whether they are enabled; `POST /api/cmd` `{"cmd", "args", "pin"}` sends one (403 wrong or missing PIN, 400 not allowed or bad arguments, 503 without a serial bridge, so in `--mock` too). The PIN is compared in constant time and is checked before the command.
- The bridge's LOG replies in the following 3 s are attached to the command. The snapshot carries the last 20 as `commands: [{id, cmd, t, status, reply}]` with `status` of `sent`, `replied` or `no_reply`.
- Every attempt, accepted or not, is recorded in the JSONL file as a `dashboard.command` event with the time, command, client address and result. The PIN is never recorded.

## Calibrators (`/calibrate`)

A scrapbook page for a tablet (`?embed=1` for the deck) with three calibrators (`?tab=car` and `?tab=nodes` open the other tabs). Serial ports are opened only when you press Connect on the page, never at startup, and Connect, load, save and every car command need the PIN. They are off in `--mock` and refuse the bridge's own port.

```
python -m proximesh_dashboard --serial COM5 --pin 1234 --tag-port COM7 --car-port COM9 --cal-config ugv_uwb.json
```

`--tag-port` and `--car-port` only preselect the port on the page (the page also lists the ports it finds); `--cal-config` is the node config to start from (default: the example config of `proximesh_ros`).

**Anchors.** Connect the Qorvo tag, edit or load the points (`{"points": [{"name", "x", "y"}]}`, metres, zone frame), hold the tag still at each point and press Capture (the first second is skipped, then the median of the following seconds is taken). Solve runs the fit of `proximesh_ros.calibrate` (imported, not reimplemented) and shows each anchor's x, y, bias, RMS, position spread and per-point residuals against the limits (RMS 0.15 m, spread 0.2 m) on a map. Save writes the updated config (and optionally the capture) to a path on the dashboard host and offers it as a download, to copy to the UGV's Jetson. A saved capture file can be refitted without the tag. Stop the UGV node first: the tag's port can be open once.

**Car lane reference.** Connect the car's USB port, then `start 0`, `cal start`, drive the route, optionally `cal mark <s>`, `cal solve`, `cal save` (two taps), and `cal` to show; the car's output and its fit numbers are shown. Nothing else is sent to the car.

**Nodes.** The fixed nodes have no UWB radio, so their map positions are placed with the tag. The fixes use the anchors of the Anchors tab (the solved fit when every anchor passed, otherwise the loaded config, with its x, y and bias; at least 3 anchors). Connect the tag, pick a node (`nodes` of the venue file, vehicles excluded), put the tag on the node and press Capture: the first second is skipped, then each ranging block gives a 2-D least-squares fix (blocks with fewer than 3 ranges or a range residual above 0.30 m are dropped), and the page shows the mean position, the radial spread and the standard deviation of x and y, and the number of fixes. Save needs the PIN and writes only that node's `x_mm` and `y_mm` into the file given by `--arena`, atomically; the map shows the new position at once. A capture with fewer than 5 fixes or a spread above 150 mm needs "save even if the check failed". With exactly three anchors a single bad range shifts the fix without raising the residual much, so use four or more anchors where possible and repeat any node whose position looks wrong on the map. Saving needs `--arena`; the file's path is never taken from the page.

| Route | Use |
|---|---|
| `GET /calibrate` | the page |
| `GET /api/cal/state`, `GET /api/cal/ports` | state (live ranges, points, captures, fit, car output), serial ports found |
| `POST /api/cal/tag/connect`, `/tag/disconnect` | open or close the tag port (PIN to connect) |
| `POST /api/cal/setup`, `/load` | edit the config and points, or load them from files (PIN to load) |
| `POST /api/cal/capture`, `/capture/clear`, `/solve`, `/refit` | capture a point, solve, refit from a capture object |
| `POST /api/cal/save`, `GET /api/cal/download`, `GET /api/cal/capture.json` | write the config (PIN), download it |
| `POST /api/cal/car/connect`, `/car/disconnect`, `/car/cmd` | the car CLI (PIN) |
| `POST /api/cal/survey/capture`, `/survey/clear` | capture a node's position with the tag, or discard captures; the survey state is `survey` in `GET /api/cal/state` |
| `POST /api/cal/survey/save` | write a captured position into the venue file (PIN, `force` to save a failed check) |

## Optional Rerun recording

Off by default. `rerun-sdk` is an optional dependency; the dashboard and its tests run without it.

```
pip install -r requirements-rerun.txt
python -m proximesh_dashboard --serial COM5 --rerun-save mesh.rrd      # write a file
python -m proximesh_dashboard --serial COM5 --rerun-spawn              # spawn a viewer
python -m proximesh_dashboard --serial COM5 --rerun-connect rerun+http://127.0.0.1:9876/proxy
```

Logging runs on a separate thread behind a bounded queue. If Rerun is slow, events are dropped from the recording rather than delaying ingest; if Rerun fails, one error is logged and the recording stops while the dashboard keeps running.

Everything is logged under the `proximesh/` entity root on the wall-clock timeline `time` (epoch seconds):

| Entity | Content |
|---|---|
| `proximesh/world/anchors`, `proximesh/world/zone` | static arena anchors and coordination zone (metres, from `config.py`) |
| `proximesh/world/mobiles/<id>` | latest position as a labelled 3D point (z = 0), coloured by validity |
| `proximesh/poses/<id>/sigma_mm`, `route_s_mm` | position uncertainty and the along-route position for 1D mobiles |
| `proximesh/nodes/<name>/battery_mv`, `online`, `info` | node status |
| `proximesh/links/<a>-<b>/rssi_dbm`, `loss_pct` | neighbour link quality |
| `proximesh/zone/queue_len`, `lease_remaining_ms`, `state` | zone coordination |
| `proximesh/log` | mesh events and alerts as text logs |

### Viewing next to a rover recording

The rover recording from `jetson/teleop.py` uses the same timeline name `time` (epoch seconds) and the roots `world/`, `rover/`, `oak/`, `stereo/`, so the two do not collide. Open both files in one viewer and the time cursor moves through both:

```
rerun mesh.rrd ugv_recording.rrd
```

Both recordings must come from machines with reasonably synchronised clocks (NTP); a clock offset shows up as a shift between the two. The `proximesh/world/*` entities are in the arena frame in metres and are not yet registered to the rover's `world/` frame, so show them in a separate 3D view.
