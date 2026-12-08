# proximesh_ros: the UGV's UWB position on its Jetson

The UGV carries a Qorvo DWM3001CDK tag (stock firmware) on a Jetson USB port. This package turns the tag's
ranges into the UGV's 2-D position, hands each position to the UGV controller Glyph, which forwards it to the
ProxiMesh mesh as POSITION_EST for node 30, and publishes it, with the Glyph's view of the zone, as ROS 2 topics.

```
Qorvo tag --USB--> Jetson: proximesh_ros --USB--> UGV Glyph (mesh link) --ESP-NOW--> coordinator, car, dashboard
                     | parse (stock CLI text), solve (core/loc, C, via ctypes)
                     +--> /proximesh/pose, /proximesh/pose_status, /proximesh/coordination
```

It publishes estimates and constraints only, never motion commands. The only thing on the UGV that acts on the
mesh is the hold in the UGV firmware (see the UGV repository's `firmware/MESH-LINK.md`).

This is the demonstration form of the Linux side in
[IF-UGV-LINUX-ROS](../../../docs/engineering/plan/interfaces/IF-UGV-LINUX-ROS.md): one Python process instead of
`proximeshd` with a local API and a separate ROS adapter, and the UGV firmware's mesh-link `pos` command instead of
the general `pm.*` frame tunnel. Topic names and frames follow that interface.

## Hardware

| Connection | From | To | Notes |
|---|---|---|---|
| Tag | DWM3001CDK J20 (nRF USB) | any Jetson USB-A port | Powered by the Jetson. The tag's ranging session is saved on the tag and starts at power-up. |
| Glyph link | Jetson USB-A | UGV controller Glyph USB-C | A separate JSON link in the UGV firmware; the J6 UART to the Jetson's own software is not used or shared. |

Power on the Glyph link: the UGV board feeds the Glyph's 5 V (USB) pin through D1 so that the Glyph's USB-C cannot
back-power the board. With the cable in, the Jetson's port supplies the Glyph and D1 blocks current into the board.
Not yet checked: what the board's 5 V does to a Jetson port that is unpowered (Jetson off, UGV on). Until it is,
power both together, or use a USB cable or adapter with VBUS cut (the Glyph's USB works on the data lines alone).

## Build

On the Jetson (ROS 2, colcon), with the whole ProxiMesh repository cloned (the C sources come from `core/loc`):

```
sudo apt install python3-serial
colcon build --base-paths proximesh/platform/ros2 --packages-select proximesh_ros
source install/setup.bash
```

Without ROS (bench, tests), build only the library and point `PM_LOC_LIB` at it:

```
cmake -S platform/ros2/proximesh_ros -B build/pmloc && cmake --build build/pmloc
export PM_LOC_LIB=$PWD/build/pmloc/libpmloc.so
```

The UGV Glyph runs the UGV firmware's `glyph_mesh_zone` environment (UGV repository, branch with the mesh link),
mesh node 30. The default `glyph` image does not contain the mesh link.

## Configure

A JSON file (example: [config/ugv_uwb.example.json](config/ugv_uwb.example.json)):

| Key | Meaning |
|---|---|
| `frame_id` | Registration version; must equal the coordinator's (`DEMO_REG_VERSION`), or the coordinator ignores the positions. |
| `anchors` | Each responder: `mac` as the tag prints it (`0x0001`), and `x`, `y`, `z` in metres **in the coordinator's frame** (the frame of the zone geometry). Optional `bias`: range bias in metres, subtracted from every range of that anchor (within ±1 m). 3 to 8 anchors. |
| `tag_z_m` | Height of the tag antenna. |
| `bounds` | Optional arena `[x_min, x_max, y_min, y_max]`; fixes outside it are not valid. |
| `block_period_ms` | The tag's ranging interval, 200 ms for the bench session. |

## Calibrate the anchors in place

Anchor `x`, `y` and `bias` come from calibration with the anchors where they stand for the demo; only their
heights `z` are entered by hand. Hold the tag still for a few seconds at each of several marked points of the zone
frame (the marks that define the frame, such as the zone corners, plus a few around them: at least 4, not on one
line; 6 to 8 spread over and around the area is better):

```
python -m proximesh_ros.calibrate --tag /dev/ttyACM0 --config ugv_uwb.json --points points.json \
  --out ugv_uwb.json --capture capture.json
```

`points.json` is `{"points": [{"name": "P1", "x": 2.6, "y": 1.1}, ...]}` in metres. At each point the tool takes the
median of the successful ranges per anchor (the first second after Enter is skipped while hands leave the tag; the tool reads the tag all the time and drops the burst of output the tag held, as the node does).
For every anchor it fits `range = |P - A| + bias` (Levenberg-Marquardt from a grid start, weak bias prior) and
prints the position, bias, their spread, the RMS and each point's residual. An anchor is rejected when the RMS is
above 0.15 m (a point or its range is wrong), its position spread is above 0.2 m (move points around it), or the
points are close to one line; the file is then not written unless `--force`. The output is the input config with
`x`, `y`, `bias` replaced and a `calibration` record (points, per-anchor RMS, spread and residuals), which the node
ignores. `--from-capture capture.json` refits a saved capture without the tag. Stop the node first: the tool needs
the tag's port.

## Run

```
ros2 launch proximesh_ros ugv_uwb.launch.py config_file:=/path/ugv_uwb.json \
  tag_port:=/dev/serial/by-id/<tag> glyph_port:=/dev/serial/by-id/<glyph>
```

Use the stable names under `/dev/serial/by-id/`: the tag is a Nordic/SEGGER device, the Glyph an Espressif
"USB JTAG/serial debug unit". Leave `glyph_port` empty to publish without forwarding to the mesh.

Without ROS, the same pipeline with a one-line summary per second:

```
python -m proximesh_ros.bench --tag /dev/ttyACM0 --glyph /dev/ttyACM1 --config ugv_uwb.json
```

## Topics

| Topic | Type | QoS | Content |
|---|---|---|---|
| `/proximesh/pose` | `geometry_msgs/PoseWithCovarianceStamped` | sensor data | Frame `proximesh_map`; position of the tag antenna; heading not observed (identity orientation, very large rotation variance); stamp = acquisition time. Not published while the fix is lost. |
| `/proximesh/pose_status` | `std_msgs/String` (JSON) | reliable, latched | `validity` (valid, degraded, lost), `reasons`, `n_used`, `used_mask`, `hdop`, `rms_m`, `age_ms`, `seq`, `frame_id` |
| `/proximesh/coordination` | `std_msgs/String` (JSON) | reliable, latched | The Glyph's mesh status, polled at `status_hz`: `permit` and `held` (the motion hold), `zs` (zone state, holder, `run`, lease), counters, `rx_age_s` |

How the UGV's stack can use them: fuse `/proximesh/pose` as an absolute x, y measurement (for example in
`robot_localization`) after aligning its map to `proximesh_map`; and pause the planner while
`/proximesh/coordination` shows `held`, so that it does not fight the firmware hold.

## Glyph link rules

- The node sends only `{"t":"mesh","op":"pos",...}` and `{"t":"mesh","op":"status"}`; `GlyphLink` refuses anything
  else. Never drive, arm or settings.
- `pos`: `f` frame id, `st` 0 lost / 1 degraded / 2 valid, `x`, `y` in mm, `cxx`, `cyy`, `cxy` covariance in mm²,
  `n` references used, `rb` their bitmap, `age` ms since acquisition, `seq`. The Glyph forwards it with its own node
  ID as the target (it cannot speak for another vehicle), sends no reply, refuses positions older than 1 s or
  malformed ones with `{"ok":false,"msg":...}`, and drops more than 25 per second.
- The port is opened with its default control lines, which are never changed: toggling DTR/RTS is the ESP32-S3's
  auto-reset sequence.

## Timing

The tag's text output carries no acquisition time, so ranges are stamped when they arrive. Output the tag held
while no one was reading arrives in a burst after the port opens; blocks that complete together, blocks that
arrive less than half a ranging interval after the previous one, and the first block after start are skipped
(`backlog_blocks`). The age sent with a position is the time since the fix plus the age of its oldest range.

## Tests

```
cd platform/ros2/proximesh_ros && PM_LOC_LIB=<libpmloc> PYTHONPATH=. python -m unittest discover -s test
```

`proximesh_ros/qorvo.py` is a copy of `host/uwb/qorvo.py`; a test fails if they differ.

## What has been checked

On the bench, without ROS (Windows host, real tag, a Glyph running the UGV firmware's mesh image, the coordinator):
tag ranges reached the coordinator as node 30 estimates, and the coordinator's boot grace confirmed the UGV from
them; 25 s run: 107 blocks, all valid, 105 forwarded, none dropped by the Glyph. The anchor layout in that run was
fitted to the measured ranges, not surveyed, so it shows the data path, not accuracy. Not yet run: the ROS layer
(`node.py`, the launch file, colcon build), Linux serial behaviour, the real UGV board.

Calibration: the fit is tested on synthetic captures (four anchors, six points, 2 cm noise: positions within 0.1 m,
biases within 0.06 m; a wrong point and a missing anchor are flagged). On the bench the capture step ran on the real
tag, standing still: it dropped the 133 held blocks the tag drained after the port opened and kept the current
ones at 5 per second (each anchor's ranges over 4 s spread 4 to 16 cm). A whole calibration with the tag carried to marked points
has not been run yet.
