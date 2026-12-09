# Adding the ProxiMesh relay to `jetson/teleop.py`

For the UGV repository's maintainer. `jetson/teleop.py` opens the UGV controller Glyph's USB-C serial port, and two
programs cannot open one port. The ProxiMesh package (`proximesh_ros`) needs the same port to hand the UGV's UWB
position to the Glyph's mesh link, so teleop carries that traffic for it over loopback UDP. The change to
`teleop.py` is one copied file and about eight lines.

Line numbers below are from `origin/main` at commit `885f49a` ("fix(jetson): keep driving independent of the screen
and the recording"). If `teleop.py` has moved on, look for the function names.

## What teleop does that matters here

- `Rover` opens the serial port with `exclusive = True` and reopens it every second if it is lost, so nothing else
  can share the port: the ProxiMesh package must not be given a `glyph_port` while teleop runs.
- Drive commands are `{"t":"drive","y":..,"x":..}` lines, sent by `Teleop._drive_loop` on its own thread at
  `--rate` (20 Hz by default) while a key is held and for 0.3 s after. The board stops the motors if no command
  arrives for `ctrl.timeout` (500 ms by default) while armed.
- `Rover.send` is the only writer. It takes `Rover.wlock` for each write, so a write from another thread makes the
  drive thread wait until that write is finished. The relay is built around that: it writes one short line
  (about 130 bytes) from its own thread, never from the drive thread, and measures how long each write took.

## What the relay does

```
proximesh_ros --UDP 127.0.0.1:47830--> TeleopMeshRelay --Rover.send(obj)--> Glyph USB-C --> mesh link (node 30)
proximesh_ros <--UDP 127.0.0.1:47831-- TeleopMeshRelay <--feed(msg)-- Rover._handle <-- Glyph USB-C
```

- Receiving (a thread inside the module, not teleop's): only datagrams from 127.0.0.1, at most 512 bytes, one JSON
  object, `"t":"mesh"` with `"op":"pos"` (a position, integer fields `x`, `y`, `st` and optionally `f`, `cxx`,
  `cyy`, `cxy`, `n`, `rb`, `age`, `seq`) or `"op":"status"`. The object handed to your `send` is rebuilt from those
  fields only. Anything else is dropped and counted: `drive`, `arm`, `stop`, `estop`, `cfg`, and the mesh's own
  control ops (`on`, `off`, `hold`, `release`, `zone_on`, `zone_off`). The relay cannot move the rover.
- Rate: at most 30 messages per second (burst of 5) are passed on; the firmware drops more than 25 positions per
  second anyway. Expected traffic is far lower: a position every 200 ms (5 per second, about 130 bytes) and a status
  request 2 times per second.
- `send` returning `False` (the board is not connected, `Rover.send` does that) drops the message and counts it.
- Returning: `feed(msg)` is called for every JSON object the board sent; only `{"t":"mesh",...}` ones go back, as
  one datagram each, to 127.0.0.1:47831 (the answer to `status`, and `{"t":"mesh","op":"pos","ok":false,"msg":...}`
  when the Glyph refuses a position). Without a listener they are lost, which is fine.
- Never on the drive thread: `send` is called only from the relay's datagram thread. The longest it can hold
  `Rover.wlock` is one write of about 130 bytes: well under a millisecond on the USB link, about 11 ms on a 115200
  baud UART (`--port /dev/ttyTHS1`), against a 50 ms drive period and a 500 ms failsafe. `stats()` counts any
  `send` that took more than 20 ms (`slow_sends`) and the longest one (`send_max_ms`), so it shows if that ever
  stops being true.
- Fail-safe: nothing in the module raises into teleop. The datagram thread catches every error and counts it; if its
  port is in use or the loopback is unavailable the relay switches itself off and logs one warning; `feed` makes one
  non-blocking UDP send and never waits. Standard library only, Python 3.8 or later.

## Steps

1. Copy `platform/ros2/proximesh_ros/integration/teleop_mesh_relay.py` from the ProxiMesh repository to
   `jetson/teleop_mesh_relay.py`, next to `teleop.py` (vendoring a copy is fine; it is one self-contained file).
   Nothing to add to `requirements.txt`.

2. In `Rover.__init__` (line 226), add before the `threading.Thread(target=self._run, ...)` line (line 239), so the
   reader thread always finds the attribute:

   ```python
           self.mesh_relay = None   # ProxiMesh relay, set in main()
   ```

3. In `Rover._handle` (line 331), add one branch at the end of the `if t == "tel": ... elif t == "ack":` chain
   (after the `ack` branch, line 354). `tel` is still checked first, so the 20 Hz telemetry path is unchanged:

   ```python
           elif t == "mesh":
               if self.mesh_relay is not None:
                   self.mesh_relay.feed(m)   # one non-blocking UDP send; never raises
   ```

   A `mesh` line did nothing in `_handle` before and still does nothing except this.

4. In `main()` (line 1188), right after `rover = Rover(...)` (line 1223):

   ```python
       from teleop_mesh_relay import TeleopMeshRelay
       rover.mesh_relay = TeleopMeshRelay(rover.send, log=log)
   ```

   `rover.send` returns `False` when the board is unplugged, and `log` is teleop's `Log` (called as
   `log(msg, level)`; the relay logs once when it starts, and once if it cannot). `Teleop.tick` and `_drive_loop`
   are not involved. Add `--no-mesh-relay` to the arguments if you want an off switch; the default can be on.

5. On quit, in the `finally:` block of `main()` (line 1245), right after `tele.running = False` (line 1248) and
   before `tele.drive_thread.join(0.5)`:

   ```python
           rover.mesh_relay.stop()
   ```

   `stop()` is idempotent, does not raise, and after it nothing more is passed to `Rover.send`, so no mesh line can
   follow the `stop` and `disarm` sends that come next. The SIGHUP and SIGTERM handling needs no change: it ends in
   the same `finally:`. (`os._exit(0)` follows anyway.)

Optional: show `rover.mesh_relay.stats()` (`rx`, `sent`, `slow_sends`, `send_max_ms`) next to the health line.
`slow_sends` should stay at 0.

## Ports and the ProxiMesh side

| Direction | Address | Who listens |
|---|---|---|
| ProxiMesh to teleop: `mesh pos`, `mesh status` | UDP 127.0.0.1:47830 | the relay in teleop |
| teleop to ProxiMesh: mesh status and refusals | UDP 127.0.0.1:47831 | `proximesh_ros` |

Both are loopback only. Change them with `TeleopMeshRelay(rover.send, listen_port=..., reply_port=...)` and, on the
ProxiMesh side, the `relay_tx_port` and `relay_rx_port` launch arguments.

The ProxiMesh package runs with `glyph_link:=relay` (and no `glyph_port`):

```
ros2 launch proximesh_ros ugv_uwb.launch.py config_file:=/path/ugv_uwb.json tag_port:=... glyph_link:=relay
```

The Glyph must run the firmware's `glyph_mesh_zone` environment (branch `feat/proximesh-mesh-link`, see
`firmware/MESH-LINK.md`), which comes up with the mesh on. The relay passes no `on`, `zone_on`, `hold` or `release`;
those stay available from teleop's own link or the board's web UI.

A board on the stock `glyph` firmware does not know the `mesh` command: it answers every `mesh pos` and `mesh status`
with `{"t":"ack","of":"mesh","ok":false,"msg":"Unknown command: mesh"}`, which teleop's `ack` branch shows as a
warning in its log panel several times a second. If you see those, the Glyph is not running the mesh environment;
stop `proximesh_ros` (or `--no-mesh-relay`) until it is flashed. The relay does not touch `hello`, telemetry or
`ctrl.src`: teleop's own `hello` and drive commands go through as before.

## What you will see

- teleop's `Rover` link carries `{"t":"mesh","op":"pos",...}` about 5 times per second and `{"t":"mesh","op":"status"}`
  twice per second while `proximesh_ros` runs; nothing while it does not. The drive command stream is unchanged.
- The board's reply to `status` is a `{"t":"mesh","op":"status",...}` line (about 400 bytes: `permit`, `held`, `zs`,
  `cnt`, `pos_age`); teleop's handler ignores it as before.
- `rover.mesh_relay.stats()` returns the counters: `rx`, `sent`, `bad`, `rate_dropped`, `disconnected`,
  `send_errors`, `fed`, `reply_sent`, `reply_dropped`, `slow_sends`, `send_max_ms`, `listening`, `error`.

## Testing

Not yet verified against the real `teleop.py` or a Glyph: the stages below are how to do it. Stage 1 has been run
(the unit tests and the self-test); the rest needs the Jetson.

1. Without teleop, the Glyph or the tag, from the ProxiMesh repository (stop teleop first, or pass other ports):

   ```
   cd platform/ros2/proximesh_ros && PYTHONPATH=. python integration/relay_selftest.py
   ```

   It runs the relay with a printing `send` that answers `status` like the Glyph, against the package's relay link,
   and ends with `OK`. The unit tests (`test/test_relay.py`) cover malformed, oversized and rate-limited datagrams,
   slow sends, and nothing being sent after `stop()`.

2. teleop with the hook but no Glyph plugged in (`python teleop.py --no-camera`; it keeps retrying the port, and
   `Rover.send` returns `False`): send a `mesh status` datagram by hand. The relay must count it as `disconnected`
   and teleop must keep running and drawing:

   ```
   python3 - <<'PY'
   import socket, json
   s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
   s.sendto(json.dumps({"t":"mesh","op":"status"}).encode(), ("127.0.0.1", 47830))
   PY
   ```

3. With teleop and a real Glyph on the mesh firmware (no motors needed, nothing arms): the same datagram, listening
   for the answer on the reply port first:

   ```
   python3 - <<'PY'
   import socket, json
   s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 47831)); s.settimeout(2)
   s.sendto(json.dumps({"t":"mesh","op":"status"}).encode(), ("127.0.0.1", 47830))
   print(s.recvfrom(4096)[0].decode())
   PY
   ```

   A status line printed means the whole path works. Then `{"t":"drive","y":1,"x":0}` to port 47830 must do nothing
   (the relay counts it under `bad`).

4. Driving with the relay busy, on the wheels-up rover: hold a drive key (the Drive panel's health line shows the
   worst command `gap` and `failsafe` events) while `proximesh_ros` runs with `glyph_link:=relay`, or while you send
   the datagrams above in a loop. `gap` should stay near the 50 ms period, `failsafe` should not rise, and
   `slow_sends` should stay 0. If it does not, tell us before keeping the relay on.
