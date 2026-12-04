/*
  ProxiMesh ESP-NOW PoC v0.2
  Target: ESP32-WROOM development boards, Arduino-ESP32 core 3.x

  Flash this same sketch three times, changing NODE_ID to 1, 2, and 3.
  No router/access point is used. All nodes run ESP-NOW on a fixed channel.

  The computer talks to a node through its USB serial port using the included
  proximesh_host.py utility. The sending node streams PC bytes to a peer in
  acknowledged ESP-NOW chunks. The receiving node stores the result in LittleFS.

  IMPORTANT: This is an unauthenticated lab proof of concept. Do not use on
  networks or with files that require security/privacy.
*/

#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <LittleFS.h>
#include <LiquidCrystal_I2C.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include "ProxiMesh_UWB.h" // UWB_PATCH_V03
#include <esp_mac.h>

// ============================ CONFIG ============================
#define NODE_ID 2                   // Set to 1, 2, or 3 on each board
#define ESPNOW_CHANNEL 6            // Every node must use the same channel
#define LCD_I2C_ADDRESS 0x27        // Common alternatives: 0x3F
#define LCD_SDA_PIN 21
#define LCD_SCL_PIN 22

static constexpr uint8_t NODE_BROADCAST = 255;
static constexpr size_t MAX_NOW_FRAME = 250;   // ESP-NOW v1-compatible
static constexpr size_t DATA_CHUNK = 220;      // Header + chunk < 250 bytes
static constexpr uint32_t MAX_FILE_BYTES = 128 * 1024;
static constexpr uint32_t PEER_ALIVE_MS = 10000;
static constexpr uint32_t HELLO_INTERVAL_MS = 1500;
static constexpr uint32_t ACK_TIMEOUT_MS = 600;
static constexpr uint8_t MAX_SEND_ATTEMPTS = 4;
static constexpr char RECEIVED_PATH[] = "/received.bin";
static constexpr uint16_t PACKET_MAGIC = 0x5058; // 'XP' on little-endian ESP32
static constexpr uint8_t PROTOCOL_VERSION = 1;

LiquidCrystal_I2C lcd(LCD_I2C_ADDRESS, 16, 2);

// ============================ WIRE PROTOCOL ============================
enum MessageType : uint8_t {
  MSG_HELLO = 1,
  MSG_FILE_BEGIN = 2,
  MSG_FILE_DATA = 3,
  MSG_FILE_END = 4,
  MSG_FILE_ABORT = 5,
  MSG_ACK = 6,
  MSG_UWB_DISTANCE = 7
};

struct __attribute__((packed)) PacketHeader {
  uint16_t magic;
  uint8_t version;
  uint8_t type;
  uint8_t srcNode;
  uint8_t dstNode;
  uint16_t transferId;
  uint16_t sequence;
  uint16_t payloadLength;
};
static_assert(sizeof(PacketHeader) == 12, "Unexpected packet header layout");
static_assert(sizeof(PacketHeader) + DATA_CHUNK <= MAX_NOW_FRAME,
              "ESP-NOW packet exceeds conservative 250-byte limit");

struct RxPacket {
  uint8_t sourceMac[6];
  uint16_t length;
  uint8_t data[MAX_NOW_FRAME];
};

struct PeerInfo {
  bool known = false;
  uint8_t mac[6] = {0};
  uint32_t lastSeen = 0;
};

QueueHandle_t rxQueue = nullptr;
volatile uint32_t droppedPackets = 0;
PeerInfo peers[4]; // valid node IDs are 1..3

bool ackReady = false;
uint8_t ackFrom = 0;
uint8_t ackedMessageType = 0;
uint8_t ackStatus = 1;
uint16_t ackTransferId = 0;
uint16_t ackSequence = 0;

File receiveFile;
bool receiveActive = false;
uint16_t receiveTransferId = 0;
uint32_t receiveExpectedSize = 0;
uint32_t receiveBytes = 0;
uint16_t receiveExpectedSequence = 0;
uint32_t receiveCrcState = 0xFFFFFFFFUL;
uint16_t lastCompletedTransferId = 0;
uint32_t lastCompletedSize = 0;

uint16_t nextTransferId = 1;
uint32_t lastHelloAt = 0;
char displayStatus[17] = "STARTING";
char serialLine[100];
size_t serialLineLength = 0;

static const uint8_t BROADCAST_MAC[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

// ============================ UTILITIES ============================
void lcdWriteLine(uint8_t row, const String &text) {
  String line = text.substring(0, 16);
  while (line.length() < 16) line += ' ';
  lcd.setCursor(0, row);
  lcd.print(line);
}

uint8_t peerCount() {
  uint8_t count = 0;
  uint32_t now = millis();
  for (uint8_t id = 1; id <= 3; ++id) {
    if (id != NODE_ID && peers[id].known && (now - peers[id].lastSeen) < PEER_ALIVE_MS) {
      ++count;
    }
  }
  return count;
}

void refreshLCD() {
  lcdWriteLine(0, "ProxiMesh Node " + String(NODE_ID));
  if (strcmp(displayStatus, "READY") == 0) {
    lcdWriteLine(1, UWB::lcdSummary(peerCount()));
  } else {
    lcdWriteLine(1, String(displayStatus));
  }
}

void setStatus(const char *status) {
  strncpy(displayStatus, status, sizeof(displayStatus) - 1);
  displayStatus[sizeof(displayStatus) - 1] = '\0';
  Serial.printf("[N%u] %s\n", NODE_ID, displayStatus);
  refreshLCD();
}

void printMac(const uint8_t *mac, char *out, size_t outSize) {
  snprintf(out, outSize, "%02X:%02X:%02X:%02X:%02X:%02X",
           mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
}

uint32_t crc32Update(uint32_t crc, const uint8_t *data, size_t length) {
  for (size_t i = 0; i < length; ++i) {
    crc ^= data[i];
    for (uint8_t bit = 0; bit < 8; ++bit) {
      crc = (crc & 1U) ? ((crc >> 1) ^ 0xEDB88320UL) : (crc >> 1);
    }
  }
  return crc;
}

uint32_t crc32Finish(uint32_t crcState) {
  return crcState ^ 0xFFFFFFFFUL;
}

bool ensurePeer(const uint8_t *mac) {
  if (esp_now_is_peer_exist(mac)) return true;

  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = ESPNOW_CHANNEL;
  peer.ifidx = WIFI_IF_STA;
  peer.encrypt = false;
  esp_err_t result = esp_now_add_peer(&peer);
  return result == ESP_OK || result == ESP_ERR_ESPNOW_EXIST;
}

void updatePeer(uint8_t nodeId, const uint8_t *mac) {
  if (nodeId < 1 || nodeId > 3 || nodeId == NODE_ID) return;
  if (peers[nodeId].known && memcmp(peers[nodeId].mac, mac, 6) != 0) {
    // A node ID appeared with a new MAC. Remove the old peer entry if present.
    if (esp_now_is_peer_exist(peers[nodeId].mac)) {
      esp_now_del_peer(peers[nodeId].mac);
    }
  }
  memcpy(peers[nodeId].mac, mac, 6);
  peers[nodeId].known = true;
  peers[nodeId].lastSeen = millis();
  ensurePeer(mac);
}

bool getPeerMac(uint8_t nodeId, uint8_t *outMac, bool requireFresh = true) {
  if (nodeId < 1 || nodeId > 3 || nodeId == NODE_ID || !peers[nodeId].known) return false;
  if (requireFresh && (millis() - peers[nodeId].lastSeen) > PEER_ALIVE_MS) return false;
  memcpy(outMac, peers[nodeId].mac, 6);
  return true;
}

esp_err_t sendRawPacket(const uint8_t *mac, uint8_t dstNode, uint8_t type,
                        uint16_t transferId, uint16_t sequence,
                        const uint8_t *payload, uint16_t payloadLength) {
  if (payloadLength + sizeof(PacketHeader) > MAX_NOW_FRAME) return ESP_ERR_INVALID_SIZE;
  if (!ensurePeer(mac)) return ESP_FAIL;

  uint8_t frame[MAX_NOW_FRAME];
  PacketHeader header = {};
  header.magic = PACKET_MAGIC;
  header.version = PROTOCOL_VERSION;
  header.type = type;
  header.srcNode = NODE_ID;
  header.dstNode = dstNode;
  header.transferId = transferId;
  header.sequence = sequence;
  header.payloadLength = payloadLength;
  memcpy(frame, &header, sizeof(header));
  if (payloadLength > 0 && payload != nullptr) {
    memcpy(frame + sizeof(header), payload, payloadLength);
  }
  return esp_now_send(mac, frame, sizeof(header) + payloadLength);
}

void sendHello() {
  sendRawPacket(BROADCAST_MAC, NODE_BROADCAST, MSG_HELLO, 0, 0, nullptr, 0);
  lastHelloAt = millis();
}

void sendAck(const uint8_t *mac, uint8_t destinationNode, uint8_t originalType,
             uint16_t transferId, uint16_t sequence, uint8_t status) {
  uint8_t payload[2] = {originalType, status};
  // ACKs are not themselves acknowledged. Lost ACKs cause the sender to retry;
  // the receiver recognizes duplicate BEGIN/DATA/END messages.
  sendRawPacket(mac, destinationNode, MSG_ACK, transferId, sequence, payload, sizeof(payload));
}

bool sendReliable(uint8_t destinationNode, const uint8_t *destinationMac,
                  uint8_t type, uint16_t transferId, uint16_t sequence,
                  const uint8_t *payload, uint16_t payloadLength) {
  for (uint8_t attempt = 0; attempt < MAX_SEND_ATTEMPTS; ++attempt) {
    ackReady = false;
    esp_err_t result = sendRawPacket(destinationMac, destinationNode, type,
                                     transferId, sequence, payload, payloadLength);
    if (result != ESP_OK) {
      pollIncomingPackets();
    UWB::poll();
      delay(20);
      continue;
    }

    uint32_t started = millis();
    while ((millis() - started) < ACK_TIMEOUT_MS) {
      pollIncomingPackets();
    UWB::poll();
      if (ackReady && ackFrom == destinationNode &&
          ackTransferId == transferId && ackSequence == sequence &&
          ackedMessageType == type) {
        bool ok = (ackStatus == 0);
        ackReady = false;
        return ok;
      }
      delay(1);
    }
  }
  return false;
}

bool waitForPeer(uint8_t nodeId, uint8_t *macOut, uint32_t timeoutMs) {
  uint32_t started = millis();
  while (millis() - started < timeoutMs) {
    pollIncomingPackets();
    UWB::poll();
    if ((millis() - lastHelloAt) >= HELLO_INTERVAL_MS) sendHello();
    if (getPeerMac(nodeId, macOut, true)) return true;
    delay(5);
  }
  return false;
}

// ============================ ESP-NOW RECEIVE CALLBACK ============================
// Keep callback short: copy into a queue; do filesystem work in the main task.
void onNowReceive(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  if (info == nullptr || info->src_addr == nullptr || data == nullptr ||
      len < (int)sizeof(PacketHeader) || len > (int)MAX_NOW_FRAME || rxQueue == nullptr) {
    return;
  }
  RxPacket packet;
  memcpy(packet.sourceMac, info->src_addr, 6);
  packet.length = (uint16_t)len;
  memcpy(packet.data, data, len);
  if (xQueueSend(rxQueue, &packet, 0) != pdTRUE) {
    ++droppedPackets;
  }
}

void handleFileBegin(const PacketHeader &h, const uint8_t *payload,
                     const uint8_t *sourceMac) {
  if (h.payloadLength != sizeof(uint32_t)) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_BEGIN, h.transferId, h.sequence, 1);
    return;
  }
  uint32_t fileSize = 0;
  memcpy(&fileSize, payload, sizeof(fileSize));

  // Idempotent response if the BEGIN acknowledgement was lost.
  if (receiveActive && receiveTransferId == h.transferId) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_BEGIN, h.transferId, h.sequence, 0);
    return;
  }

  if (fileSize > MAX_FILE_BYTES) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_BEGIN, h.transferId, h.sequence, 1);
    setStatus("SIZE REJECTED");
    return;
  }

  if (receiveFile) receiveFile.close();
  receiveActive = false;
  if (LittleFS.exists(RECEIVED_PATH)) LittleFS.remove(RECEIVED_PATH);

  uint32_t total = LittleFS.totalBytes();
  uint32_t used = LittleFS.usedBytes();
  uint32_t freeBytes = (total > used) ? (total - used) : 0;
  if (fileSize + 512U > freeBytes) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_BEGIN, h.transferId, h.sequence, 1);
    setStatus("FLASH FULL");
    return;
  }

  receiveFile = LittleFS.open(RECEIVED_PATH, "w");
  if (!receiveFile) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_BEGIN, h.transferId, h.sequence, 1);
    setStatus("FILE OPEN ERR");
    return;
  }

  receiveActive = true;
  receiveTransferId = h.transferId;
  receiveExpectedSize = fileSize;
  receiveBytes = 0;
  receiveExpectedSequence = 0;
  receiveCrcState = 0xFFFFFFFFUL;
  setStatus("RECEIVING");
  sendAck(sourceMac, h.srcNode, MSG_FILE_BEGIN, h.transferId, h.sequence, 0);
}

void handleFileData(const PacketHeader &h, const uint8_t *payload,
                    const uint8_t *sourceMac) {
  if (!receiveActive || h.transferId != receiveTransferId) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_DATA, h.transferId, h.sequence, 1);
    return;
  }

  // Re-ACK duplicate sequence numbers without writing the same bytes twice.
  if (h.sequence < receiveExpectedSequence) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_DATA, h.transferId, h.sequence, 0);
    return;
  }
  if (h.sequence != receiveExpectedSequence ||
      receiveBytes + h.payloadLength > receiveExpectedSize || !receiveFile) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_DATA, h.transferId, h.sequence, 1);
    return;
  }

  size_t written = receiveFile.write(payload, h.payloadLength);
  if (written != h.payloadLength) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_DATA, h.transferId, h.sequence, 1);
    setStatus("FLASH WRITE ERR");
    return;
  }
  receiveCrcState = crc32Update(receiveCrcState, payload, h.payloadLength);
  receiveBytes += h.payloadLength;
  ++receiveExpectedSequence;
  sendAck(sourceMac, h.srcNode, MSG_FILE_DATA, h.transferId, h.sequence, 0);
}

void handleFileEnd(const PacketHeader &h, const uint8_t *payload,
                   const uint8_t *sourceMac) {
  if (h.payloadLength != sizeof(uint32_t)) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_END, h.transferId, h.sequence, 1);
    return;
  }
  uint32_t senderCrc = 0;
  memcpy(&senderCrc, payload, sizeof(senderCrc));

  // If the END ACK was lost, report success for a duplicate END.
  if (!receiveActive && h.transferId == lastCompletedTransferId &&
      receiveBytes == lastCompletedSize) {
    sendAck(sourceMac, h.srcNode, MSG_FILE_END, h.transferId, h.sequence, 0);
    return;
  }

  bool valid = receiveActive && h.transferId == receiveTransferId &&
               receiveBytes == receiveExpectedSize &&
               crc32Finish(receiveCrcState) == senderCrc;
  if (receiveFile) receiveFile.close();

  if (valid) {
    receiveActive = false;
    lastCompletedTransferId = h.transferId;
    lastCompletedSize = receiveBytes;
    sendAck(sourceMac, h.srcNode, MSG_FILE_END, h.transferId, h.sequence, 0);
    setStatus("FILE RECEIVED");
    Serial.printf("[N%u] Received %lu bytes; CRC32 %08lX\n", NODE_ID,
                  (unsigned long)receiveBytes, (unsigned long)senderCrc);
  } else {
    receiveActive = false;
    if (LittleFS.exists(RECEIVED_PATH)) LittleFS.remove(RECEIVED_PATH);
    sendAck(sourceMac, h.srcNode, MSG_FILE_END, h.transferId, h.sequence, 1);
    setStatus("CRC/END ERROR");
  }
}

void dispatchPacket(const RxPacket &packet) {
  PacketHeader h;
  memcpy(&h, packet.data, sizeof(h));
  if (h.magic != PACKET_MAGIC || h.version != PROTOCOL_VERSION ||
      sizeof(PacketHeader) + h.payloadLength != packet.length) return;
  if (h.dstNode != NODE_ID && h.dstNode != NODE_BROADCAST) return;
  if (h.srcNode < 1 || h.srcNode > 3 || h.srcNode == NODE_ID) return;

  updatePeer(h.srcNode, packet.sourceMac);
  const uint8_t *payload = packet.data + sizeof(PacketHeader);

  switch (h.type) {
    case MSG_HELLO:
      break;

    case MSG_ACK:
      if (h.payloadLength >= 2) {
        ackFrom = h.srcNode;
        ackTransferId = h.transferId;
        ackSequence = h.sequence;
        ackedMessageType = payload[0];
        ackStatus = payload[1];
        ackReady = true;
      }
      break;

    case MSG_FILE_BEGIN:
      if (h.dstNode == NODE_ID) handleFileBegin(h, payload, packet.sourceMac);
      break;

    case MSG_FILE_DATA:
      if (h.dstNode == NODE_ID) handleFileData(h, payload, packet.sourceMac);
      break;

    case MSG_FILE_END:
      if (h.dstNode == NODE_ID) handleFileEnd(h, payload, packet.sourceMac);
      break;

    case MSG_UWB_DISTANCE:
      if (h.dstNode == NODE_ID) UWB::acceptRemote(h.srcNode, payload, h.payloadLength);
      break;

    case MSG_FILE_ABORT:
      if (receiveActive && h.transferId == receiveTransferId) {
        if (receiveFile) receiveFile.close();
        receiveActive = false;
        if (LittleFS.exists(RECEIVED_PATH)) LittleFS.remove(RECEIVED_PATH);
        setStatus("TRANSFER ABORT");
      }
      break;

    default:
      break;
  }
}

void pollIncomingPackets() {
  if (rxQueue == nullptr) return;
  RxPacket packet;
  while (xQueueReceive(rxQueue, &packet, 0) == pdTRUE) {
    dispatchPacket(packet);
  }
}

// ============================ SERIAL HOST INTERFACE ============================
bool readSerialExact(uint8_t *buffer, size_t needed, uint32_t timeoutMs) {
  size_t received = 0;
  uint32_t lastProgress = millis();
  while (received < needed) {
    int available = Serial.available();
    if (available > 0) {
      size_t take = min((size_t)available, needed - received);
      size_t n = Serial.readBytes(buffer + received, take);
      if (n > 0) {
        received += n;
        lastProgress = millis();
      }
    } else {
      pollIncomingPackets();
    UWB::poll();
      if ((millis() - lastHelloAt) >= HELLO_INTERVAL_MS) sendHello();
      if (millis() - lastProgress > timeoutMs) return false;
      delay(1);
    }
  }
  return true;
}

void sendAbort(const uint8_t *mac, uint8_t destinationNode, uint16_t transferId) {
  sendRawPacket(mac, destinationNode, MSG_FILE_ABORT, transferId, 0, nullptr, 0);
}

void commandSendFile(uint8_t destinationNode, uint32_t fileSize) {
  if (destinationNode < 1 || destinationNode > 3 || destinationNode == NODE_ID) {
    Serial.println("SERIAL_SEND_DONE FAIL BAD_DESTINATION");
    return;
  }
  if (fileSize > MAX_FILE_BYTES) {
    Serial.println("SERIAL_SEND_DONE FAIL FILE_TOO_LARGE");
    return;
  }

  setStatus("FINDING PEER");
  uint8_t destinationMac[6];
  if (!waitForPeer(destinationNode, destinationMac, 8000)) {
    setStatus("PEER NOT FOUND");
    Serial.println("SERIAL_SEND_DONE FAIL PEER_NOT_FOUND");
    return;
  }

  uint16_t transferId = (uint16_t)((millis() ^ (NODE_ID << 12) ^ ++nextTransferId) & 0xFFFFU);
  if (transferId == 0) transferId = ++nextTransferId;
  uint32_t payloadSize = fileSize;

  setStatus("START TRANSFER");
  if (!sendReliable(destinationNode, destinationMac, MSG_FILE_BEGIN, transferId, 0,
                    (const uint8_t *)&payloadSize, sizeof(payloadSize))) {
    setStatus("BEGIN FAILED");
    Serial.println("SERIAL_SEND_DONE FAIL BEGIN_FAILED");
    return;
  }

  Serial.printf("SERIAL_READY %lu\n", (unsigned long)fileSize);
  uint32_t remaining = fileSize;
  uint16_t sequence = 0;
  uint32_t crcState = 0xFFFFFFFFUL;
  uint8_t chunk[DATA_CHUNK];

  while (remaining > 0) {
    uint16_t n = (uint16_t)min((uint32_t)DATA_CHUNK, remaining);
    Serial.printf("SERIAL_CHUNK %u\n", n);
    Serial.flush();

    if (!readSerialExact(chunk, n, 20000)) {
      sendAbort(destinationMac, destinationNode, transferId);
      setStatus("SERIAL TIMEOUT");
      Serial.println("SERIAL_SEND_DONE FAIL SERIAL_TIMEOUT");
      return;
    }

    crcState = crc32Update(crcState, chunk, n);
    if (!sendReliable(destinationNode, destinationMac, MSG_FILE_DATA, transferId,
                      sequence, chunk, n)) {
      sendAbort(destinationMac, destinationNode, transferId);
      setStatus("CHUNK SEND ERR");
      Serial.println("SERIAL_SEND_DONE FAIL CHUNK_FAILED");
      return;
    }

    remaining -= n;
    ++sequence;
  }

  uint32_t finalCrc = crc32Finish(crcState);
  if (!sendReliable(destinationNode, destinationMac, MSG_FILE_END, transferId, 0,
                    (const uint8_t *)&finalCrc, sizeof(finalCrc))) {
    sendAbort(destinationMac, destinationNode, transferId);
    setStatus("END/CRC FAILED");
    Serial.println("SERIAL_SEND_DONE FAIL END_OR_CRC_FAILED");
    return;
  }

  setStatus("SEND COMPLETE");
  Serial.printf("SERIAL_SEND_DONE OK %lu CRC32=%08lX\n",
                (unsigned long)fileSize, (unsigned long)finalCrc);
  setStatus("READY");
}

void commandGetFile() {
  if (!LittleFS.exists(RECEIVED_PATH)) {
    Serial.println("SERIAL_ERROR NO_RECEIVED_FILE");
    return;
  }
  File f = LittleFS.open(RECEIVED_PATH, "r");
  if (!f) {
    Serial.println("SERIAL_ERROR FILE_OPEN_FAILED");
    return;
  }
  uint32_t fileSize = f.size();
  Serial.printf("SERIAL_FILE %lu\n", (unsigned long)fileSize);
  Serial.flush();

  uint8_t buffer[512];
  while (f.available()) {
    size_t n = f.read(buffer, sizeof(buffer));
    if (n == 0) break;
    size_t offset = 0;
    while (offset < n) {
      size_t wrote = Serial.write(buffer + offset, n - offset);
      if (wrote == 0) delay(1);
      else offset += wrote;
    }
  }
  f.close();
  Serial.print("\nSERIAL_FILE_DONE\n");
  Serial.flush();
}

void commandInfo() {
  char mac[20];
  uint8_t ownMac[6];
  esp_read_mac(ownMac, ESP_MAC_WIFI_STA);
  printMac(ownMac, mac, sizeof(mac));
  Serial.printf("SERIAL_INFO NODE=%u MAC=%s CHANNEL=%u PEERS=%u RX_FILE=%u DROPPED=%lu\n",
                NODE_ID, mac, ESPNOW_CHANNEL, peerCount(),
                LittleFS.exists(RECEIVED_PATH) ? 1 : 0,
                (unsigned long)droppedPackets);
  for (uint8_t id = 1; id <= 3; ++id) {
    if (id != NODE_ID && peers[id].known) {
      char peerMac[20];
      printMac(peers[id].mac, peerMac, sizeof(peerMac));
      Serial.printf("SERIAL_PEER ID=%u MAC=%s AGE_MS=%lu\n", id, peerMac,
                    (unsigned long)(millis() - peers[id].lastSeen));
    }
  }
  Serial.println("SERIAL_INFO_DONE");
}

void processSerialLine(const char *line) {
  unsigned int destination = 0;
  unsigned long fileSize = 0;
  if (sscanf(line, "PC_SEND %u %lu", &destination, &fileSize) == 2) {
    if (destination > 255) {
      Serial.println("SERIAL_SEND_DONE FAIL BAD_DESTINATION");
      return;
    }
    commandSendFile((uint8_t)destination, (uint32_t)fileSize);
    return;
  }
  if (strcmp(line, "PC_GET") == 0) {
    commandGetFile();
    return;
  }
  if (strcmp(line, "PC_INFO") == 0) {
    commandInfo();
    return;
  }
  if (strcmp(line, "PC_DISTANCES") == 0) {
    UWB::printStatus();
    return;
  }
  if (strcmp(line, "PC_UWB_RAW ON") == 0) {
    UWB::setRawLogging(true);
    return;
  }
  if (strcmp(line, "PC_UWB_RAW OFF") == 0) {
    UWB::setRawLogging(false);
    return;
  }
  if (strcmp(line, "PC_HELP") == 0) {
    Serial.println("SERIAL_HELP PC_INFO | PC_GET | PC_SEND <destination-node-id> <size-bytes>");
    return;
  }
  Serial.println("SERIAL_ERROR UNKNOWN_COMMAND");
}

void processSerialCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      serialLine[serialLineLength] = '\0';
      if (serialLineLength > 0) processSerialLine(serialLine);
      serialLineLength = 0;
    } else if (serialLineLength < sizeof(serialLine) - 1) {
      serialLine[serialLineLength++] = c;
    } else {
      serialLineLength = 0;
      Serial.println("SERIAL_ERROR COMMAND_TOO_LONG");
    }
  }
}

// UWB v0.3: send the anchor's filtered range to node 2 via ESP-NOW.
// This is one-way telemetry. The factory BU03-Kit tag does not report ranges.
void publishUwbToTag() {
  if (NODE_ID != 1) return;
  static uint32_t lastPublish = 0;
  if (millis() - lastPublish < UWB::OUTPUT_INTERVAL_MS) return;
  lastPublish = millis();
  uint32_t mm = 0;
  uint8_t tagMac[6];
  if (!UWB::localDistanceForBroadcast(mm)) return;
  if (!getPeerMac(2, tagMac, true)) return;
  uint8_t payload[4] = {(uint8_t)mm, (uint8_t)(mm >> 8),
                        (uint8_t)(mm >> 16), (uint8_t)(mm >> 24)};
  sendRawPacket(tagMac, 2, MSG_UWB_DISTANCE, 0, 0, payload, sizeof(payload));
}

// ============================ SETUP / LOOP ============================
void setup() {
  Serial.begin(115200);
  Serial.setTimeout(100);
  delay(250);

  Wire.begin(LCD_SDA_PIN, LCD_SCL_PIN);
  lcd.init();
  lcd.backlight();
  lcdWriteLine(0, "ProxiMesh Node " + String(NODE_ID));
  lcdWriteLine(1, "Starting radio");

  // LittleFS may format its partition if the existing filesystem cannot mount.
  if (!LittleFS.begin(true)) {
    setStatus("LITTLEFS ERROR");
    while (true) delay(1000);
  }

  rxQueue = xQueueCreate(20, sizeof(RxPacket));
  if (rxQueue == nullptr) {
    setStatus("QUEUE ERROR");
    while (true) delay(1000);
  }

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  delay(100);
  esp_err_t channelResult = esp_wifi_set_channel(ESPNOW_CHANNEL, WIFI_SECOND_CHAN_NONE);
  if (channelResult != ESP_OK) {
    Serial.printf("Could not set Wi-Fi channel: %d\n", (int)channelResult);
  }

  if (esp_now_init() != ESP_OK) {
    setStatus("ESPNOW ERROR");
    while (true) delay(1000);
  }
  esp_now_register_recv_cb(onNowReceive);

  if (!ensurePeer(BROADCAST_MAC)) {
    setStatus("BCAST PEER ERR");
    while (true) delay(1000);
  }

  uint8_t ownMac[6];
  esp_read_mac(ownMac, ESP_MAC_WIFI_STA);
  char macString[20];
  printMac(ownMac, macString, sizeof(macString));
  Serial.printf("BOOT NODE=%u MAC=%s CHANNEL=%u MAX_FILE=%lu\n",
                NODE_ID, macString, ESPNOW_CHANNEL, (unsigned long)MAX_FILE_BYTES);

  nextTransferId = (uint16_t)((millis() + NODE_ID * 977U) & 0xFFFFU);
  if (nextTransferId == 0) nextTransferId = NODE_ID;
  UWB::begin(NODE_ID);
  setStatus("READY");
  sendHello();
}

void loop() {
  pollIncomingPackets();
    UWB::poll();
  processSerialCommands();
  publishUwbToTag();

  if ((millis() - lastHelloAt) >= HELLO_INTERVAL_MS) sendHello();

  static uint32_t lastLcdUpdate = 0;
  if ((millis() - lastLcdUpdate) >= 1000) {
    refreshLCD();
    lastLcdUpdate = millis();
  }
  delay(1);
}
