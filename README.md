# ProxiMesh v0.3 — Two-Node BU03-Kit UWB Integration

This folder contains a **drop-in integration for your locally working v0.2 firmware**, rather than replacing the file-transfer code you already validated.

## Contents

- `ProxiMesh_ESPNow/ProxiMesh_UWB.h`: UWB UART2 framing, distance filtering, staleness, reporting, and LCD display helpers
- `apply_v03.py`: validated patcher that backs up and updates the working v0.2 `.ino`
- `uwb_status.py`: PC tool to query current distance, inspect UART statistics, and record CSV measurements
- `requirements.txt`: Python dependencies
- `test_patch.py`: integration-patcher regression tests

## Key concept

**Node 1 = ESP32 + BU03-Kit anchor**, **Node 2 = ESP32 + BU03-Kit tag**. ESP-NOW handles file transfer and distance reports. UWB factory firmware measures the physical range. The tag learns the computed range over ESP-NOW from the anchor.

### This is not yet symmetric/distributed UWB ranging

Ai-Thinker factory TWR requires anchor/tag roles. Only the anchor's UART2 ranging output is directly connected to its ESP32, while the tag ESP32 receives proximity updates over ESP-NOW. Later firmware can implement custom peer-initiated ranging.

## 1. Hardware wiring

Retain v0.2 ESP32-WROOM + 1602A I2C LCD wiring:

| LCD | ESP32 node 1 | ESP32 node 2 |
|---|---|---|
| SDA | GPIO 21 | GPIO 21 |
| SCL | GPIO 22 | GPIO 22 |
| GND | GND | GND |
| VCC | Proper LCD supply | Proper LCD supply |

**CAUTION:** 5 V I2C pull-ups need a bidirectional level shifter. ESP32 pins are not 5 V tolerant.

BU03 connections:

| Link | Anchor / Node 1 | Tag / Node 2 |
|---|---|---|
| UWB data | BU03-Kit PA2 (USART2_TX) -> ESP32 GPIO16 (RX2) | None required |
| Ground | BU03-Kit GND -> ESP32 GND | BU03-Kit GND -> ESP32 GND |
| BU03-Kit power | USB-C powered independently | USB-C powered independently |
| ESP32 power/program | ESP32 USB to PC | ESP32 USB to PC |

No ESP32 TX-to-UWB connection is required. Do NOT connect the BU03's 3V3 or 5V power pin to ESP32 while both boards are USB-powered. The BU03 PA2 is a 3.3V logic output (verify your board's actual marking). The BU03's **TTL-labelled USB-C** accesses the *AT command* UART (UART1), whereas **PA2** is the UART2 *ranging data* output.

Use USB-C to power both BU03-Kits. A suitable powered USB hub may be needed for four powered boards.

## 2. Configure the BU03 factory firmware, before connecting GPIO16

Use the BU03-Kit connector labelled **TTL** (CH340 USB-to-UART) for AT configuration. Serial settings: **115200 baud, 8-N-1, CR+LF endings**. Configure the kits **one at a time** and wait for an `OK` response after each command. `AT+SAVE` saves configuration and may reboot the board.

**BU03-Kit on ESP32 Node 1 — ANCHOR:**

```text
AT
AT+SETUWBMODE=0
AT+SETCFG=0,1,1,1
AT+SAVE
```

**BU03-Kit on ESP32 Node 2 — TAG:**

```text
AT
AT+SETUWBMODE=0
AT+SETCFG=0,0,1,1
AT+SAVE
```

The UWB ID `0` on both kits is intentional; it is **not** the ProxiMesh ESP32 node ID. `1` as the third field of `AT+SETCFG` selects **UWB channel 5**, not ESP-NOW channel 6. The two radios operate in different frequency bands.

Validate the pair **before attaching ESP32 UART**: with both kits powered, move them apart in line of sight. The anchor's onboard OLED should show its tag distance. On the anchor TTL AT UART, `AT+DISTANCE` may report a line like `distance: 0.340000`. If the kit OLED does not update, verify role, channel, line of sight, and firmware before integration.

## 3. Patch your original working v0.2 sketch

1. Close Arduino IDE/Serial Monitor.
2. Copy `ProxiMesh_UWB.h` to the **same folder as your working `ProxiMesh_ESPNow.ino`**.
3. Back up that folder elsewhere too, especially if you've customized the sketch.
4. Run the patcher and give it the exact path to your working `.ino`, e.g. on Windows:

```powershell
python apply_v03.py "D:\Ashoka\Monsoon 2026\Embedded Systems\Mid-term\proximesh_poc_v0.2\ProxiMesh_ESPNow\ProxiMesh_ESPNow.ino"
```

If successful, this creates `ProxiMesh_ESPNow.v02_backup.ino.txt` next to the sketch and updates the `.ino`. If it says `expected 1 match, found 0`, **do not force the patch**: your local v0.2 differs from the previous code version and the exact code should be reviewed.

5. Keep `#include <esp_mac.h>` if you previously added it to fix the MAC API build problem. The patch does not remove it.
6. Compile with **Arduino ESP32 board package 3.x** and the same `LiquidCrystal_I2C` library that works for v0.2.
7. Flash ESP32 node 1 with `#define NODE_ID 1`.
8. Flash ESP32 node 2 with `#define NODE_ID 2`.
9. Keep ESP-NOW on the existing channel 6 on both boards.

## 4. Verify range readings

Connect the anchor BU03-Kit PA2 to ESP32 Node 1 GPIO16; join GNDs. Power all four boards.

Use `PC_DISTANCES` through the ESP32's USB serial port (not the BU03 USB port). Example:

```powershell
python uwb_status.py --port COM3 --count 10 --interval 1
python uwb_status.py --port COM4 --count 10 --interval 1
```

Expected once UWB ranging has started:

```text
SERIAL_UWB ROLE=ANCHOR FRESH=1 DIST_M=1.230 AGE_MS=87 SOURCE=UART2
SERIAL_UWB_DIAG UART_BYTES=... GOOD_FRAMES=... BAD_FORMAT=... BAD_CHECKSUM=... RAW_MM=...
SERIAL_UWB_DONE
```

On the tag ESP32:

```text
SERIAL_UWB ROLE=TAG FRESH=1 DIST_M=1.230 AGE_MS=... SOURCE=ESPNOW
```

Both LCDs show something like `N2: 1.23m P1` while idle. Moving the boards should change the displayed distance; no router is needed.

### Optional CSV logging

```powershell
python uwb_status.py --port COM3 --count 0 --interval 1 --csv uwb_measurements.csv
```

Move the boards in measured steps (e.g. 1m, 2m, 3m). Record **ground truth separately**; the instrument reports its own estimate, not an externally verified reference.

### Serial commands added by v0.3

- `PC_DISTANCES` → fresh/stale state, distance in m, frame diagnostics
- `PC_UWB_RAW ON` → periodically prints an incoming 37-byte UWB frame as hex on Node 1
- `PC_UWB_RAW OFF` → disables those diagnostics

All existing v0.2 host-utility commands remain unchanged (`PC_INFO`, `PC_SEND`, `PC_GET`). The v0.2 Python host file does **not** need modification for file transfer.

## 5. How the UART2 adapter works

The BU03-Kit's factory UWB firmware uses a small binary data frame:

| Field | Bytes | Description |
|---|---:|---|
| `0xAA` | 1 | Frame start |
| Length | 1 | Documented inconsistently; often `0x25` (37 bytes) |
| Version | 1 | Usually `0x01` |
| Range values | 32 | Eight 32-bit little-endian values, slot 0 through slot 7 |
| Checksum | 1 | Vendor describes additive checksum |
| `0x55` | 1 | Frame end |

v0.3 uses the first 32-bit field (anchor index 0), interprets it in **millimeters**, filters it and forwards the result over ESP-NOW to Node 2. It rejects out-of-range values and marks measurements stale after 4 seconds.

**Firmware compatibility caveat:** The exact transmitted checksum and length-byte convention vary or are incompletely specified in public documentation. The adapter accepts both `0x23` and `0x25` length bytes and, by default, records checksum mismatches without rejecting structurally valid frames. This is intentional for initial bring-up. After inspecting genuine frames, set `STRICT_CHECKSUM = true` in the header with the confirmed checksum convention. Until that point, UART2 frame integrity is **not independently verified**.

If a BU03-Kit has a different factory firmware/protocol, inspect the UART bytes before adjusting the decoder. Never display values inferred from unsupported layouts as if they are measured distances.

## 6. Test file transfers again

Node 1's ESP32 can still send a file to Node 2 using your working v0.2 host script, e.g.:

```powershell
python proximesh_host.py --port COM3 send 2 hello.txt --progress
python proximesh_host.py --port COM4 get --output received_from_node2.bin
```

Also test Node 2 -> Node 1. The ESP-NOW file-transfer protocol is unchanged; the new `MSG_UWB_DISTANCE = 7` is telemetry only. During a long, blocking serial transfer, the anchor services UART periodically but distance forwarding may momentarily pause; it resumes afterward.

## 7. Troubleshooting

| Symptom | What to check |
|---|---|
| BU03 anchor OLED has no distance | Configure anchor/tag as above, same UWB channel, correct roles, clear line of sight |
| `GOOD_FRAMES=0`, `UART_BYTES=0` | BU03 PA2 to ESP32 GPIO16, common GND, UWB powered, UART2 output enabled |
| `UART_BYTES>0` but no valid frames | Check UART baud (115200), factory firmware, and enable `PC_UWB_RAW ON` |
| `GOOD_FRAMES>0`, `RAW_MM=0` | Factory output has no valid reading for slot 0; confirm UWB IDs/configuration |
| `RAW_MM` unexpectedly huge | Confirm byte order, data format, firmware version; compare to anchor OLED |
| `BAD_CHECKSUM` grows | Inspect raw frames. Checksum formula may differ; do not claim UART integrity verification yet |
| Node 1 gets range, Node 2 says stale | ESP-NOW peer 2 not discovered or new message type is not included in receiver |
| LCD shows `UWB:--` | No *fresh valid* reading; query `PC_DISTANCES` |
| Existing file transfer fails | Compare against your saved v0.2 sketch; only the new telemetry message and UWB polling should have changed |
| Python says COM port busy | Close Arduino Serial Monitor or another Python serial client |

## 8. Limits and next milestones

This version uses a single UWB pair and fixed anchor/tag roles; thus k-NN is trivial (`k=1`), and physical proximity is measured independently of ESP-NOW RSSI. A real 3+ node distributed k-NN implementation should be developed after adding a third UWB node and deciding whether to use factory firmware or direct DW3000 driver control.

### References

- Ai-Thinker BU03-Kit specification: https://aithinker-static.oss-cn-shenzhen.aliyuncs.com/docs/_media_old/bu03-kit_v1.1.0_specification_20240905_en_1_.pdf
- Ai-Thinker BU03-Kit software/TWR guide: https://bbs.ai-thinker.com/forum.php?mod=viewthread&tid=46215
- Ai-Thinker BU03-Kit hardware/serial frame guide: https://bbs.ai-thinker.com/forum.php?mod=viewthread&tid=46196
- Independent UART2 frame illustration (third party): https://forum.core-electronics.com.au/t/connect-the-uwb-using-a-esp32-dev-board-and-arduino-ide/23711
