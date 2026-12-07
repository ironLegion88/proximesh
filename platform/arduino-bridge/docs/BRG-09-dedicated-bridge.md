# BRG-09 design note: dedicated bridge on a spare Glyph ESP32-S3

Status: design only. Nothing here is implemented or flashed. It is the fallback if the in-firmware leaf
(`glyph_mesh` in the UGV firmware) cannot meet the no-regression gate (IF-UGV-LINUX-ROS section 5), or if the
UGV maintainer does not accept the branch. No ESP32-C6 is available, so the bridge runs on a spare Glyph S3.

## Role

A separate board that is on the mesh channel and on the Jetson's USB port, and nothing else. The UGV controller
is untouched. The bridge relays whole IF-WIRE frames between ESP-NOW and the Jetson and holds no coordination
logic. Motion permission for the UGV then reaches the vehicle through the Jetson's existing command path, as the
UGV planner's decision, not through the bridge.

## Reuse

- `platform/arduino-bridge` as is: `pm_wire` for the serial framing (COBS, CRC-16, link types
  MESH_FRAME, BRIDGE_STATUS, HOST_TELEMETRY, LOG are already in the codec), `EspNowLeaf` for the radio,
  `Dedup` and the frame validation for ingress. The bridge is the same library with a different sketch.
- The bridge envelope (IF-WIRE 4.7: sender MAC, receive timestamp, channel) is not in pm_wire yet; it is the
  one codec addition BRG-09 needs, together with its vectors.

## Differences from the in-firmware leaf

| Point | In-firmware leaf | Dedicated bridge |
|---|---|---|
| Wi-Fi channel | follows the UGV's Wi-Fi, which moves (station follows the router, soft-AP default 1, scans hop) | fixed by configuration, no Wi-Fi association, no scans: one channel for the whole session |
| Receive mode | frames of this node only (dst filter) | promiscuous at the application level: forwards every valid frame to the Jetson, filters only by `net_id` and duplicates |
| Host link | none (acts locally) | USB-Serial/JTAG CDC on the spare Glyph, COBS+CRC binary framing at 921600 or native USB speed, no UGV JSON protocol, no multiplexing |
| Failure domain | shares a CPU, radio and Wi-Fi stack with the motor controller | separate board; a crash or flood cannot reach the motors |
| Zone enforcement | optional local hold in the 1 kHz motor task | none on the board; the Jetson planner gates motion upstream |

## Proposed behaviour

1. At boot it reads the mesh channel from non-volatile configuration (set once by a provisioning command),
   calls `esp_wifi_set_channel` itself (allowed here because the board has no other Wi-Fi role), starts
   ESP-NOW and registers the broadcast peer.
2. Ingress: the receive callback copies to the ring; the loop validates (net, hop, expiry, duplicates) and writes
   each frame as a MESH_FRAME serial record with the envelope. Overload drops oldest STATE frames first and counts
   drops in BRIDGE_STATUS (1 Hz).
3. Egress: MESH_FRAME records from the Jetson are validated (length, magic, `tx_node` equals the configured
   bridge identity) and broadcast. A token-bucket limit bounds the rate; there is no way to address the radio
   configuration from the host except a `set_channel` HOST_CMD that is refused while a lease is outstanding.
4. The Jetson transport adapter (LNX-05) sees the same MESH_FRAME interface for this bridge and for the
   in-firmware path, so switching between them is configuration.

## Work to do when it is needed

- Add the bridge envelope to `protocol/pm_wire` with vectors (C and Python).
- Sketch (about 200 lines) on top of this library: provisioning, ingress, egress, status.
- Host harness that round-trips frames against a second Glyph running `LeafMinimal` (BRG-06 style test).
- Flash approval and a channel decision recorded with the mesh lane (BRG-10).

## Risks

- A second radio on the mesh channel adds one more receiver but no relay unless it forwards; whether the Jetson
  should be a one-hop leaf or a relay is a networking-lane decision.
- The Jetson to UGV path is unchanged, so the coordinator's `run_enable` must be mapped to a command the UGV
  already accepts (stop/disarm); that mapping belongs in the Jetson adapter and is out of scope here.
