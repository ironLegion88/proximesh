# ProxiMesh
## Design and Implementation of a UWB-Gated, Infrastructure-Free Embedded File-Sharing System

**Technical project report — Current implementation: v0.4**  
**Course:** Embedded Systems | Monsoon 2026  
**Submitted by:** [Student name / student ID]  
**Submitted to:** [Instructor name]  
**Submission date:** 18 October 2026  
**Platform:** ESP32-WROOM-32, Ai-Thinker BU03-Kit, ESP-NOW, Arduino-ESP32, Python/Tkinter

> **Reporting convention.** This document distinguishes (i) features present in the reviewed v0.4 source code, (ii) hardware behavior reported during earlier bring-up, and (iii) experiments or functionality not yet demonstrated by controlled measurements. Example distances and timing constants are configuration values, not benchmark results.

## Abstract

ProxiMesh is an embedded peer-to-peer communication prototype in which a physical ranging measurement determines whether a wireless file exchange is permitted. The current v0.4 system comprises two ESP32-WROOM development boards, two Ai-Thinker BU03-Kit Ultra-Wideband (UWB) boards, two 16×2 I²C LCDs, and a Windows graphical user interface. The ESP32 nodes exchange discovery, control, telemetry, and file-data packets directly over ESP-NOW without a router or cloud service. An anchor/tag pair performs UWB two-way ranging; the anchor-side ESP32 obtains a distance estimate through UART2 and forwards it to the second ESP32 over ESP-NOW. Both nodes apply a firmware-level admission condition requiring an active peer, fresh ranging information, and raw and filtered distance values no greater than a configured 2.00 m threshold.

Files originate on a connected computer, are supplied to a sending ESP32 in bounded serial chunks, transported wirelessly with sequence numbers and stop-and-wait acknowledgements, and written to the receiver's LittleFS flash filesystem. The transfer is completed only after byte-count and CRC-32 checks, after which the receiving computer can retrieve the file through USB serial. A persistent-connection Tkinter application provides status, transfer, download, and UWB configuration controls. The firmware uses an event-driven Wi-Fi receive callback, a FreeRTOS queue, and cooperative background servicing rather than dedicated FreeRTOS tasks for every subsystem.

The project establishes a working architecture and an experimental platform for studying physical-context-aware embedded networking. The two-node implementation does **not** yet demonstrate nontrivial distributed k-nearest-neighbor selection, multi-hop routing, portable battery operation, or comparative power/latency results. The report documents the existing implementation, its design rationale, limitations, and an evaluation plan without claiming results that have not been measured.

**Keywords:** embedded systems, ESP32, UWB, ESP-NOW, proximity-aware networking, peer-to-peer file transfer, FreeRTOS, real-time responsiveness, cyber-physical systems.

## 1. Introduction and Motivation

Conventional wireless file-sharing software typically determines connectivity from network reachability. ProxiMesh investigates a different question: can a small embedded device make application-level communication decisions using **measured physical separation**, independently of an external access point? A local physical relationship is particularly relevant to industrial maintenance, equipment servicing, instrument data handoff, and nearby device interaction. In such settings, a communication link may remain usable well beyond the distance at which a particular operation should occur.

The project is deliberately more than a distance sensor connected to a radio. It brings together physical measurement, inter-processor UART communication, broadcast discovery, receiver-side state management, reliable packet transport, flash storage, user interaction, and failure handling. The embedded challenge lies in preserving responsiveness when wireless packets, UART bytes, USB commands, and LCD updates must be serviced using limited on-device resources.

ProxiMesh is motivated by the eventual prospect of a decentralized, proximity-aware network with distributed neighbor selection and adaptive routing. However, those larger ambitions are treated as future research directions. The report examines the **two-node v0.4 prototype currently represented in the source code**.

## 2. Problem Statement, Objectives, and Scope

### 2.1 Problem statement

Design and implement a resource-constrained embedded peer-to-peer file-sharing system that operates without networking infrastructure and conditions wireless transfer on fresh, locally available estimates of physical separation. The prototype must continue processing network and sensing events during file transfer, recover from routine packet failures, detect corrupted transfers, and expose its state to a user.

### 2.2 Implemented objectives

1. Establish two ESP32 nodes communicating directly over ESP-NOW on a fixed Wi-Fi channel.
2. Discover and track active peers through periodic application-level HELLO broadcasts.
3. Integrate UWB two-way ranging through the BU03-Kit's factory firmware and the anchor's UART2 output.
4. Propagate distance telemetry to the second node without a centralized application server.
5. Reject file-transfer operations when the measured distance exceeds 2.00 m or proximity evidence is missing/stale.
6. Transfer bounded files with application-level acknowledgements, retries, sequence numbers, CRC-32 verification, and receiver-side flash storage.
7. Provide on-device LCD status and a desktop GUI that avoids repeated serial-port opening during routine operations.
8. Preserve sensing, discovery, and packet handling during lengthy application operations through cooperative service points.

### 2.3 Boundaries of the current implementation

There are **two** ESP32 nodes and **two** UWB boards. One BU03-Kit is configured as a TWR anchor and the other as a tag. Only the anchor-side ESP32 receives UART2 distance data; the tag-side ESP32 receives forwarded values. ESP-NOW provides direct delivery, not Wi-Fi TCP, Wi-Fi Direct, or a multi-hop mesh. Each node can hold one received file of at most 128 KiB in internal LittleFS storage. The nodes are powered by USB, not batteries. The computer participates in file input/output and the GUI, but it is not an inter-node router.

## 3. Development History and Version Progression

| Stage | Technical emphasis | Implementation status |
|---|---|---|
| Initial exploration / v0.1 concept | Browser-based file-transfer exploration and basic hardware selection | Design exploration; the router-based approach was superseded, not part of the current architecture |
| v0.2 | Three ESP32-WROOM nodes, ESP-NOW discovery and reliable direct file transfer; I²C LCD; Python USB-serial tool; LittleFS and CRC-32 | User reported functioning; established the core transport |
| v0.3 | Two-node deployment with two BU03-Kits; anchor/tag ranging, UART2 integration, distance forwarding over ESP-NOW, display and diagnostics | BU03 configuration/ranging and setup were reported working during bring-up |
| v0.4 | Two-sided 2.00 m range gate, stale-reading rejection, continued checks during transfers, Windows GUI, persistent serial ports, background LCD servicing | Implemented in reviewed firmware/GUI; comprehensive physical threshold and timing experiments are not supplied |

The development sequence intentionally reduced complexity during hardware integration. The first working transport used ESP-NOW instead of a router-mediated TCP design. UWB was introduced later, initially through a two-board anchor/tag configuration. The current software subsequently made range estimates operationally meaningful by enforcing a transfer policy. This incremental path helped separate radio/file-transfer errors from ranging-interface and GUI errors.

## 4. Physical System and Hardware Design

### 4.1 Hardware inventory

| Item | Quantity | Role |
|---|---:|---|
| ESP32-WROOM-32 development board | 2 | Peer discovery, file-transfer protocol, serial I/O, LCD control, range gating |
| Ai-Thinker BU03-Kit UWB development board | 2 | Two-way ranging; one configured as anchor, one as tag |
| 1602A 16×2 character LCD with I²C adapter | 2 | Device identity, range/eligibility and transfer-state display |
| Windows computer and USB connections | As available | Firmware programming, serial interface, file input/output, desktop GUI |
| Wiring / level adaptation | As required | I²C and UART signals, common ground at anchor-side UART interface |

### 4.2 Wiring and interface mapping

| Interface | Node 1: anchor side | Node 2: tag side |
|---|---|---|
| LCD I²C | SDA GPIO21; SCL GPIO22 | SDA GPIO21; SCL GPIO22 |
| UWB-to-ESP32 data | BU03 PA2 (UART2 TX) → GPIO16 (RX2); common ground | No BU03-to-ESP32 UART data connection |
| UWB power | Separate USB power | Separate USB power |
| ESP32-to-computer | USB/CP210x, previously COM3 | USB/CP210x, previously COM15 |
| BU03 TTL configuration | CH340 serial, previously COM12 | CH340 serial, previously COM14 |

The COM-port numbers document the tested Windows arrangement, not hardware-fixed identifiers. UART and I²C voltage levels must be verified: ESP32 GPIOs are not 5 V tolerant, and a 5 V I²C LCD backpack may require bidirectional level shifting. Independently powered modules should share ground only where required for a signal connection; their supply rails should not be indiscriminately tied together.

### 4.3 Separation of sensing and communication

UWB is used for *ranging*; ESP-NOW is used for *communication*. The UWB radio and its factory firmware exchange timing-sensitive packets and produce a range estimate. The ESP32 integrates that result into application policy and separately transports messages over its 2.4 GHz Wi-Fi radio. Physical distance and wireless link quality are not interchangeable: a short physical range does not guarantee good packet delivery, and a good radio link does not imply physical proximity.

**Figure 1. System architecture.** The anchor's UART stream feeds Node 1. Node 1 relays range telemetry to Node 2; both ESP32s exchange file/control packets directly over ESP-NOW. File input and retrieval use the computer's USB serial connections. The architecture contains no external Wi-Fi router.

![ProxiMesh two-node physical and logical architecture](figures/architecture.png)

## 5. Firmware and Software Organization

### 5.1 Technology stack

The ESP32 firmware uses Arduino-ESP32 3.x and the underlying ESP-IDF/FreeRTOS platform. Principal interfaces include `esp_now.h` for radio data, `esp_wifi.h` for channel management, `Wire` and `LiquidCrystal_I2C` for the LCD, `Serial2` for the anchor UART, and `LittleFS` for local storage. The Windows interface uses Python, Tkinter, pyserial, threads, and queues.

### 5.2 Main application services

The `setup()` function initializes the LCD, mounts LittleFS, creates a FreeRTOS packet queue, configures Wi-Fi station mode without association, selects ESP-NOW channel 6, initializes ESP-NOW, registers the receive callback, registers the broadcast peer, and (on Node 1) starts UART2 at 115200 baud. Both nodes then run the Arduino `loop()` task.

The service routine `serviceBackground()` performs a sequential cycle of queued-packet processing, UART polling, UWB telemetry publication, periodic HELLO broadcasts, active-receive proximity checks, and LCD updates. The outer loop also services serial commands. This design permits useful interleaving without defining separate application FreeRTOS tasks for every subsystem.

### 5.3 Main protocol data structures

Each ESP-NOW packet has a **12-byte packed header** comprising a 2-byte magic marker, 1-byte version, 1-byte message type, 1-byte source node ID, 1-byte destination ID, 2-byte transfer ID, 2-byte sequence number, and 2-byte payload length. Message types include HELLO, FILE_BEGIN, FILE_DATA, FILE_END, FILE_ABORT, ACK, and UWB_DISTANCE. The implementation caps its total ESP-NOW frame at 250 bytes and file-data payloads at 220 bytes. This is a deliberate compatibility bound rather than an inherent limit on total transferred file size.

## 6. Peer Discovery and Neighbor State

Every node periodically broadcasts `MSG_HELLO` to MAC address `FF:FF:FF:FF:FF:FF` using ESP-NOW channel 6. The configured HELLO interval is 1,500 ms. Incoming valid frames carry a source node ID, and the Wi-Fi stack supplies the source MAC. The application updates a local `PeerInfo` structure containing whether the node has been seen, its MAC address, and `lastSeen` in milliseconds. A peer is considered active when its last valid packet is less than 10,000 ms old; receiving other valid packets, not just HELLO, can refresh this timer.

Peer discovery is **not the same as physical nearest-neighbor determination**. It answers which other node has recently transmitted a valid packet on the network. The UWB data subsequently supplies the physical relationship. With only two participating nodes, a one-neighbor choice is trivial; no meaningful distributed k-NN graph is yet built.

## 7. UWB Ranging, Filtering, and Telemetry

### 7.1 BU03 anchor/tag behavior

The two BU03-Kits are configured using the manufacturer's AT interface. The anchor and tag perform UWB two-way ranging under factory firmware. The Node 1 ESP32 does **not** compute raw propagation time or implement the low-level DW3000 ranging protocol; it reads the resulting UART2 stream from the anchor board. The BU03 UWB channel setting is distinct from ESP-NOW Wi-Fi channel 6.

### 7.2 UART framing and range processing

The anchor-side firmware maintains a byte-wise UART frame parser. It expects a 37-byte frame, with start marker `0xAA`, accepted length byte variants, version `0x01`, and an ending marker `0x55`. It interprets the first four data bytes in little-endian order as millimetres and rejects implausible values outside a configured 50–50,000 mm sanity range. The parsed millimetre value is stored under the firmware variable `uwbRawMm` and a smoothed estimate is updated using:

**d̂ₜ = 0.35 dₜ + 0.65 d̂ₜ₋₁**

Here `dₜ` is the newly decoded sample and `d̂ₜ` is the exponentially weighted estimate. Smoothing mitigates short-term noise but introduces lag during rapid movement. The source uses both the decoded and smoothed values in its transfer gate to reduce the risk of admitting transfers based only on a lagging average.

**Parser qualification.** The field labelled “raw” is the value extracted from the firmware's assumed UART range slot; the report does not establish that it is an unfiltered physical-layer measurement. More importantly, `UWB_STRICT_CHECKSUM` is currently `false`. The software counts suspected checksum mismatches but may still accept structurally plausible frames. The exact BU03 factory frame convention and field semantics require verification before quantitative or safety-related claims.

### 7.3 Propagating the measurement

Approximately every 250 ms, when fresh data and a valid peer are available, Node 1 broadcasts an eight-byte `MSG_UWB_DISTANCE` payload to Node 2: four bytes of filtered millimetres and four bytes of the latest decoded millimetre value. Node 2 reconstructs these little-endian integers and timestamps the moment of reception. Thus both nodes can make local decisions using distance state, although only Node 1 owns the physical UART input.

The architecture has an age-propagation limitation: Node 2 timestamps receipt rather than the original acquisition time. Its “freshness” may therefore be optimistic by the upstream sensing/processing/transmission delay. A future format should include measurement age or a suitable acquisition timestamp.

## 8. Firmware-Enforced 2.00 m Transfer Gate

ProxiMesh v0.4 evaluates a local Boolean predicate on **both** ESP32s before permitting a file-transfer operation. The required conditions are:

- The destination is the expected peer and that peer is active in the discovery table.
- An accepted distance measurement is available and no more than 1,600 ms old according to the local freshness timer.
- The most recent decoded value is between 50 mm and 2,000 mm, inclusive.
- The filtered distance is also between 50 mm and 2,000 mm, inclusive.

If any condition fails, the system denies the operation. The GUI displays the policy result and disables its send control, but **the firmware remains the enforcement point**, so bypassing the GUI does not bypass the gate. Checks occur before file initiation, before successive sending chunks, and at the receiver on FILE_BEGIN, FILE_DATA, and FILE_END. Loss of eligibility during an active receive triggers deletion of the partial file.

**Figure 2. Proximity admission and transfer policy.** An unknown, stale or out-of-range reading leads to denial. A permitted state remains conditional throughout the transfer rather than representing a one-time authorization.

![Two-metre transfer gate decision flow](figures/gate.png)

This policy is a **measurement-based proximity gate**, not a guaranteed exact geometric boundary. Ranging noise, filtering lag, missing frames, forwarded-telemetry delay and software servicing time all influence the actual response to movement. In particular, the 1.6 s freshness threshold does not constitute a proven worst-case abort deadline. The system is not currently appropriate for safety-critical interlocks or secure access authorization.

## 9. End-to-End File-Transfer Protocol

### 9.1 Data path

The source file remains on the sending computer until requested by its connected ESP32. The desktop GUI sends `PC_SEND <destination> <size>` over USB serial. The source ESP32 performs its preflight checks, sends FILE_BEGIN, waits for acknowledgement, and requests binary chunks using `SERIAL_CHUNK <n>`. The host supplies each requested block (maximum 220 bytes). The ESP32 sends it as an ESP-NOW FILE_DATA packet, waits for a matching application ACK, and advances only after success. The receiver appends accepted bytes to `/received.bin` in internal LittleFS storage.

At the end, the sender transmits FILE_END containing CRC-32. The receiver validates the expected byte count and checksum before acknowledging completion. A receiving computer can subsequently issue `PC_GET` through its connected ESP32 to retrieve the completed file as a length-prefixed binary serial stream. **Retrieving a locally stored file by USB is not gated by the inter-node 2 m transfer policy.**

**Figure 3. Source, radio and destination data path.** The Windows GUI is the source/sink of file bytes, while the ESP32s perform the wireless exchange and the destination performs temporary flash storage.

![ProxiMesh file transfer sequence](figures/transfer.png)

### 9.2 Reliability and recovery

The implementation uses stop-and-wait automatic repeat request (ARQ). A sender transmits one frame and waits for an ACK matching the expected source, transfer ID, sequence number and original message type. An ACK timeout is 600 ms, with up to four attempts. If an ACK is lost after the receiver has already written a chunk, sequence tracking allows the receiver to acknowledge the duplicate without writing the same bytes twice. FILE_ABORT and error paths remove incomplete receiver files. The sender calculates CRC-32 incrementally, without buffering the whole file in RAM.

CRC-32 is appropriate for detecting accidental file corruption, but is **not authentication or encryption**. ESP-NOW peers in this build are registered with encryption disabled. A deliberate adversary could potentially forge messages or recompute a CRC; ProxiMesh must not be described as a secure file-sharing protocol.

### 9.3 Resource bounds

The application caps files at **128 KiB**, frames at **250 bytes**, and file DATA payloads at **220 bytes**. It holds a bounded receive queue of 20 ESP-NOW packet structures. The receiver uses one LittleFS path (`/received.bin`); a subsequent successful transfer replaces the previous stored result. A 128 KiB file requires approximately 596 220-byte DATA frames, plus BEGIN/END, acknowledgements and any retries; this is a calculated packet count, **not a measured throughput figure**.

## 10. Execution Model, Concurrency, and Real-Time Considerations

### 10.1 Driver events versus application work

The ESP32 Wi-Fi driver handles low-level radio events and invokes the registered ESP-NOW receive callback in the Wi-Fi task context. That callback is **not a user-defined hardware ISR**. Its job is intentionally short: validate basic length, copy the packet and MAC into an `RxPacket`, and enqueue it with `xQueueSend(rxQueue, &p, 0)`. The zero-wait queue operation returns immediately if the queue is full, incrementing a drop counter instead of blocking the Wi-Fi callback. The Arduino loop task later dequeues packets and performs potentially slower protocol handling, including LittleFS writes and LCD status changes.

The UART path is similar in layering but different in API use. Hardware/driver buffering receives UART2 bytes; the application polls `Serial2.available()` and processes at most 512 bytes per invocation. UWB frame assembly is therefore application-level polling of a buffered stream, not a custom ISR.

### 10.2 Cooperative background servicing

The main `loop()` invokes `serviceBackground()` and serial command processing. Crucially, nested functions such as `sendReliable()`, `waitForPeer()`, and serial-input waits call `serviceBackground()` while waiting. As a result, ACK receipt, ranging, telemetry publication, HELLO timers, range-loss detection and LCD refresh can continue to make progress during an active transfer. This is **cooperative multitasking** in the application task, not true independent execution of each application subsystem.

The use of FreeRTOS is nonetheless real: the platform schedules its system and Wi-Fi tasks, and the application explicitly uses a FreeRTOS message queue to decouple receipt from processing. No dedicated user-created FreeRTOS task per UWB/network/GUI/storage service is present. The Python desktop program uses a separate Tkinter main thread and background serial worker threads; that concurrency belongs to Windows, not the ESP32 firmware.

### 10.3 Limits of the timing model

Individual flash writes, I²C transactions, serial operations and packet dispatch paths may still block the Arduino application task. The radio queue may overflow when packets arrive faster than they are processed. `pollIncomingPackets()` drains available work and is not given a fixed per-invocation packet budget. No measured worst-case loop latency, task execution time or scheduler jitter is currently supplied. Therefore ProxiMesh should be described as **soft real-time responsive by design**, not as a formally deadline-guaranteed real-time system.

## 11. Desktop GUI and User Interaction

The Windows application is built with Tkinter and pyserial. It shows one node card per ESP32, with connection state, reported peer presence, filtered and latest decoded distance, measurement age, permitted/blocked status, and transfer progress. Users can send a selected local file, download a received file, inspect activity messages, query/configure BU03 devices through their TTL COM ports, and record measurements to CSV.

Each connected ESP32 is managed by a `NodeWorker` background thread that owns a persistent serial connection and serializes that port's operations through a command queue. Worker events return to the Tkinter main thread for safe widget updates. This keeps the GUI responsive during serial reads and file streaming. Holding each CP210x port open avoids repeated DTR/RTS transitions from per-command reopen cycles, reducing the apparent LCD/peer-discovery restarts previously observed. An initial open may still reset a board.

The recorded Windows arrangement was ESP32 Node 1 on COM3, Node 2 on COM15, BU03 anchor on COM12, and BU03 tag on COM14. These are configurable examples, not guaranteed assignments on another computer.

## 12. Verification and Evaluation Status

### 12.1 Evidence available at report preparation

- The user reported v0.2 ESP-NOW transfer operation functioning before UWB integration.
- BU03 anchor/tag role configuration, serial AT access and standalone ranging setup were subsequently reported working.
- v0.4 firmware and GUI source implement the policies and commands described in this report.
- Earlier development notes document Python syntax checks, GUI smoke tests, offline protocol tests, and a C++ interface-stub syntax check; these are **not equivalent to a full Arduino firmware compilation or a controlled two-node physical validation**.
- No measured throughput, packet-loss distribution, UWB ranging-error dataset, proximity-crossing latency, energy consumption, or trial-wise failure statistics have been supplied. Accordingly, none are claimed here.

### 12.2 Proposed acceptance tests (not reported results)

| Test | Procedure | Pass criterion |
|---|---|---|
| Direct transfer within threshold | Place devices around 1.0 m apart; transfer a small file in both directions | Both transfers complete; receiver downloads match source SHA-256 |
| Threshold rejection | Position UWB nodes around 2.5–3.0 m apart; attempt GUI and direct serial sends | Sender and receiver reject the inter-node operation |
| Stale measurement | Power off or disconnect anchor ranging feed; wait beyond configured timeout | Transfers become disabled/rejected |
| In-flight boundary crossing | Start a larger file near 1.0 m, move beyond threshold while transfer remains active | Transfer aborts after the new adverse measurement; no partial final file remains |
| Peer loss and recovery | Turn one ESP32 off and back on | Peer transitions from active to expired and is rediscovered |
| GUI persistence | Repeated status refreshes, transfers and retrievals | Routine commands do not repeatedly trigger USB-port-induced resets |
| Resource characterization | Log free heap, queue drops, elapsed transfer time, frame counts | Produce measurements suitable for future quantitative analysis |

### 12.3 Research-oriented experimental design

For a future controlled report, physical ground truth should be measured independently (e.g., with a tape measure or calibrated fixture). Record trials at distances on both sides of 2 m, under line-of-sight and obstruction conditions, with controlled movement speed and known file sizes. The primary response variable could be **transfer-denial latency after a measured threshold crossing**; further dependent variables include false admission, false rejection, ranging error, queue drops, transfer time and throughput. Report distributions across repeated trials and clearly separate observed measurements from configured software thresholds.

## 13. Limitations, Trade-offs, and Risks

1. **Two-node scope.** Distributed k-NN across multiple neighbors, multi-hop forwarding, and routing comparisons are not implemented; the present network is a direct peer link.
2. **Ranging asymmetry.** The anchor supplies the underlying physical measurement; the other ESP32 trusts forwarded distance telemetry.
3. **UWB frame validation.** Parser field interpretation and checksum behavior are not yet strict enough for research-grade metrology or safety assurance.
4. **Temporal uncertainty.** The forwarded telemetry does not carry the original measurement acquisition timestamp, so the tag-side age estimate can underestimate true staleness.
5. **Security.** Peers are not cryptographically authenticated; ESP-NOW payload encryption is disabled and CRC-32 is not adversarial protection.
6. **Throughput.** Stop-and-wait packets and USB serial chunk handshakes impose overhead. No measured throughput is currently provided.
7. **Flash and wear.** LittleFS stores a single bounded file; frequent flash writes and filesystem formatting require care in longer-term experiments.
8. **Scheduling guarantees.** Cooperative servicing improves responsiveness but does not establish worst-case deadlines or isolation from slow flash/I²C operations.
9. **Portability.** The current system is USB-powered and computer-assisted; battery management, fuel gauging, and stand-alone file selection/storage remain future work.
10. **Ranging versus communication.** Physical proximity alone is not a sufficient measure of link reliability. A later network should combine distance with packet delivery and resource metrics.

## 14. Future Development and Research Direction

The immediate engineering priority is **measurement validation**: establish the precise BU03 frame schema and checksum; quantify ranging behavior against physical ground truth; characterize transfer interruption latency and false policy decisions; and add instrumentation for task/queue timing. It would be premature to claim a new proximity-control algorithm or real-time guarantee before these baselines exist.

Subsequent optional phases could add a third or larger number of nodes with independently measured pairwise distances, a real local k-nearest-neighbor table, multi-hop relaying, alternative route-selection algorithms and benchmark comparisons. A future compact node could migrate to ESP32-S3, dedicated microSD storage, an OLED/button interface, a protected rechargeable 1S battery supply, USB-C charging and optional energy monitoring. These are design directions, **not present v0.4 features**.

A feasible research question emerging from the current code is: **How accurately and promptly can a constrained embedded system enforce a physical proximity policy under uncertain sensing, wireless loss and cooperative scheduling delays?** A second, more ambitious direction is adaptive ranging frequency versus topology freshness and energy use. Publication-worthy claims would require prior-art comparison, real measurements, reproducibility, and identification of a contribution beyond integrating established components.

## 15. Conclusion

ProxiMesh v0.4 integrates two independent communication technologies into one meaningful embedded application: UWB measures physical separation, while ESP-NOW carries peer discovery, ranging telemetry and reliable file-transfer messages without external infrastructure. The firmware enforces a fresh-measurement-based 2.00 m admission rule on both devices, and bounded file streaming, application acknowledgements and CRC-32 allow the microcontrollers to exchange binary files despite limited RAM and unreliable wireless delivery. A desktop GUI and on-device LCDs make the system observable and demonstrable.

The project is best understood as a **two-node cyber-physical networking prototype**, not yet a full decentralized mesh or a complete experimental research result. Its key achievement is a coherent physical-input → embedded-state → communication-action loop. The most valuable next step is controlled measurement of the proximity gate and its response time, followed by multi-node topology and routing research only after the underlying ranging and protocol behavior have been characterized.

## References and Implementation Sources

[1] ProxiMesh project source, **`ProxiMesh_v04/ProxiMesh_v04.ino`**, firmware reviewed for this report, version 0.4 (2026).

[2] ProxiMesh project source, **`proximesh_gui.py`**, Windows interface reviewed for this report, version 0.4 (2026).

[3] ProxiMesh project documentation, **`README.md`**, version 0.4, implementation, wiring, tests and known limitations (2026).

[4] Espressif Systems, **ESP-NOW Programming Guide**, ESP-IDF 5.4.1. https://docs.espressif.com/projects/esp-idf/en/v5.4.1/esp32/api-reference/network/esp_now.html

[5] Espressif Systems, **FreeRTOS (ESP-IDF) Queue API Documentation**. https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/system/freertos_idf.html

[6] Ai-Thinker, **UWB Module Series: BU03/BU03-Kit Firmware and Development Guide**, including AT-command resources. https://docs.ai-thinker.com/en/uwb_1/index.html

## Appendix A. Reproduction and Configuration Summary

| Parameter | v0.4 configured value |
|---|---|
| Wi-Fi / ESP-NOW channel | 6 |
| BU03 UART baud | 115200 |
| UWB telemetry interval | 250 ms |
| HELLO interval | 1,500 ms |
| Peer alive window | 10,000 ms |
| UWB freshness window | 1,600 ms |
| Transfer distance threshold | 2,000 mm |
| Application ACK timeout | 600 ms |
| Maximum send attempts | 4 |
| File DATA payload | 220 bytes |
| Maximum file size | 128 KiB |
| ESP-NOW receive queue | 20 packet records |
| UWB UART drain budget | 512 bytes per service call |
| Stored received-file path | `/received.bin` |

**Firmware commands through ESP32 USB serial:** `PC_HELP`, `PC_INFO`, `PC_STATUS`, `PC_DISTANCES`, `PC_NEIGHBORS`, `PC_UWB_BYTES`, `PC_UWB_RAW ON`, `PC_UWB_RAW OFF`; file operations use `PC_SEND <node> <bytes>` and `PC_GET` with binary data handled by the GUI/serial utility.

**Desktop startup:** install Python dependencies from the project's requirements file, flash the v0.4 sketch to both nodes using Arduino-ESP32 3.x, and run `py proximesh_gui.py`. Connect to the ESP32 COM ports through the GUI. BU03 factory configuration is accessible through the separate TTL COM ports and is not an Arduino-board selection.
