# apps/node: mesh relay and bridge

ESP-IDF application for the fixed ProxiMesh nodes (Glyph ESP32-S3). Every node runs `pm_net` on ESP-NOW and
relays frames for the others. A node in the bridge role also writes every frame it accepts to the host over the
native USB port (COBS-framed `MESH_FRAME` records, IF-WIRE 4.7), which is how the dashboard sees the mesh.
Role, node ID, channel and network ID are stored in NVS (namespace `proximesh`) and set from the USB CLI
(`help` lists the commands). The bench procedure is in [BENCH-CHECKLIST.md](BENCH-CHECKLIST.md).

Build, from the repository root: `idf.py -C apps/node set-target esp32s3 build`.

## Allowed-link lists

The ESP-NOW range is much larger than a lab room, so every board hears every other board and a physical line
or ring cannot be laid out. The allowed-link list emulates distance in software. Each node keeps a list of node
IDs whose transmissions it accepts at the link layer. The list is checked against the `tx_node` field of the
frame header, the transmitter of the current hop, not against the origin. A frame from any other transmitter is
dropped before neighbour, route and duplicate processing, so that transmitter never becomes a neighbour and no
route runs through it. The bridge applies the same rule before it forwards a frame to the host.

| Command | Effect |
|---|---|
| `links` | shows the list in effect |
| `links all` | empty list: every transmitter is accepted (the default, equal to the behaviour without the feature) |
| `links 2,3` | accepts only nodes 2 and 3 (at most 16 IDs, 1 to 239); `set links 2,3` is an alias |

The list is saved in NVS (key `links`, text form) and applied at once and at every boot. A stored list that
cannot be parsed is reported and ignored. The coordinator (`apps/coordinator`) and the car (`apps/car`) accept
the same `links` command on their consoles and use the same NVS key. The UGV runs foreign firmware without a
filter, so it hears the whole room.

## NEIGHBOR_REPORT

Every node, the coordinator and the car broadcast a `NEIGHBOR_REPORT` (type 0x02, STATE class) every 2 s with
`hop_limit` 4, so a report from the far side of the ring reaches the bridge through the relays. Each entry
holds `node`, the smoothed RSSI (`rssi_ewma_dbm`, -128 if unknown), `pdr_q8` (HELLO delivery ratio over the
last 16 periods, 255 = 1.0, 0 = unknown), `age_ms` since the neighbour was last heard and `hops`: 1 for a live
direct neighbour, 2 or more for a routing-table entry. The bridge does not hear its own transmissions, so it
copies its own report to the host. The dashboard draws the live topology from these reports.

## Emergency-stop button

Any node can be the e-stop node. With the button on, a press of BOOT (GPIO0) sends a `COMMAND` STOP (type 0x34,
opcode 1, reason EMERGENCY_BUTTON) to every node (dst and target 255) with `hop_limit` 6, lifetime 2 s, CONTROL
class, three copies 150 ms apart carrying one `command_id`. The press fires once it has read pressed for 30 ms;
holding it longer sends nothing more, and a button held at boot or when the feature is switched on fires only
after a release.

| Command | Effect |
|---|---|
| `set estop on` / `set estop off` | switches the button on or off at once and saves it (NVS key `estop`, default off) |
| `estop` | shows on/off and the firings, copies sent and send failures since boot |
| `estop fire` | sends exactly the same STOP as a press, logged the same way; refused while the button is off |

Each firing logs `estop: FIRED by BOOT button|console ...` and each copy `estop: STOP cmd <id> copy <n>/3 sent ...`
on the USB link (LOG records in the bridge role) and on UART0; the status line ends with `estop=on|off`.

Receivers act on one command once. The coordinator (`apps/coordinator`) latches a hold: every ZONE_STATUS
carries `run_enable` 0 and no GRANT leaves until it is cleared on the coordinator itself (BOOT held 2 s, or
`resume` on its console; `estop` there shows the latch). The latch survives a coordinator restart. The car
(`apps/car`) stops, latches FAULT_ESTOP and disarms; it moves again after `arm` and a fresh `run_enable`. The UGV
holds while `run_enable` is 0. No message clears a stop.

## Recommended demonstration topology: a ring

With the node IDs below (the fixed nodes are assigned freely; 6, 7 and 30 follow
`apps/common/demo_registration.h`), the lists form a ring in which the loss of any single relay reroutes
traffic:

```
        B ---- R1
        |       |
        R2      C ---- car (6), UGV (30)
        |       |
        F ------+
```

| Node | ID | Console command |
|---|---:|---|
| Bridge B | 1 | `links 2,3` |
| Relay R1 | 2 | `links 1,7` |
| Relay R2 | 3 | `links 1,4` |
| Far node F | 4 | `links 3,7` |
| Coordinator C | 7 | `links 2,4,6,30` |
| Car | 6 | `links all` (default) |
| UGV | 30 | no filter (foreign firmware) |

Traffic from B to C takes B, R1, C (2 hops); if R1 stops, the route moves to B, R2, F, C (3 hops) once B has
dropped R1, which takes up to the neighbour timeout (3.5 s) plus one report period. The coordinator talks to the
car and the UGV directly. The car and the UGV keep `all`, so their own reports list every board they hear, and
their reports are not a reliable picture of the ring; neither relays frames, which keeps them from bridging the
ring through themselves (the car app sets `forward = 0`, the UGV firmware has no relay). The coordinator and every
node forward frames for others.

The lists are an emulation: the topology on the dashboard is produced by configuration, not by the room, and the
dashboard labels it as emulated. Without the lists (`links all` everywhere) the same boards form a single-hop mesh.
