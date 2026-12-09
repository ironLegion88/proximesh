# ProxiMesh

Distributed spatial networking and coordination for small embedded nodes. ESP32-S3 nodes form an ESP-NOW mesh; UWB ranging gives the vehicles their positions; a zone coordinator lets a demonstration car and a UGV share a zone, with motion permission that lapses on its own when the coordinator goes quiet. The vehicles compute their own positions, so no laptop is in the loop; a dashboard only observes.

Status: course demonstration build. Each component README records what has been checked on the bench and what has not; nothing here is a performance claim. The car runs wheels-off on the bench until its motion authorisation (G16).

## System

```
Qorvo anchors (3) ..UWB.. Qorvo tag --USB--> UGV Jetson (proximesh_ros) --USB--> UGV Glyph --+
BU03 lane reference ..UWB.. BU03 on the car --UART--> car Glyph ------------------------------+
                                                                                              |
                     relay nodes <--ESP-NOW mesh, channel 1--> zone coordinator <--------------+
                                         |
                                         +--> bridge node --USB--> dashboard (observer only)
```

- Nodes: Glyph S3 boards (ESP32-S3) running ESP-IDF v6.1.1 firmware from `apps/`.
- UWB: four Qorvo DWM3001CDK and two Ai-Thinker BU03-Kit, all on stock vendor firmware. The Qorvo kits range one tag on the UGV to three anchors (2-D); the BU03 pair gives the car a range to one lane reference, fused with its encoders along the route (ROUTE_1D).
- The UGV and its controller firmware live in a separate repository; its Glyph joins the mesh through a narrow mesh link, and its position comes from `platform/ros2/proximesh_ros` on its Jetson.

## Layout

| Path | Content |
|---|---|
| `apps/node/` | Mesh node firmware: relay and bridge roles, USB CLI, NVS settings |
| `apps/coordinator/` | Zone coordinator firmware |
| `apps/car/` | Demonstration car controller: motor safety, zone client, BU03 reader, own route position, lane reference calibration |
| `apps/common/` | Demonstration registration shared by the apps: node IDs, zone, route lines |
| `core/net/`, `core/coord/`, `core/loc/` | Portable C99 libraries: mesh, zone coordination, positioning and calibration; host-tested |
| `protocol/` | Wire codec (C99 and a Python mirror) with shared test vectors |
| `platform/esp-idf/components/` | ESP-IDF wrappers: `pm_wire`, `pm_net`, `pm_espnow` |
| `platform/arduino-bridge/` | Arduino-ESP32 leaf client for existing firmware such as the UGV controller |
| `platform/ros2/proximesh_ros/` | UGV position on the Jetson: Qorvo tag parsing, 2-D solve, anchor calibration, ROS 2 topics |
| `dashboard/` | Observer-only live dashboard (FastAPI, plain HTML/JS), serial or mock input, JSONL recorder |
| `host/` | BU03 setup helper, UWB parsers (`host/uwb/`), and the legacy v0.4 GUI and CLI |
| `hardware/pcb/node-carrier/` | Node carrier PCB, rev A (KiCad), designed, not yet fabricated |
| `firmware/ProxiMesh/` | Legacy v0.4 Arduino prototype, preserved |
| `docs/engineering/` | Specification, engineering context and the frozen master plan (`plan/`) |

`docs/engineering/REPOSITORY-MAP.md` has the full map and ownership rules; `START-HERE.md` and `AGENTS.md` are the entry points for contributors.

## Build and test

Portable code on the host (CMake 3.16+, a C99 compiler):

    cmake --preset host
    cmake --build --preset host
    ctest --preset host

This covers `protocol`, `core/net` and `core/coord`. `core/loc` and `apps/car/tests` build standalone; see their READMEs.

Firmware (ESP-IDF v6.1.1, target esp32s3), from the repository root:

    idf.py -C apps/node build
    idf.py -C apps/coordinator build
    idf.py -C apps/car build

Python parts (3.10+):
- `host/uwb` and `protocol/python` use the standard library only; their READMEs give the test commands.
- `dashboard/`: install `dashboard/requirements.txt`, then from `dashboard/` run `python -m proximesh_dashboard --mock` (or `--serial <bridge port>`) and test with `python -m pytest tests`. Optional Rerun recording: see `dashboard/README.md`.
- `platform/ros2/proximesh_ros`: see its README (runs with or without ROS 2).

Bench procedures: `apps/node/BENCH-CHECKLIST.md`, `apps/car/BENCH-CHECKLIST.md`, `host/uwb/BENCH-CHECKLIST.md`.

## Legacy v0.4 prototype

The original two-node Arduino prototype (desktop GUI and a firmware-enforced 2 m UWB transfer gate) is kept unchanged in `firmware/ProxiMesh/` and `host/`. Its instructions follow as they were written; they do not describe the system above.

This release extends the **working v0.3** two-node ESP-NOW file-sharing system.

**Core changes**

- Native Windows desktop GUI (`proximesh_gui.py`) that opens each ESP32 USB serial port *once* and keeps it open.
- 2.00-metre **firmware-enforced** UWB proximity gate on both nodes. **No fresh measurement / peer unavailable = deny.**
- Rechecks the gate before each outgoing file chunk and at the receiving node for BEGIN, DATA, END; discarded partial files if the range is lost during receive.
- GUI displays node status, peers, measured + raw distances, freshness, whether transfers are enabled, transfer progress, and errors.
- BU03-Kit query, distance read, and two-board role configuration from the GUI. Save live UWB readings to CSV.
- LCD redraws during long operations instead of relying on only the outer `loop()`. A persistent serial session reduces repeated CP210x-triggered resets.
- Direct CLI utility retained as fallback (`proximesh_host.py`).

### Hardware: unchanged from v0.3

| Device | Windows COM | Connection |
|---|---|---|
| ESP32 Node 1 (anchor-side) | **COM3** | ESP32 USB/CP210x to Windows |
| BU03-Kit Anchor | **COM12** | BU03 USB-C labelled **TTL** / CH340 |
| ESP32 Node 2 (tag-side) | **COM15** | ESP32 USB/CP210x to Windows |
| BU03-Kit Tag | **COM14** | BU03 USB-C labelled **TTL** / CH340 |

**Node 1 ESP32**: LCD I²C SDA=GPIO21, SCL=GPIO22; BU03 anchor **PA2 UART2 TX → ESP32 GPIO16 RX2**, and **BU03 GND → ESP32 GND**. Power ESP32 and BU03 separately by USB; do not connect two powered 3.3/5 V rails. A 5 V LCD I²C backpack needs proper SDA/SCL level shifting if it pulls the bus up to 5 V.

**Node 2**: same LCD-to-ESP32 I²C wiring. Tag BU03 needs power for ranging; ESP32 Node 2 learns the distance via ESP-NOW from Node 1. ESP32 Node 2 and tag BU03 need no signal wire for the current version.

**No router, batteries, microSD cards, or additional ESP-NOW accessories.** The BU03 TTL USB cables can remain plugged into the computer, but only the ESP32 COM ports are needed for ordinary transfers.

### Install

In PowerShell in the extracted folder (you can use the existing venv):

```powershell
py -m pip install -r host/requirements.txt
```

ESP32 firmware uses Arduino IDE, Espressif **Arduino-ESP32 3.x** board package, and the existing `LiquidCrystal_I2C` library that worked for v0.3.

1. Open **`firmware/ProxiMesh/ProxiMesh.ino`** in Arduino IDE.
2. Set `#define NODE_ID 1`, select ESP32 board and COM3, upload firmware to Node 1.
3. Set `#define NODE_ID 2`, select the second ESP32 board and COM15, upload firmware to Node 2.
4. **Flash both nodes:** UWB telemetry packet contents changed in v0.4. A mixed v0.3/v0.4 pair will not function correctly.
5. Close both Arduino Serial Monitors. Keep the BU03 anchor and tag powered, with the roles already configured.
6. Launch:

```powershell
py host/proximesh_gui.py
```

7. In the GUI, Node 1 defaults to **COM3**, Node 2 to **COM15**. Click **Connect** on each. A short interruption *on initial connection* can still occur due to USB-UART driver reset behavior. The GUI keeps both ports open thereafter, avoiding repeated resets during every command.
8. If UWB measurements are valid, both cards should show a distance and **WITHIN 2 M · TRANSFER ENABLED** when the devices are near.
9. Click **Send file →** in the source node card, choose a file (maximum **128 KiB**), and let the node send it over ESP-NOW. Click **Download ↓** in the receiving node card to save the result to the PC. This final receiver-to-PC download uses USB serial and is **not** subject to the 2 m *node-to-node* proximity gate.
10. Use **Record CSV** to save periodic proximity measurements for your research work.

#### BU03 operations in the same GUI

The **BU03-KIT TOOLS** row defaults to **COM12** (anchor) and **COM14** (tag):

- **Query anchor / Query tag:** read AT mode/configuration without changing them.
- **Read range:** execute the anchor's `AT+DISTANCE` once.
- **Configure roles...:** asks for confirmation, saves anchor/tag settings, waits for each reboot, verifies configuration. Do not use while transferring files.

The separate `bu03_config_windows.py` is provided as a troubleshooting fallback if desired.

### 2-metre rule — exactly what is guaranteed

The gate is based on the **most recent usable UWB measurement**, not perfect geometric truth:

- Both nodes require a live discovered ESP-NOW peer and a usable UWB measurement no older than **1.6 seconds**.
- The anchor checks **both** its latest raw ranging value and its filtered distance against **2,000 mm**. The tag checks both readings forwarded by the anchor over ESP-NOW.
- At file start, the sender and receiver independently check the gate.
- During transfer, the sender checks before each chunk and the receiver checks every BEGIN/DATA/END packet. An out-of-range/stale condition aborts and removes the partially received file. A clear `SERIAL_SEND_DONE FAIL OUT_OF_RANGE` response is returned where possible.
- The GUI disables the **Send file** button if its latest status shows disallowed, but **the firmware is authoritative**, so the rule also applies if someone bypasses the GUI and manually sends `PC_SEND`.
- The gate can respond only as quickly and accurately as the UWB measurements and telemetry allow. Small measurement errors, filtering, frame validity, and transient propagation delay mean a physical *exact* 2.000 m cutoff cannot be guaranteed. The project does **not** provide safety-critical or security-grade proximity enforcement. Verify readings against an independent distance measurement before using the gate.

**Compatibility note:** The UWB UART parser retains the v0.3 factory-firmware frame assumptions and its permissive checksum setting (`UWB_STRICT_CHECKSUM=false`), which was intended for bring-up. If you plan to use these readings as research ground truth or as a security boundary, verify the frame format and checksum on your exact firmware first, then enable strict validation. Do not claim that a plausible but unverified frame proves the physical distance.

### Diagnosing apparent LCD/peer dropouts

**Problem A: serial port resets.** Opening/closing a CP210x serial port can momentarily change DTR/RTS, resetting an ESP32 on some dev boards. The original command-line utilities reopened the COM port on *every operation*, hence discovery and LCD briefly started over. The GUI keeps the serial port open for the full session. pyserial requests inactive DTR/RTS before opening, but USB-UART/Windows can still produce a transient on first connection. The remedy for the final hardware revision is appropriate reset/auto-program circuitry, not aggressive software polling.

**Problem B: LCD appears frozen during file send.** v0.3 refreshed LCD only from the top-level `loop()` (or status changes). Long serial/file-transfer operations block that path. v0.4 refreshes LCD in the background service routine and services ESP-NOW/UWB while serially downloading a file.

**Problem C: peer disappears temporarily.** v0.3 used a 10 s peer heartbeat timeout; a brief flicker suggests reboot/reconnection rather than a genuine peer timeout. Look for `BOOT NODE=...` in the firmware log if diagnosing resets. The app keeps one persistent serial connection per ESP32.

### Manual commands (only if you need to debug)

Use Arduino Serial Monitor at **115200 baud** on an ESP32 COM port (close the GUI first):

```text
PC_STATUS          # single-line machine-readable status, peer/distance/gate
PC_INFO            # peer MAC and discovery diagnostics
PC_DISTANCES       # raw/filtered UWB diagnostics
PC_UWB_BYTES       # recent anchor UART bytes
PC_UWB_RAW ON      # optional hex debugging
PC_UWB_RAW OFF
PC_HELP
```

For binary file transfers, use the GUI or the included `proximesh_host.py` utility. Example fallback commands:

```powershell
py host/proximesh_host.py --port COM3 send 2 hello.txt --progress
py host/proximesh_host.py --port COM15 get --output received_node2.bin
```

**Do not open the GUI, Arduino Serial Monitor and another utility against the same COM port at the same time.**

### Reproducible tests

1. **1.0 m:** Move BU03 boards to ~1 m, wait for fresh readings; both cards show enabled, then transfer a small file from Node 1 to Node 2; download it and compare SHA-256 hashes.
2. **2.5–3.0 m:** Move boards beyond 2 m and wait for fresh readings; GUI's send button disables. Try a direct `PC_SEND` command with a terminal/CLI (with GUI disconnected) and confirm firmware returns `OUT_OF_RANGE`.
3. **Unknown/stale:** Switch off the anchor BU03; after the freshness timeout the send button disables and the firmware denies new files.
4. **During transfer:** Begin with both boards around 1 m, then move to >2 m while sending a file near the 128 KiB limit. The transfer should fail, and the receiving node should not retain the incomplete file. The boundary may not be detected if the entire file finishes before a new UWB observation arrives; repeat with a longer operation or obstruct signal to cause freshness expiry.
5. **Two directions:** Repeat with Node 2 as sender; enforcement must apply in both directions.
6. **Repeated GUI interactions:** Refresh status, send, download multiple times. The nodes should not reboot every time; only initial GUI connect may cause a one-time USB serial reset.

#### Known limitations

- Two nodes only; no k-NN beyond the trivial 1-neighbor case; no multi-hop routing yet.
- The UART frame interpretation and checksum are not cryptographic, and there is no ESP-NOW authentication. An attacker can spoof telemetry; this is not a secure proximity access-control system.
- File size limited to 128 KiB and one received file (`/received.bin`) stored in LittleFS.
- No resumable transfer and no cancellation handshake yet. Transfers abort on distance loss, serial timeout or packet failure.
- One client request at a time per USB port; the GUI's background worker makes UI responsive but serial operations on one node remain serialized.
- Energy/battery and UWB sampling trade-off experiments are future work.

### Development verification

Python modules are syntax checked and the GUI is smoke-tested using a virtual display and mocked serial package. Actual ESP32 firmware compilation and hardware/ranging validation require your Arduino toolchain and connected boards. Do not interpret software-only tests as proof of the 2 m gate's physical accuracy.

### Offline source checks (developer-oriented)

To test the Python send/download protocol without hardware:

```powershell
py -m unittest discover -s tests -v
```

The included test suite exercises the GUI's status parser, firmware-distance-denial preflight, binary serial chunk handling, and exact binary file retrieval. ESP32 firmware syntax was also checked in a local C++ interface-stub environment, **not** by compiling a real Arduino-ESP32 build; successful flashing must be confirmed locally.
