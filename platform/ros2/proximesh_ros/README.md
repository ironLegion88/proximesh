# proximesh_ros: the UGV's UWB position on its Jetson

The UGV carries a Qorvo DWM3001CDK tag (stock firmware) on a Jetson USB port. This package turns the tag's
ranges into the UGV's 2-D position, hands each position to the UGV controller Glyph, which forwards it to the
ProxiMesh mesh as POSITION_EST for node 30, and publishes it, with the Glyph's view of the zone, as ROS 2 topics.

```
Qorvo tag --USB--> Jetson: proximesh_ros --USB--> UGV Glyph (mesh link) --ESP-NOW--> coordinator, car, dashboard
                     | parse (stock CLI text), solve (core/loc, C, via ctypes)
                     +--> /proximesh/pose, /proximesh/pose_status, /proximesh/coordination
```

The Glyph's USB-C port is also the port of the UGV owner's `jetson/teleop.py`, and only one program can open it. So
the package has two ways to reach the Glyph, chosen with `glyph_link`: `serial` (it opens the port itself, the
default) or `relay` (teleop owns the port and carries the traffic, below).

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
| Glyph link | Jetson USB-A | UGV controller Glyph USB-C | The firmware's JSON link on its USB port. The Jetson's own `jetson/teleop.py` uses this same port (and may use the J6 UART instead, `--port /dev/ttyTHS1`), and only one program can open it. Either this package opens it (`glyph_link:=serial`) or teleop does and relays (`glyph_link:=relay`, no USB port in this package). |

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

Without ROS (bench, tests, the Jetson run below), build only the library and point `PM_LOC_LIB` at it. The script
needs a C compiler and no CMake (`build-essential` on the Jetson); it also loads the library once from Python to check the
structure sizes:

```
sh platform/ros2/proximesh_ros/scripts/build_pmloc.sh
export PM_LOC_LIB=$PWD/build/pmloc/libpmloc.so
```

or, with CMake: `cmake -S platform/ros2/proximesh_ros -B build/pmloc && cmake --build build/pmloc`. The build was run
and the tests passed on Windows (gcc) and on x86-64 Linux; it has not been run on the Jetson (aarch64).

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
| `block_period_ms` | The tag's ranging interval in ms: the `-BLOCK` of the tag's `INITF` and of every anchor's `RESPF`. 200 (default) is the value run on the bench. 100 to 1000 is accepted, anything else is refused when the file is read; see "Ranging period". |
| `filter` | Smoothing of the position, on by default; see "Smoothing". Keys `enable`, `process_noise`, `gate`, `max_gap_s`, `max_gated`. |

## Smoothing

Each ranging block gives one least-squares fix whose error is the range noise amplified by the anchor geometry, and
a single bad range can move it by decimetres. `smoothing.py` runs a constant-velocity Kalman filter (state x, y, vx,
vy) on the fixes before they leave the package: the filtered position and its covariance are what the Glyph forwards
as POSITION_EST for node 30 and what `/proximesh/pose` carries. The raw fix is not lost: `pose_status` has it
(`raw`, `filter`, `vx`, `vy`) and `bench --log FILE` writes one JSON line per block with the raw and the filtered
fix.

| `filter` key | Default | Meaning |
|---|---|---|
| `enable` | `true` | `false` publishes the solver's fix unchanged, as before. |
| `process_noise` | 0.8 | Standard deviation of the unmodelled acceleration, m/s^2 (0.01 to 10). Lower smooths more and lags more at starts, stops and turns; higher follows the raw fixes. 0.8 suits a rover at up to about 1 m/s that starts and stops within a block or two. |
| `gate` | 3.5 | A fix whose innovation is more than this many standard deviations from the prediction (Mahalanobis distance, 1 to 10) is refused as an outlier. |
| `max_gap_s` | 2.0 | Seconds without an accepted fix after which the filter restarts on the next usable fix (0.5 to 30). |
| `max_gated` | 3 | Refused fixes in a row after which the filter restarts on the latest one (1 to 20): a run of refusals means the track is wrong (the vehicle stopped harder than the model allows, or was moved), not that the fixes are. |

Behaviour:

- The measurement covariance is the solver's (`0.1 m` per range, geometry-weighted) scaled by 2, since a real range
  set carries more error than the white part.
- A refused fix is published as the filter's prediction, at most DEGRADED, with the covariance the prediction has
  grown to; a restart publishes the fix itself with the first covariance.
- A LOST fix is never smoothed over: it is published as LOST with no position, as without the filter, and the filter
  restarts once `max_gap_s` has passed. Consumers that wait for fresh VALID fixes keep working as before.
- The time base is the tag's block index times `block_period_ms` when it agrees with the host clock, otherwise the
  host clock.
- Synthetic results (`test/test_smoothing.py`, `test/test_ugv_uwb.py`; 0.12 m noise per axis, 200 ms blocks,
  20 seeds): position RMS 0.17 m raw, 0.114 m filtered on a straight line, 0.116 m through a turn, 0.118 m with a
  stop; with 10 % of the fixes displaced by 1 m, 0.37 m raw and 0.14 to 0.15 m filtered, 115 of 119 displaced fixes
  refused. Through the solver with noisy ranges (0.1 m per range, a pass and back inside the anchors), RMS 0.132 m
  raw and 0.096 m filtered at 200 ms; 0.135 m and 0.097 m at 100 ms. These are simulated; the real tag's noise and
  outliers are unmeasured.

## Ranging period

The ranging interval is set on the tag and the anchors, not in this package: the stock CLI takes it as `-BLOCK` in
milliseconds (`INITF -MULTI -ADDR=0 -PADDR=[1,2,3] -CHAN=9 -PCODE=10 -BLOCK=200 -ID=42` on the tag, the same `-BLOCK`
in each anchor's `RESPF`, `host/uwb/BENCH-CHECKLIST.md`). `block_period_ms` only has to match it. This package, the
solver and the relay carry 100 ms (10 positions per second against the Glyph's limit of 25 and the relay's 30), but
the repository holds no run of the stock firmware at any value other than 200, and `qorvo.py` is a parser, not a
configuration, so 100 ms is unconfirmed and the default stays 200. To try it: set `-BLOCK=100` on the tag and all
three anchors (`STOP`, set the parameters, `SAVE`), set `"block_period_ms": 100`, and run `bench` for a minute. It
works if blocks arrive at 10 per second, `parser.count_mismatch` and `cut_blocks` stay 0, the `valid` count in the
summary grows by about 10 per second, and `parser.ingest` shows few rate rejections (index 4: a range that changed
by more than 3 m/s between blocks; at 100 ms a range-noise standard deviation above about 0.1 m starts to trigger
it). If the tag cannot complete a three-responder round in 100 ms, expect the firmware to refuse the parameters or the
blocks to come in short or late; go back to 200. The allowed values here are 100 to 1000; below 100 the backlog test (blocks closer
than half an interval) and the host clock are not reliable enough to accept.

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

With teleop running (it owns the Glyph port), use the relay instead and leave `glyph_port` empty:

```
ros2 launch proximesh_ros ugv_uwb.launch.py config_file:=/path/ugv_uwb.json \
  tag_port:=/dev/serial/by-id/<tag> glyph_link:=relay
```

Use the stable names under `/dev/serial/by-id/`: the tag is a Nordic/SEGGER device, the Glyph an Espressif
"USB JTAG/serial debug unit". With `glyph_link:=serial`, leave `glyph_port` empty to publish without forwarding to
the mesh; `glyph_link:=none` does the same explicitly.

Launch arguments (node parameters): `config_file`, `tag_port`, `glyph_link` (`serial` | `relay` | `none`, default
`serial`), `glyph_port` (serial only), `relay_tx_port` (default 47830) and `relay_rx_port` (47831) (relay only),
`map_frame`, `status_hz`.

## Relay through teleop

`glyph_link:=relay` replaces the serial port with UDP on the loopback interface, so that `jetson/teleop.py`, which
owns the Glyph port, can carry the mesh traffic:

- This package sends each `mesh pos` and `mesh status` object as one datagram to `127.0.0.1:47830` and listens on
  `127.0.0.1:47831` for the Glyph's mesh replies (the status, and refused positions), which feed `/proximesh/coordination`
  and the refusal list exactly as the serial link does.
- Sending never blocks and nothing is queued: a datagram that cannot be sent is dropped and counted; datagrams to a
  teleop that is not listening are lost, which is right for a position stream. Datagrams received that are not one JSON
  object, or are over 2048 bytes, are counted as `rx_bad`.
- The counters (`sent`, `refused`, `write_errors`, `dropped`, `rx_bad`) are in the `link` field of
  `/proximesh/coordination`, in the node's log every 30 s, and in `bench` output.
- The teleop side is `integration/teleop_mesh_relay.py`, a one-file standard-library module that accepts only
  well-formed `pos` and `status` messages, at most 30 per second, passes them to teleop's send function from its own thread (never teleop's drive thread; slow sends are
  counted), and returns the mesh replies. It cannot send anything that drives the rover. Copy it into `jetson/` and add the lines in
  [integration/TELEOP-INTEGRATION.md](integration/TELEOP-INTEGRATION.md). `python integration/relay_selftest.py`
  (with `PYTHONPATH=.`) exercises both sides without teleop or hardware.

Without ROS, the same pipeline with a one-line summary per second:

```
python -m proximesh_ros.bench --tag /dev/ttyACM0 --glyph /dev/ttyACM1 --config ugv_uwb.json
python -m proximesh_ros.bench --tag /dev/ttyACM0 --glyph-link relay --config ugv_uwb.json      (through teleop)
```

## UGV on the Jetson

The runner needs Python 3.8 or later, pyserial and the library; it does not need ROS. The UGV owner's `teleop.py`
or `teleop_web.py` owns the Glyph's USB port, so the positions go through his `--mesh-relay` (loopback UDP,
described above) and this package never opens that port.

**His side must run** (UGV repository, `jetson/`):

- `python teleop.py --mesh-relay` or `python teleop_web.py --mesh-relay`, with `teleop_mesh_relay.py` next to it
  (the branch with the mesh link has both). Without the flag nothing listens on port 47830 and our positions are lost.
- The Glyph on the `glyph_mesh_zone` firmware (mesh node 30). On the stock `glyph` firmware every relayed message
  shows in teleop's log as `mesh: refused Unknown command: mesh`.
- Ports 47830 (to him) and 47831 (back to us) free on the loopback interface.

**Our side, once, on the Jetson** (a full clone of the repository; `<repo>` is its path):

```
sudo apt install build-essential python3-serial          # or: pip3 install pyserial
sudo usermod -aG dialout $USER                            # then log out and in: access to /dev/ttyACM*
cd <repo> && sh platform/ros2/proximesh_ros/scripts/build_pmloc.sh
cp platform/ros2/proximesh_ros/config/ugv_uwb.example.json ~/ugv_uwb.json    # then edit it, below
ls -l /dev/serial/by-id/                                  # the tag is the Nordic/SEGGER device
```

`~/ugv_uwb.json`: `frame_id` equal to the coordinator's registration version, `tag_z_m` the tag antenna height on the
UGV, the three anchors with their `mac` (as the tag prints them) and `z` (the common table height plus the antenna
height above the table), and `x`, `y` in the coordinator's frame. Use the file from the calibration run
(`calibrate.py`, above) once it exists; the example's `x`, `y` are placeholders. Leave `block_period_ms` at 200 unless
the 100 ms check above passed.

**Start**, after teleop is running with `--mesh-relay` (the tag's port must not be open in another program, such as
the calibrator or the dashboard):

```
cd <repo>/platform/ros2/proximesh_ros
export PM_LOC_LIB=<repo>/build/pmloc/libpmloc.so
python3 -m proximesh_ros.bench --tag /dev/serial/by-id/<tag> --glyph-link relay   --config ~/ugv_uwb.json --log ~/uwb-$(date +%H%M).jsonl
```

It prints one line per second and runs until Ctrl+C; Ctrl+C prints a JSON summary of the counters. With ROS instead:
`ros2 launch proximesh_ros ugv_uwb.launch.py config_file:=$HOME/ugv_uwb.json tag_port:=/dev/serial/by-id/<tag> glyph_link:=relay`.

**Check that positions arrive**, in this order:

1. The line shows `valid` (not `lost` or `no block yet`) with `n=3`, an `x` and `y` that follow the tag when it is
   carried, and `filter=ok`. `lost` with `INSUFFICIENT_RANGES` means fewer than three anchors answer: check the
   anchors' power and that they range (the `valid` count at the end of the line grows by about 5 per second at 200 ms).
2. `status_age=` is a number below 1 s and `node=30`: the status request went out through teleop's relay to the Glyph
   and its answer came back. `status_age=none` after 5 s means the relay is not running (his side), the ports differ
   (`--relay-tx-port`, `--relay-rx-port`), or the Glyph is not on the mesh firmware.
3. `pos_fwd=` (the Glyph's count of positions it forwarded to the mesh) rises by about 5 per second; `pos_drop` and
   `refused` stay 0. `refused` rising with a message in the final `glyph_refusals` means the Glyph rejected them
   (for example positions older than 1 s).
4. In teleop's log: `mesh relay listening on 127.0.0.1:47830`, and on exit its `Mesh relay: {...}` counters with
   `sent` close to the number of blocks, `bad` 0 and `slow_sends` 0.
5. On the laptop, the dashboard map shows node 30 moving with the tag, and the coordinator accepts it (its
   registration version equals `frame_id`; after its boot grace the UGV is confirmed, not `UNCERTAIN`).

`~/uwb-*.jsonl` holds the raw and the filtered fix of every block; keep the file from the run.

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

- The same rules hold on both links. The node sends only `{"t":"mesh","op":"pos",...}` and `{"t":"mesh","op":"status"}`; `GlyphLink` refuses anything
  else. Never drive, arm or settings.
- `pos`: `f` frame id, `st` 0 lost / 1 degraded / 2 valid, `x`, `y` in mm, `cxx`, `cyy`, `cxy` covariance in mm²,
  `n` references used, `rb` their bitmap, `age` ms since acquisition, `seq`. The Glyph forwards it with its own node
  ID as the target (it cannot speak for another vehicle), sends no reply, refuses positions older than 1 s or
  malformed ones with `{"ok":false,"msg":...}`, and drops more than 25 per second.
- Serial link only: the port is opened with its default control lines, which are never changed: toggling DTR/RTS is the ESP32-S3's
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

or `python -m pytest test`. `test/test_relay.py` (relay link, the teleop module, a round trip over loopback UDP) needs
neither ROS nor the library. `test/test_smoothing.py` (the filter on synthetic tracks) needs neither either.
`test/test_bench_relay.py` runs `bench` in relay mode against the teleop relay module with a fake tag that prints
blocks in real time (about 10 s; library needed).

`proximesh_ros/qorvo.py` is a copy of `host/uwb/qorvo.py`; a test fails if they differ.

## What has been checked

On the bench, without ROS (Windows host, real tag, a Glyph running the UGV firmware's mesh image, the coordinator):
tag ranges reached the coordinator as node 30 estimates, and the coordinator's boot grace confirmed the UGV from
them; 25 s run: 107 blocks, all valid, 105 forwarded, none dropped by the Glyph. The anchor layout in that run was
fitted to the measured ranges, not surveyed, so it shows the data path, not accuracy. Not yet run: the relay path against the real `jetson/teleop.py` (the loopback tests, the self-test and a fake-tag run of `bench` through the relay module only), the ROS layer
(`node.py`, the launch file, colcon build), the Jetson itself (aarch64 build, pyserial on Linux), the filter on real ranges, ranging at 100 ms, the real UGV board.

Calibration: the fit is tested on synthetic captures (four anchors, six points, 2 cm noise: positions within 0.1 m,
biases within 0.06 m; a wrong point and a missing anchor are flagged). On the bench the capture step ran on the real
tag, standing still: it dropped the 133 held blocks the tag drained after the port opened and kept the current
ones at 5 per second (each anchor's ranges over 4 s spread 4 to 16 cm). A whole calibration with the tag carried to marked points
has not been run yet.
