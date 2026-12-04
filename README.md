# ProxiMesh ESP-NOW proof of concept (v0.2)

Three ESP32-WROOM nodes communicate directly using ESP-NOW. There is no router, access point, or Internet connection. A computer supplies and retrieves files through each node's USB serial port.

## Scope

- Three nodes with IDs 1, 2 and 3.
- ESP-NOW discovery broadcasts on fixed Wi-Fi channel 6.
- Direct unicast peer-to-peer transfer; no multi-hop forwarding yet.
- Stop-and-wait application acknowledgements for every packet, retransmission, duplicate suppression, and CRC-32 verification.
- Receiving node stores one latest file at `/received.bin` in internal flash using LittleFS.
- Computer-side Python utility uploads/downloads files over USB serial.
- Current maximum file size: 128 KiB. Internal flash partition size and free space may reduce the practical limit.
- No encryption/authentication. Use only on a trusted lab bench.

## Hardware BOM

For each node (x3):

- ESP32-WROOM-32 development board with a USB-to-UART interface.
- 1602A 16x2 LCD with I2C backpack (PCF8574-style boards are common).
- 4 jumper wires for LCD power/ground/SDA/SCL.
- USB data cable to the computer.
- If the LCD backpack is powered at 5 V and pulls SDA/SCL up to 5 V, use a bidirectional I2C level shifter between it and the ESP32. ESP32 GPIOs are not 5 V tolerant. Some displays/backpacks work at 3.3 V, but verify your exact module.

Also useful: one breadboard per node and, if the computer lacks three USB ports, a powered USB hub. Push buttons are not needed for this initial version: the host CLI is the interface.

## LCD wiring (repeat for all three nodes)

| LCD backpack | ESP32-WROOM DevKit |
|---|---|
| SDA | GPIO 21 (through level shifter if needed) |
| SCL | GPIO 22 (through level shifter if needed) |
| GND | GND |
| VCC | Supply compatible with the LCD backpack (often 5 V; check the board) |

Connect all grounds. Do not connect a 5 V I2C pull-up directly to an ESP32 pin. Use the USB cable to power/program the ESP32; do not connect an external supply at the same time unless you understand your dev board's power circuit.

## Firmware setup

1. Install Arduino IDE.
2. Install Espressif's `esp32` board package. This sketch targets Arduino-ESP32 **3.x** (the ESP-NOW receive-callback API differs from older 2.x cores).
3. Install a `LiquidCrystal_I2C` library compatible with `lcd.init()` and `lcd.backlight()`.
4. Open `ProxiMesh_ESPNow.ino`.
5. Set `NODE_ID` to `1`, select the ESP32-WROOM/Dev Module board, and upload to the first board.
6. Change `NODE_ID` to `2` and upload to the second board; set it to `3` for the third board.
7. If your LCD is blank, try `LCD_I2C_ADDRESS 0x3F` instead of `0x27`, check contrast, and check the SDA/SCL voltage.
8. Power all three boards. After a few seconds each LCD should show `Peers: 2/2` (assuming all three nodes are in range and use the same channel).

The nodes do not join a Wi-Fi network. They use ESP-NOW on channel 6; every node must use the same channel.

## Python serial utility

Install Python 3.9+ and pyserial:

```bash
python -m pip install pyserial
```

Examples below use `COM3`, `COM4`, and `COM5` on Windows. Replace with actual ports. On Linux, names are often `/dev/ttyUSB0`; on macOS, `/dev/cu.usbserial-*` or similar.

### 1. Inspect a node

```bash
python proximesh_host.py --port COM3 info
```

This prints the node ID/MAC and its discovered peers. If a peer is missing, check that all boards are powered, use the same channel and are within range; wait a few seconds and rerun `info`.

### 2. Send a file from Node 1 to Node 2

With Node 1 attached to `COM3`:

```bash
python proximesh_host.py --port COM3 send 2 .\hello.txt --progress
```

On the sending node, the tool streams the file over USB serial in small pieces. Node 1 transmits the pieces to Node 2 over ESP-NOW. Node 2 writes the file into LittleFS as `/received.bin`. Node 1's serial output should end with `SERIAL_SEND_DONE OK ... CRC32=...`.

### 3. Download the received file from Node 2

With Node 2 attached to `COM4`:

```bash
python proximesh_host.py --port COM4 get --output received_from_node2.bin
```

Compare it to the source file on the computer. The sender and receiver also check CRC-32 before the receiver acknowledges the transfer as complete.

### 4. Test Node 3

```bash
python proximesh_host.py --port COM2 send 3 .\hello.txt
python proximesh_host.py --port COM5 get --output node3_received.bin
```

Here the first command must run on whichever node should be the sender. The port after `--port` is the **sender's USB serial port**. The final command must point to Node 3's USB serial port.

You can test all directions: Node 1 -> Node 2, Node 2 -> Node 3, and Node 3 -> Node 1. The first number in `send` is the destination ID; the serial port always identifies the source node attached to the computer.

## Serial protocol

The Python tool issues commands over USB serial:

- `PC_INFO`: print node information and known peers.
- `PC_SEND <destination-id> <size>`: begin a file transfer; the firmware then requests each serial chunk with `SERIAL_CHUNK <n>`.
- `PC_GET`: stream the latest `/received.bin` file to the computer.

The serial protocol uses textual control lines and exact byte counts for binary data, so files may contain arbitrary bytes/newlines.

## Limits and design notes

- The implementation uses the conservative 250-byte ESP-NOW frame size for compatibility. Each packet carries at most 220 file bytes plus a 12-byte header.
- Stop-and-wait ACK/retry is simple and useful for an initial demonstration, but is slower than a sliding-window transfer.
- A node can only store the most recently received file. A new transfer replaces the old `/received.bin` file.
- There is no automatic multi-hop forwarding; sender and receiver must be directly reachable over ESP-NOW.
- The computer must remain attached to the sending node while uploading and attached to the receiving node to retrieve the received file. One computer with three USB ports/hub is convenient; two computers also work.
- Internal LittleFS capacity varies with flash size and Arduino partition scheme. This firmware imposes a 128 KiB maximum even if more space is available.
- No cryptographic authentication/encryption is implemented. CRC-32 detects accidental corruption; it is not a security feature.

## Troubleshooting

- **No peers discovered:** ensure all firmware builds use channel 6 and unique node IDs; power all boards and run `info` again.
- **`PEER_NOT_FOUND`:** check the node IDs and allow a few seconds for discovery.
- **LCD blank:** check power, contrast, I2C address (`0x27`/`0x3F`), and SDA/SCL level shifting.
- **LittleFS/flash full:** check the selected partition scheme, use a board with sufficient flash, and keep transfers under 128 KiB.
- **Serial port busy:** close Arduino Serial Monitor before running the Python utility; only one program can generally own a serial port at a time.
- **Unexpected serial timeout:** use a proper data USB cable, confirm the correct COM port, and try a smaller file first.

## Known PoC limitations

This is a lab-oriented implementation, not a production protocol. Only one transfer at a time is supported. Nodes use a fixed channel, hard-coded node IDs, unauthenticated packets, and one-file storage. Large transfers can be relatively slow because every data chunk requires an acknowledgement. The receiving device should be rebooted if a transfer is interrupted in a way that leaves its receive state active.
