# Adding the ProxiMesh relay to `jetson/teleop.py`

For the UGV repository's maintainer. `jetson/teleop.py` opens the UGV controller Glyph's USB-C serial port, and two
programs cannot open one port. The ProxiMesh package (`proximesh_ros`) needs the same port to hand the UGV's UWB
position to the Glyph's mesh link, so teleop carries that traffic for it over loopback UDP. The change to
`teleop.py` is one copied file and four lines.

Line numbers below are from `origin/main` at commit `ca96e09` ("feat(jetson): terminal teleop with a TUI and
on-demand Rerun recording"). If `teleop.py` has moved on, look for the function names.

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
- Fail-safe: nothing in the module raises into teleop. The datagram thread catches every error and counts it; if its
  port is in use or the loopback is unavailable the relay switches itself off and logs one warning; `feed` makes one
  non-blocking UDP send and never waits. Standard library only, Python 3.8 or later.

## Steps

1. Copy `platform/ros2/proximesh_ros/integration/teleop_mesh_relay.py` from the ProxiMesh repository to
   `jetson/teleop_mesh_relay.py`, next to `teleop.py` (vendoring a copy is fine; it is one self-contained file).
   Nothing to add to `requirements.txt`.

2. In `Rover.__init__` (line 186), add before the `threading.Thread(target=self._run, ...)` line (line 199), so the
   reader thread always finds the attribute:

   ```python
           self.mesh_relay = None   # ProxiMesh relay, set in main()
   ```

3. In `Rover._handle` (line 291), call `feed` for every parsed JSON message, right after the `except ValueError:`
   `return` (line 299) and before `t = m.get("t")` (line 301):

   ```python
           if self.mesh_relay is not None:
               self.mesh_relay.feed(m)   # forwards only {"t":"mesh"} messages; never raises
   ```

   Teleop's own handling is untouched: it already ignores a `t` it does not know, so `mesh` messages did nothing
   before and do nothing now.

4. In `main()` (line 887), right after `rover = Rover(...)` (line 915):

   ```python
       from teleop_mesh_relay import TeleopMeshRelay
       rover.mesh_relay = TeleopMeshRelay(rover.send, log=log)
   ```

   `rover.send` already returns `False` when the board is unplugged, and `log` is teleop's `Log` (called as
   `log(msg, level)`). Teleop's drive loop (`Teleop.tick`) is not involved. Add `--no-mesh-relay` to the arguments
   if you want an off switch; the default can be on.

5. On quit, in the `finally:` block of `main()` (line 926), as its first line, before the stop and disarm sends:

   ```python
           rover.mesh_relay.stop()
   ```

   `stop()` is idempotent and does not raise. (`teleop.py` ends with `os._exit(0)`, so the daemon thread would die
   anyway; stopping it first just means no mesh traffic interleaves with the stop and disarm.)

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

## What you will see

- teleop's Rover link carries `{"t":"mesh","op":"pos",...}` about 5 times per second and `{"t":"mesh","op":"status"}`
  twice per second while `proximesh_ros` runs; nothing while it does not.
- The board's reply to `status` is a `{"t":"mesh","op":"status",...}` line (about 400 bytes: `permit`, `held`, `zs`,
  `cnt`, `pos_age`); teleop's handler ignores it as before.
- `rover.mesh_relay.stats()` returns the counters: `rx`, `sent`, `bad`, `rate_dropped`, `disconnected`,
  `send_errors`, `fed`, `reply_sent`, `reply_dropped`, `listening`, `error`. You could show them in the log panel.

## Testing

`teleop.py` at `ca96e09` has no simulated board, so test in two stages.

1. Without teleop, the Glyph or the tag, from the ProxiMesh repository (stop teleop first, or pass other ports):

   ```
   cd platform/ros2/proximesh_ros && PYTHONPATH=. python integration/relay_selftest.py
   ```

   It runs the relay with a printing `send` that answers `status` like the Glyph, against the package's relay link,
   and ends with `OK`. The unit tests (`test/test_relay.py`) cover malformed, oversized and rate-limited datagrams.

2. With teleop and a real Glyph (no motors needed, nothing arms): start `teleop.py --no-camera`, then from another
   shell send a position and a status request by hand:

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
