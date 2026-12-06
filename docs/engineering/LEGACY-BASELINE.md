# v0.4 firmware, protocol and host context

Current engineering context derived from the reviewed archive, 2026-12-06. Baseline `e768de90d778c6c234ebf7894ed15da9180b4a33`. Source IDs in PROVENANCE.md. Existing implementation facts refer to that baseline, not future code.

Source: S01 `firmware/ProxiMesh/ProxiMesh.ino`, `host/`, `tests/`, README and report; exact revision in master context. Current implementation is an Arduino-ESP32 3.x sketch, not final modular FreeRTOS architecture. Node 1 anchor BU03 PA2 UART2 TX → GPIO16 RX2 and common ground; tag needs no data wire; both LCDs I2C GPIO21/22 at 0x27 (0x3F alternative). Separate USB supplies, do not connect powered rails; level shifting if LCD backpack pull-ups at 5 V. Historical Windows COM3/15 ESP nodes and COM12/14 BU03 TTL; assignments variable. Existing GPIO map is WROOM-specific, not Glyph.

## Wire format and state
ESP-NOW ch 6. PacketHeader packed 12 bytes: `uint16 magic=0x5058`, `uint8 version=1,type,srcNode,dstNode`, `uint16 transferId,sequence,payloadLength`. Little-endian MCU representation; formal cross-platform serialization not implemented. 250-byte max frame, 220-byte data. Broadcast node ID 255. Message types 1 HELLO, 2 FILE_BEGIN, 3 FILE_DATA, 4 FILE_END, 5 FILE_ABORT, 6 ACK, 7 UWB_DISTANCE. Peer table `peers[3]` indexes 1 and 2. HELLO every 1500 ms, peer expiry 10000 ms. `updatePeer` maps node ID to source MAC and updates lastSeen; `ensurePeer` registers MAC. Discovery is reachability, not UWB eligibility. No encryption/authentication.

`commandSendFile` checks eligibility and streams bounded chunks requested from PC; stop-and-wait `sendReliable` matches ACK peer, transfer, sequence and message type, 600 ms timeout, 4 total attempts. Receiver `handleFileBegin`, `handleFileData`, `handleFileEnd` track one active file, expected size/seq, CRC-32, duplicates and abort. END length/CRC verified; duplicate accepted chunks not rewritten. 128 KiB maximum; single `/received.bin` in LittleFS. Receiver-to-host download separately via USB, not proximity gated. No resume or concurrent transfer scheduler. CRC accidental corruption detection only. See source for exact ACK/status framing; no invented wire schema for final.

```mermaid
sequenceDiagram
  participant PC as Host
  participant A as Sender
  participant B as Receiver
  PC->>A: PC_SEND
  A->>B: BEGIN
  B-->>A: ACK
  loop bounded chunk
    A->>PC: Request chunk
    PC-->>A: Bytes
    A->>B: DATA sequence
    B-->>A: ACK
  end
  A->>B: END and CRC
  B-->>A: ACK
  A-->>PC: Result
```
Reconstructed successful flow; range checks, retry, timeout and abort paths apply. See original sender/receiver diagrams.

## UWB path and gate
BU03 factory firmware TWR role configuration through TTL USB AT interface, historical ch5 / 6.8 Mbps. Node 1 reads 37-byte UART frames at 115200, validates framing and range 50–50000 mm. Distance little-endian first four data bytes; parser checksum strict mode false pending live validation. EMA alpha 0.35. `publishUwb` transmits raw and filtered mm, 8 bytes every 250 ms. Node 2 uses forwarded telemetry; freshness from receipt, not independent physical acquisition; cached re-transmission can misrepresent age. `withinRange` checks live peer, freshness 1600 ms and raw AND filtered ≤2000 mm. Sender checks before chunks; receiver checks BEGIN/DATA/END; abort and partial cleanup as applicable. Measurement and telemetry lag mean approximate physical boundary; no security or safety claim. Protocol version 1 unchanged despite telemetry change; flash both nodes.

## Execution and host
ESP-NOW callback copies frames to 20-record FreeRTOS RX queue; background routine drains packets, polls UART (512 byte budget), sends HELLO/telemetry, checks gate and redraws LCD (350 ms interval). `serviceBackground` called inside main and waits; synchronous waits remain; queue drain not explicitly time-budgeted; no WCET evidence. Shared ACK state and single receive state need review before concurrency. Host `proximesh_gui.py` Tkinter GUI, one persistent `NodeWorker` serial thread per ESP32, serialized commands per port, status, file transfer, UWB settings and CSV. `proximesh_host.py` CLI fallback, `bu03_config_windows.py` AT utilities, `launch_windows.bat`, `pyserial>=3.5,<4`. Debug commands PC_STATUS, PC_INFO, PC_DISTANCES, PC_UWB_BYTES, PC_UWB_RAW ON/OFF, PC_HELP. Serial port opening may toggle DTR/RTS; persistent ports reduce repeated resets, initial connect may still reset. Long operations previously froze LCD; cooperative refresh mitigates. Peer flicker may be reset, not heartbeat expiry. BU03 IIC Error 3 and checksum uncertainty remain historical troubleshooting. README launch paths stale (`ProxiMesh_v04/...` vs actual `firmware/ProxiMesh/ProxiMesh.ino`).

## Verification boundary
Host offline tests cover status parser, refusal without distance, chunk protocol, exact download. Four pass on temporary copy. Two 21,494-byte fixtures identical SHA-256 `c0cc2217a9db7728ffcfe93f200980595b767a636b89cfe4ccd6fd2e00675411`; does not establish run conditions. Historical report reports qualitative within-range, out-of-range and interruption; no new hardware verification, quantitative timing or accuracy. Earlier report versions differ in wording; maintained report source conservative. General mesh, localization, mixed-vendor interoperability, final hardware, physical power, scheduling isolation and authenticated ranging not implemented/verified. Original v0.4 remains reproducible historical application even if file sharing omitted from final.

## Onboarding follow-up (F5)
Correct stale README paths in a docs-only change after checking actual paths and launch working directory. Keep checksum handling and node ID unchanged until dedicated validated firmware tasks. Preserve four host tests and fixture hashes; no hardware claim.
