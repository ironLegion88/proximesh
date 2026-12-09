# ProxiMesh dashboard

Observer-only dashboard: ingests mesh wire frames (serial or mock) into a state model and serves a web UI. Every event is also written to a JSONL file in `--record-dir`.

```
pip install -r requirements.txt
python -m proximesh_dashboard --mock            # or --serial <bridge port>
python -m pytest tests
```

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
