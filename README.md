# ProxiMesh v0.3 — Two ESP32-WROOM Nodes + Two Ai-Thinker BU03-Kits

This is a **standalone single-sketch firmware**; you do **not** need the older patcher/header to build it. It uses the previously working v0.2 protocol for `PC_INFO`, `PC_SEND`, `PC_GET` and adds UWB distance telemetry/diagnostics.

**No router, battery, microSD, ESP32-S3, buttons, or extra hardware is required.** The 1602A LCD and USB serial interface from v0.2 remain in use.

## 1. What connects to what

| Hardware | Node 1 — anchor | Node 2 — tag |
|---|---|---|
| MCU | ESP32-WROOM dev board | ESP32-WROOM dev board |
| LCD SDA | GPIO21 | GPIO21 |
| LCD SCL | GPIO22 | GPIO22 |
| BU03-Kit | factory TWR ANCHOR | factory TWR TAG |
| BU03-Kit UART2 PA2 (TX) | connect to ESP32 GPIO16 (RX2) | not connected |
| BU03-Kit GND | connect to ESP32 GND | optional, no wired data interface |
| BU03-Kit power | independent USB-C supply | independent USB-C supply |
| ESP32 power/program/PC data | ESP32 USB to Windows PC | ESP32 USB to Windows PC |

LCD VCC/GND: connect to the appropriate power and GND for your LCD backpack. A 5V I2C backpack typically has 5V SDA/SCL pull-ups. **Use a bidirectional level shifter** before ESP32 GPIO if so; ESP32 pins are not 5V tolerant. Confirm the PA2 data line is at 3.3V logic before connecting. Do not connect BU03 3V3/5V pins to ESP32 power while both have separate USB supplies.

## 2. Configure BU03-Kits from Windows using TTL USB-C

**You do not select the BU03-Kit as an Arduino board.** The BU03-Kit's STM32 runs Ai-Thinker factory firmware. You configure it over the USB-C connector marked `TTL`, which uses a CH340 serial port. For Arduino IDE Serial Monitor or Ai-Thinker Serial Debug Assistant use 115200 baud, 8N1, and **Both NL & CR** (CRLF) line ending. If no COM port appears, inspect Windows Device Manager > Ports (COM & LPT) and install a CH340 driver if necessary.

Anchor kit (Node 1), one AT command per line, wait for OK:

```
AT
AT+SETUWBMODE=0
AT+SETCFG=0,1,1,1
AT+SAVE
AT+GETUWBMODE
AT+GETCFG
```

Tag kit (Node 2):

```
AT
AT+SETUWBMODE=0
AT+SETCFG=0,0,1,1
AT+SAVE
AT+GETUWBMODE
AT+GETCFG
```

`AT+SETCFG=0,1,1,1` means UWB ID 0, anchor role, UWB channel 5, rate 6.8 Mbps. Note **UWB channel 5 is unrelated to ESP-NOW Wi-Fi channel 6**. Using UWB device ID 0 on both sides matches the manufacturer’s two-board TWR example; the ESP32 IDs are separate (1 and 2).

Optional Windows script included:

```powershell
py -m pip install -r requirements.txt
py bu03_config_windows.py --list
py bu03_config_windows.py --port COM7 --role anchor
py bu03_config_windows.py --port COM8 --role tag
```

Assign the actual COM ports. This uses the BU03 **TTL COM ports** and does not touch the ESP32 firmware.

**First verify the anchor BU03's built-in OLED shows a distance that changes when you move the kits** (if desired, query `AT+DISTANCE` on the anchor). Only then connect PA2/GND to Node 1 ESP32.

## 3. Flash the same sketch twice

Install Arduino IDE, the Espressif ESP32 board package **3.x** and the `LiquidCrystal_I2C` library that already works with your v0.2 project.

Open `ProxiMesh_v03/ProxiMesh_v03.ino` in Arduino IDE:

- Set `#define NODE_ID 1`, select ESP32 Dev Module/your WROOM board and Node 1 COM port, upload.
- Change to `#define NODE_ID 2`, select Node 2 ESP32 COM port, upload.
- Both nodes must use `#define ESPNOW_CHANNEL 6`.
- LCD 1602A adapter address is set to `0x27`. If your display uses `0x3F`, change the constant.

Two ESP32 devices plus two BU03-Kits = up to four USB cables (if separately powered). No router or Internet is used for inter-node traffic.

## 4. Commands from Windows (use **ESP32** COM ports)

Create a sample file:

```powershell
Set-Content -Path hello.txt -Value 'Hello from ProxiMesh v0.3' -NoNewline
```

Assume Node 1 ESP32 = COM3, Node 2 ESP32 = COM4 (substitute your actual ports):

```powershell
py -m pip install -r requirements.txt
py proximesh_host.py --port COM3 info
py proximesh_host.py --port COM4 info
py uwb_status.py --port COM3 --count 10 --interval 1
py uwb_status.py --port COM4 --count 10 --interval 1
py proximesh_host.py --port COM3 send 2 hello.txt --progress
py proximesh_host.py --port COM4 get --output from_node2.bin
Get-FileHash .\hello.txt -Algorithm SHA256
Get-FileHash .\from_node2.bin -Algorithm SHA256
```

To send reverse direction:

```powershell
py proximesh_host.py --port COM4 send 1 hello.txt --progress
py proximesh_host.py --port COM3 get --output from_node1.bin
```

For CSV logging:

```powershell
py uwb_status.py --port COM3 --count 0 --interval 1 --csv uwb_data.csv
```

For raw UART frame inspection:

```powershell
py uwb_status.py --port COM3 --count 10 --interval 1 --raw
```

Do **not** have Arduino Serial Monitor and Python on the same COM port simultaneously.

## 5. ESP32 Serial Monitor commands

On the ESP32 COM port at 115200 baud with newline or CRLF line ending:

| Command | Function |
|---|---|
| `PC_HELP` | List commands |
| `PC_INFO` | ESP32 MAC/node ID/discovered peers |
| `PC_DISTANCES` | Range value and diagnostics (anchor UART2 / tag ESP-NOW) |
| `PC_NEIGHBORS` | Alias to distance diagnostic |
| `PC_UWB_RAW ON` | Print approximately one UWB frame per second on anchor (if correctly framed) |
| `PC_UWB_BYTES` | Print last 64 raw anchor UART bytes even if frame parsing fails |
| `PC_UWB_RAW OFF` | Stop frame hex dumps |
| `PC_GET` | Raw binary response; **use Python utility**, not human Serial Monitor |
| `PC_SEND <node> <size>` | Binary upload handshake; **use Python utility**, not human Serial Monitor |

The BU03 AT commands and ESP32 `PC_...` commands are sent to **different serial ports**; they are not interchangeable.

Expected anchor response:

```
SERIAL_UWB ROLE=ANCHOR FRESH=1 DIST_M=1.230 AGE_MS=87 SOURCE=UART2
SERIAL_UWB_DIAG UART_BYTES=... GOOD_FRAMES=... BAD_FORMAT=... BAD_CHECKSUM=... RAW_MM=... LOCAL_UPDATES=... STRICT_CHECK=0
SERIAL_UWB_DONE
```

Expected tag response:

```
SERIAL_UWB ROLE=TAG FRESH=1 DIST_M=1.230 AGE_MS=... SOURCE=ESPNOW
...
SERIAL_UWB_DONE
```

Values above are **illustrations**, not guaranteed readings.

## 6. Ranging caveat

Vendor documentation gives UART2 a 37-byte frame: `AA`, one length byte, version, eight LE32 distances (32 bytes), checksum and `55`. Public documentation does not settle every firmware-version detail, including the exact checksum/length conventions and measurement units. The firmware accepts length 0x23/0x25, version 0x01, and interprets the first distance slot as LE32 millimeters. In default bring-up mode (`UWB_STRICT_CHECKSUM=false`), checksum discrepancies are counted but not rejected. **Before reporting experimental ranging accuracy, compare the values with the kit's OLED and use `PC_UWB_RAW ON` or `PC_UWB_BYTES` to validate the frame representation.** Change to `true` once confirmed. CRC32 on transferred files is a separate mechanism and remains in effect.

## 7. Troubleshooting

| Symptom | Likely cause |
|---|---|
| BU03 not listed in Arduino IDE | Expected: it is configured through COM port AT commands, not programmed as an Arduino board |
| TTL COM port missing | Wrong USB-C port, charge-only cable, missing CH340 driver |
| `AT` does not return `OK` | Wrong port, wrong line ending, wrong baud, port used elsewhere |
| Anchor OLED shows no range | Tag not configured/powered, channel/role mismatch, antenna blocked |
| Node 1 UART_BYTES=0 | PA2 TX/GND wiring missing, BU03 unpowered, wrong UART baud |
| UART_BYTES>0 but GOOD_FRAMES=0 | Unexpected firmware UART frame format, cable/baud error |
| BAD_CHECKSUM rises | Validate real UART frames; don't assume the decoder verified integrity |
| Node 1 fresh but Node 2 stale | ESP-NOW peer discovery or distance telemetry failure |
| Can't open COM | Arduino Serial Monitor or another process has exclusive access |
| `LITTLEFS ERROR` | Wrong flash partition, mount failure; back up files before formatting |

## 8. What v0.3 doesn't do

- UWB independent ranging from the tag's ESP32; tag range arrives over ESP-NOW from Node 1.
- Three-node k-NN (two nodes imply trivial k=1).
- UWB-based access restrictions or multi-hop routing.
- Authenticated/encrypted wireless file sharing.
- Power measurement or battery management.

All of those are follow-on features, not prerequisites for the v0.3 demonstration.

## Documentation

- Ai-Thinker TWR configuration: https://bbs.ai-thinker.com/forum.php?mod=viewthread&tid=46215
- Ai-Thinker BU03-Kit hardware/UART2: https://bbs.ai-thinker.com/forum.php?mod=viewthread&tid=46196
- Ai-Thinker serial tool: https://docs.ai-thinker.com/_media/tools/aithinker_serial_tool_v1.2.3.7z
