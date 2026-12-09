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

The page is laid out for a 1920x1080 projector, a 1600x900 iframe and a tablet in either orientation (touch targets are at least 44 px; portrait stacks the panels and scrolls). It shows the arena map (anchors, the hatched zone and its stop line, the car's taped route, the UGV with its uncertainty circle, the car on its route, each with quality VALID, DEGRADED or STALE and its age), the zone card (state, holder, lease countdown, coordinator heartbeat, epoch and recent WAIT, GRANT and CLEARANCE), the mesh (node role, up/stale/offline, last seen, neighbour links), alerts and the event log. Map geometry comes from `/api/config`.

The coloured band in the header says where the data comes from: `LIVE`, `RECORDED <run id>`, `MOCK` (also shown for a recorded mock run), and a separate striped `DISCONNECTED` when the browser has no data (the panels dim). Mock data is always labelled.

The style comes from `presentation/` (`tokens.css`, `fonts.css`, `assets/`), served at `/tokens.css`, `/fonts.css` and `/assets`. The cat stickers and paper tiles are local-only; see `presentation/README.md`. The page is readable without them.

## Venue geometry (`--arena`)

The map's anchors, zone and car route default to the placeholders in `proximesh_dashboard/config.py`. At the venue,
copy `arena.example.json`, set it from the same numbers the nodes use, and start with `--arena venue.json`:
- anchors: `x` and `y` from the calibrated UGV config (metres there, millimetres here);
- zone rectangle: `x_min_mm` to `y_max_mm` from `apps/coordinator/main/zone_config.h`;
- `s_stop_line_mm`, `s_entry_mm`, `s_exit_mm`: `DEMO_ROUTE_STOP_MM`, `DEMO_ROUTE_ENTRY_MM`, `DEMO_ROUTE_EXIT_MM` in
  `apps/common/demo_registration.h`;
- route `points`: the taped route in the arena frame, starting where the car's `s = 0` is.

The file only changes what the map draws; nodes never read it.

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

A scrapbook page for a tablet (`?embed=1` for the deck) with two calibrators. Serial ports are opened only when you press Connect on the page, never at startup, and Connect, load, save and every car command need the PIN. They are off in `--mock` and refuse the bridge's own port.

```
python -m proximesh_dashboard --serial COM5 --pin 1234 --tag-port COM7 --car-port COM9 --cal-config ugv_uwb.json
```

`--tag-port` and `--car-port` only preselect the port on the page (the page also lists the ports it finds); `--cal-config` is the node config to start from (default: the example config of `proximesh_ros`).

**Anchors.** Connect the Qorvo tag, edit or load the points (`{"points": [{"name", "x", "y"}]}`, metres, zone frame), hold the tag still at each point and press Capture (the first second is skipped, then the median of the following seconds is taken). Solve runs the fit of `proximesh_ros.calibrate` (imported, not reimplemented) and shows each anchor's x, y, bias, RMS, position spread and per-point residuals against the limits (RMS 0.15 m, spread 0.2 m) on a map. Save writes the updated config (and optionally the capture) to a path on the dashboard host and offers it as a download, to copy to the UGV's Jetson. A saved capture file can be refitted without the tag. Stop the UGV node first: the tag's port can be open once.

**Car lane reference.** Connect the car's USB port, then `start 0`, `cal start`, drive the route, optionally `cal mark <s>`, `cal solve`, `cal save` (two taps), and `cal` to show; the car's output and its fit numbers are shown. Nothing else is sent to the car.

| Route | Use |
|---|---|
| `GET /calibrate` | the page |
| `GET /api/cal/state`, `GET /api/cal/ports` | state (live ranges, points, captures, fit, car output), serial ports found |
| `POST /api/cal/tag/connect`, `/tag/disconnect` | open or close the tag port (PIN to connect) |
| `POST /api/cal/setup`, `/load` | edit the config and points, or load them from files (PIN to load) |
| `POST /api/cal/capture`, `/capture/clear`, `/solve`, `/refit` | capture a point, solve, refit from a capture object |
| `POST /api/cal/save`, `GET /api/cal/download`, `GET /api/cal/capture.json` | write the config (PIN), download it |
| `POST /api/cal/car/connect`, `/car/disconnect`, `/car/cmd` | the car CLI (PIN) |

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
