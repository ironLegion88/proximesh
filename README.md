# ProxiMesh minimal proof of concept

This starter demonstrates a single ESP32-WROOM node that hosts a Wi-Fi access point and a small browser-based file transfer service. A computer uploads a file to the ESP32, the ESP32 stores it in its internal flash filesystem (LittleFS), and the computer can download it back.

It is intentionally not yet a multi-node mesh. It verifies basic Wi-Fi/TCP communication, file transfer, internal storage, and LCD status before adding UWB, external batteries, microSD, or routing.

## Hardware

- ESP32-WROOM DevKit (classic ESP32)
- 16x2 I2C LCD with PCF8574-style backpack
- USB cable for power/programming
- Optional: no buttons required for this initial version

### Wiring

Typical ESP32-WROOM DevKit:

| LCD backpack | ESP32 |
|---|---|
| SDA | GPIO 21 (through a level shifter if the LCD board pulls SDA up to 5 V) |
| SCL | GPIO 22 (through a level shifter if the LCD board pulls SCL up to 5 V) |
| GND | GND |
| VCC | 5 V or 3.3 V, depending on the specific LCD/backpack; see note below |

**Important electrical note:** ESP32 GPIOs are not 5-V tolerant. Many I2C LCD backpacks pull SDA/SCL up to their VCC rail. If your backpack is powered at 5 V, use a bidirectional I2C level shifter between the LCD and ESP32. Only connect directly when you have verified the I2C signals are pulled up to 3.3 V. Some LCDs work at 3.3 V, but contrast/display operation varies by module.

LCD address is configured as `0x27`. If the display lights but shows no text, try `0x3F` or run an I2C scanner. LCD pins and address can be changed at the top of the sketch.

## Software setup

1. Install Arduino IDE.
2. Install Espressif's **esp32** board package using Boards Manager.
3. Select **ESP32 Dev Module** (or the exact ESP32-WROOM DevKit board you have).
4. In **Tools → Partition Scheme**, choose a scheme that includes a filesystem partition, e.g. **Default 4MB with spiffs**. The sketch uses LittleFS on that data partition.
5. Install the `LiquidCrystal_I2C` library (the common `LiquidCrystal_I2C` API with `lcd.init()` and `lcd.backlight()`). `WiFi`, `WebServer`, `Wire`, and `LittleFS` come with the ESP32 Arduino core.
6. Open `ProxiMesh_PoC.ino`, select the correct serial port, upload, then open Serial Monitor at **115200 baud**.

The sketch calls `LittleFS.begin(true)`: if the filesystem cannot be mounted, it will format the LittleFS partition. This can erase files in that partition. This is fine for a fresh proof of concept, but remove auto-format behavior before treating stored files as persistent data.

## Using it

1. Open Serial Monitor at 115200 baud. The ESP32 prints the Wi-Fi credentials and URL.
2. On the computer, connect to Wi-Fi network `ProxiMesh-PoC` with password `proximesh123`.
3. Open `http://192.168.4.1/` in a browser. The Wi-Fi network does not provide internet access; remain connected to it while using the page.
4. Choose a file and click **Upload file**. The current per-file limit is 512 KiB.
5. When upload finishes, click **Download** beside the file to retrieve it from the ESP32. Compare the downloaded file with the original if you want to verify the round trip.
6. Use **Delete** to remove individual files.

The file list shows the ESP32 internal flash filesystem usage. There is no microSD in this PoC. Total available space depends on the selected partition scheme.

## Serial commands

Type a command into Serial Monitor and press Enter:

- `help` — show commands
- `status` — show AP, connected clients, storage, and free heap
- `list` — list stored files
- `clear` — delete all stored files

Set Serial Monitor line ending to **Newline** or **Both NL & CR**.

## Important scope notes

- This uses HTTP, which runs over TCP/IP. It does not use ESP-NOW.
- The computer is the file source/sink and the ESP32 is the endpoint. The ESP32 cannot directly browse a computer's filesystem just because USB is connected; the browser sends file bytes over the Wi-Fi link.
- This is a single-node upload/download test, not yet ESP-to-ESP file transfer, UWB ranging, k-NN, or multi-hop routing.
- The ESP32 internal flash filesystem is finite; this sketch caps each upload at 512 KiB to keep the first test conservative. Do not upload irreplaceable files.
- This is a lab prototype, not a secure file-sharing product. Change the AP password before sharing it beyond a controlled demo.

## Expected LCD states

- `PROXIMESH READY` / `192.168.4.1`
- `CLIENT CONNECTED` / `192.168.4.1`
- `RECEIVING FILE` / filename
- `UPLOAD COMPLETE` / file size
- `FILE DOWNLOAD` / filename
- `UPLOAD ERROR` / short error
