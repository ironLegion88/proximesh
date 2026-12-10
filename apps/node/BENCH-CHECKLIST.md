# Node bench checklist: multi-hop relay and bridge stream

Needs three or more Glyph S3 boards (four to see three hops), each on USB power, and a PC with
a serial terminal (relay boards) and Python with `pyserial` (bridge board). Nothing here needs
the UGV; keep every node on the same Wi-Fi channel (default 1).

Flash each board from the repository root (ESP-IDF v6.1.1, adjust the port):

    idf.py -C apps/node -p COMx flash

Console logs go to UART0 (header pins). The USB port is the host link, so nothing prints on it
until the CLI is used. On a relay board open it with any terminal (baud is ignored) and type `help`.

## 1. Provision each board (once)

On every board over USB, one at a time:

    set node_id 1        (use 1, 2, 3, 4 ... a different ID per board)
    set role relay       (board 1 will be changed to bridge in step 4)
    set channel 1        (must be the same on all nodes, and equal to the UGV channel when it is present)
    reboot

`status` prints `id=... role=... ch=...`. A node whose ID was never set derives one from its MAC and
`help` says it is not provisioned.

## 2. Neighbour discovery

Place the boards in a line so that only adjacent ones hear each other (separate them until `neighbors` on
an end board lists one neighbour). With all boards powered, wait 5 s and run `neighbors` on each:

- end boards list one neighbour, middle boards two, with `pdr` near 100%
- unplug a middle board: its neighbours drop it within about 4 s; replug: it returns within about 3 s

If every board hears every other board (small desk), multi-hop cannot be shown: increase distance
or insert an obstacle until the line holds. With flooding, a frame reaching a board directly also
shows `hops=0`.

## 3. Multi-hop relay, no duplicates

On the first board of the line (id 1), with the last board (id N) in range only of its neighbour:

    flood 4        (broadcast ping, hop limit 4)

Expected on board N's terminal: one `rx type=0x7e from=1 hops=N-2 ...` line (hops counts relays), and
no second line for the same flood. On the middle boards: one line each with smaller hops.
Repeat `flood` ten times; each board must print exactly ten lines. `status` on a middle board shows
`dup` rising (the relay hears its neighbours' copies) while `dlv` equals ten.

Hop limit: `flood 2` must not reach board 4 of a four-board line.

Reliable unicast with ACK:

    ping N

Expected on board 1: `ping N sent id=...` then `cmd ... acked (status 0)` within about 100 ms.
Board N prints one `rx type=0x7e` line. Cover the destination (power it off): board 1 reports
`cmd ... expired without ack` after 5 s.

Recovery: in a layout with two relay paths, power off the relay in use during repeated `ping N`
commands; pings keep being acked through the other relay, and on the failed pings `status` shows `tx` retries.

## 4. Bridge stream

Reprovision one board as the bridge, then reboot it:

    set role bridge
    reboot

Close the terminal and run on the PC (venv with pyserial):

    python apps/node/tools/pm_bridge_dump.py COMx

Expected: a `TELEM` line once a second (`node`, `roles=0x03`, `ch`, `nbrs`, uptime, counters), and
a `MESH` line for every mesh frame the bridge hears (HELLOs every second from each neighbour, plus
the `flood`/`ping` traffic started on other boards) with `type`, `origin`, `tx_node`, `hop_count`,
`rssi`, and no `bad record` lines. Commands can still be sent:

    python apps/node/tools/pm_bridge_dump.py COMx --cmd "status"
    python apps/node/tools/pm_bridge_dump.py COMx --cmd "set role relay"    (then reboot)

Unplug and replug the USB cable: the node keeps relaying while no host is attached.

## 5. Emergency-stop button

Any node can be the e-stop node: its BOOT button then sends a COMMAND STOP to every node. It is off by
default. On the chosen board's USB console:

    set estop on         (applies at once and is stored; `set estop off` turns it off)
    estop                (shows on/off and the firings since boot)

A short press of BOOT (or `estop fire` on the console, which sends exactly the same STOP and refuses
while the button is off) logs on the host link:

    estop: FIRED by BOOT button t=... ms: STOP to every node, cmd 2a51, 3 copies 150 ms apart, hop limit 6
    estop: STOP cmd 2a51 copy 1/3 sent t=... ms seq=...
    estop: STOP cmd 2a51 copy 2/3 sent ...
    estop: STOP cmd 2a51 copy 3/3 sent ...

The press fires once it has been held 30 ms; holding it longer sends nothing more, and the next press
needs a release. A button held at boot or when `set estop on` is typed fires only after a release.
On a bridge board the same lines arrive as LOG records. With a coordinator on the mesh, its console
shows `D <ms> ESTOP LATCH origin=<this node> ... reason=EMERGENCY_BUTTON` and then `ESTOP COPY` for
the other copies; clear it on the coordinator (BOOT held 2 s or `resume`). The `status` line ends
with `estop=on`; `estop` shows the firings, copies sent and send failures.

## 6. Record

Note board IDs, positions, hop counts and counts of `rx` lines per flood, and the `status` output
of each board at the end. Report any board whose `dlv` is not equal to the number of floods sent.

## Not covered by this image

The TFT status screen and buttons are deferred (the display controller and pins are only proposed
in IF-HARDWARE); the status line printed every 5 s on the relay's USB text console replaces it.
