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
- Slide 10 shows the calibrator; slides 7 and 11 play the simulations.
- The tablet shows the same live state as the laptop.

## Venue geometry and calibration

1. Anchors in their final positions. On `/calibrate` (Anchors): Connect the tag, set the marked points (metres, zone
   frame, at least 4 not on one line), Capture each, Solve. The page shows the pass limits (RMS 0.15 m, spread
   0.2 m). Save, and copy the saved config to the UGV's Jetson.
2. Car lane reference: on `/calibrate` (Car lane reference), as described in `../dashboard/README.md`.
3. Map: copy `dashboard/arena.example.json` to `dashboard/venue.json` and fill it from the same numbers the nodes use
   (anchors from the saved calibration, zone from `zone_config.h`, stop/entry/exit from `demo_registration.h`, route
   from the taped line). Restart the dashboard with `--arena venue.json`. The file only changes the drawing.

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
