/*
 ProxiMesh v0.4 - two-node UWB-gated ESP-NOW + desktop GUI proof of concept
 Target: ESP32-WROOM-32, Arduino-ESP32 core 3.x
 Board 1: NODE_ID=1 + Ai-Thinker BU03-Kit configured as TWR ANCHOR
 Board 2: NODE_ID=2 + Ai-Thinker BU03-Kit configured as TWR TAG

 Node 1 BU03-Kit PA2 (UART2 TX, 3.3V) -> ESP32 Node 1 GPIO16 (RX2)
 Node 1 BU03-Kit GND -> Node 1 ESP32 GND.
 Node 2 BU03-Kit needs only UWB operation/power, no serial data line.
 Each BU03-Kit and ESP32 are powered independently by USB.

 Retains PC_INFO, PC_SEND, PC_GET, PC_DISTANCES and UART diagnostics.
 Adds PC_STATUS, a two-sided measured-distance gate (<=2.00 m), continuous
 gate checks during each transfer, and LCD/background-service improvements.
 NO router, NO microSD, NO battery required. No encryption/authentication.
 Install on BOTH nodes (the UWB telemetry payload changed from v0.3).

 Vendor UART2 framing documented as 0xAA, length, version, 32 data bytes,
 checksum, 0x55. Firmware variants differ in length/checksum conventions;
 verify output against BU03 OLED before relying on distances.
*/

#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_mac.h>
#include <LittleFS.h>
#include <LiquidCrystal_I2C.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

// =============== USER CONFIGURATION ===============
#define NODE_ID 2   // FLASH NODE 1 WITH 1; NODE 2 WITH 2
#define ESPNOW_CHANNEL 6
#define LCD_I2C_ADDRESS 0x27 // try 0x3F if needed
#define LCD_SDA_PIN 21
#define LCD_SCL_PIN 22
#define BU03_UART_RX_PIN 16
#define BU03_UART_BAUD 115200

// Factory-firmware UART2 checksum convention needs validation from live frames.
// false = log suspected checksum failures; use structurally valid and in-range
// distances for bring-up. true = reject frames with checksum mismatch.
static constexpr bool UWB_STRICT_CHECKSUM = false;
static constexpr uint8_t UWB_FRAME_LENGTH = 37;
// Fail closed if no recent, plausible UWB reading. Distance is not an exact
// safety boundary: ranging uncertainty, reporting delay, and RF loss apply.
static constexpr uint32_t UWB_FRESH_MS = 1600;
static constexpr uint32_t UWB_TX_INTERVAL_MS = 250;
static constexpr uint32_t UWB_MAX_TRANSFER_MM = 2000;

static constexpr uint32_t UWB_MIN_MM = 50;
static constexpr uint32_t UWB_MAX_MM = 50000;

static constexpr uint8_t NODE_BROADCAST = 255;
static constexpr size_t MAX_NOW_FRAME = 250;
static constexpr size_t DATA_CHUNK = 220;
static constexpr uint32_t MAX_FILE_BYTES = 128 * 1024;
static constexpr uint32_t PEER_ALIVE_MS = 10000;
static constexpr uint32_t HELLO_INTERVAL_MS = 1500;
static constexpr uint32_t ACK_TIMEOUT_MS = 600;
static constexpr uint8_t MAX_SEND_ATTEMPTS = 4;
static constexpr char RECEIVED_PATH[] = "/received.bin";
static constexpr uint16_t PACKET_MAGIC = 0x5058;
static constexpr uint8_t PROTOCOL_VERSION = 1;
static const uint8_t BROADCAST_MAC[6] = {255,255,255,255,255,255};

LiquidCrystal_I2C lcd(LCD_I2C_ADDRESS, 16, 2);

// =============== ESP-NOW WIRE FORMAT ===============
enum MessageType : uint8_t {
  MSG_HELLO = 1, MSG_FILE_BEGIN = 2, MSG_FILE_DATA = 3,
  MSG_FILE_END = 4, MSG_FILE_ABORT = 5, MSG_ACK = 6,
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
static_assert(sizeof(PacketHeader) == 12, "PacketHeader must be 12 bytes");
static_assert(sizeof(PacketHeader) + DATA_CHUNK <= MAX_NOW_FRAME,
              "ESP-NOW frame must fit 250 bytes");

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
PeerInfo peers[3]; // index 1 and 2

bool ackReady = false;
uint8_t ackFrom = 0, ackedMessageType = 0, ackStatus = 1;
uint16_t ackTransferId = 0, ackSequence = 0;

File receiveFile;
bool receiveActive = false;
uint16_t receiveTransferId = 0;
uint32_t receiveExpectedSize = 0, receiveBytes = 0;
uint16_t receiveExpectedSequence = 0;
uint32_t receiveCrcState = 0xFFFFFFFFUL;
uint16_t lastCompletedTransferId = 0;
uint32_t lastCompletedSize = 0;

uint16_t nextTransferId = 1;
uint32_t lastHelloAt = 0;
char displayStatus[17] = "STARTING";
char serialLine[100];
size_t serialLineLength = 0;

// =============== UWB STATE / PARSER ===============
uint8_t uwbFrame[UWB_FRAME_LENGTH];
uint8_t uwbFramePosition = 0;
uint32_t uwbBytes = 0, uwbFrames = 0;
uint32_t uwbBadFormat = 0, uwbBadChecksum = 0, uwbRawMm = 0;
bool uwbRawEnabled = false, uwbValid = false;
float uwbFilteredMm = 0;
uint32_t uwbLocalUpdateAt = 0, uwbRemoteUpdateAt = 0;
uint32_t uwbRemoteMm = 0, uwbRemoteRawMm = 0, uwbUpdates = 0;
uint32_t lastUwbTx = 0, lastUwbRawPrint = 0;
uint8_t uartHistory[64] = {0};
uint8_t uartHistoryNext = 0;
uint8_t uartHistoryCount = 0;
uint8_t lastReliableStatus = 0; // 0=OK,1=receiver error,2=range,3=timeout
bool serialDownloading = false;
uint32_t statusUntil = 0;
uint32_t lastLcdService = 0;


void pollIncomingPackets();
void pollUwb();
void sendHello();
void publishUwb();

void lcdWriteLine(uint8_t row, const String &text) {
  static String lastText[2] = {"", ""};
  if (row > 1) return;
  String s = text.substring(0, 16);
  while (s.length() < 16) s += ' ';
  // Avoid continuously rewriting identical HD44780 lines over slow I2C.
  if (s == lastText[row]) return;
  lcd.setCursor(0, row);
  lcd.print(s);
  lastText[row] = s;
}
uint8_t peerCount() {
  uint8_t count = 0;
  for (uint8_t id = 1; id <= 2; ++id)
    if (id != NODE_ID && peers[id].known && millis()-peers[id].lastSeen < PEER_ALIVE_MS)
      ++count;
  return count;
}
bool uwbFresh() {
  if (NODE_ID == 1) return uwbValid && millis()-uwbLocalUpdateAt < UWB_FRESH_MS;
  return uwbValid && millis()-uwbRemoteUpdateAt < UWB_FRESH_MS;
}
float uwbDistanceM() {
  return NODE_ID == 1 ? uwbFilteredMm / 1000.0f : uwbRemoteMm / 1000.0f;
}
// An unfiltered recent sample is also checked: an EMA can lag when a peer
// crosses the 2 m boundary. A peer must be freshly discovered as well.
bool withinRange(uint8_t peerNode) {
  if (peerNode != (NODE_ID == 1 ? 2U : 1U) || !uwbFresh()) return false;
  if (peerCount() != 1) return false;
  uint32_t raw = NODE_ID == 1 ? uwbRawMm : uwbRemoteRawMm;
  uint32_t filtered = NODE_ID == 1 ? (uint32_t)(uwbFilteredMm + 0.5f) : uwbRemoteMm;
  return raw >= UWB_MIN_MM && raw <= UWB_MAX_TRANSFER_MM &&
         filtered >= UWB_MIN_MM && filtered <= UWB_MAX_TRANSFER_MM;
}
void refreshLCD() {
  uint8_t other = NODE_ID == 1 ? 2U : 1U;
  lcdWriteLine(0, "ProxiMesh Node " + String(NODE_ID));
  if (receiveActive || (millis() < statusUntil && strcmp(displayStatus, "READY"))) {
    lcdWriteLine(1, String(displayStatus));
  } else if (uwbFresh()) {
    char text[17];
    snprintf(text, sizeof(text), "N%u %.2fm %s", other, (double)uwbDistanceM(),
             withinRange(other) ? "GO" : "BLOCK");
    lcdWriteLine(1, String(text));
  } else {
    lcdWriteLine(1, "N" + String(other) + " UWB:STALE");
  }
}
void setStatus(const char *status) {
  strncpy(displayStatus, status, sizeof(displayStatus)-1);
  displayStatus[sizeof(displayStatus)-1] = '\0';
  statusUntil = millis() + 1200;
  if (!serialDownloading) Serial.printf("[N%u] %s\n", NODE_ID, displayStatus);
  refreshLCD();
}
void printMac(const uint8_t *mac, char *out, size_t size) {
  snprintf(out, size, "%02X:%02X:%02X:%02X:%02X:%02X",
           mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);
}
uint32_t crc32Update(uint32_t crc, const uint8_t *data, size_t size) {
  for (size_t i=0; i<size; ++i) {
    crc ^= data[i];
    for (uint8_t bit=0; bit<8; ++bit)
      crc = (crc&1U) ? ((crc>>1)^0xEDB88320UL) : crc>>1;
  }
  return crc;
}
uint32_t crc32Finish(uint32_t state) { return state ^ 0xFFFFFFFFUL; }

// =============== UWB UART2 PARSER ===============
void printUwbHex(const uint8_t *frame) {
  Serial.print("UWB_UART2_HEX ");
  for (size_t i=0; i<UWB_FRAME_LENGTH; ++i) {
    if (frame[i] < 16) Serial.print('0');
    Serial.print(frame[i], HEX);
    if (i+1 < UWB_FRAME_LENGTH) Serial.print(' ');
  }
  Serial.println();
}
void acceptUwbFrame(const uint8_t *f) {
  if (uwbRawEnabled && !serialDownloading && millis()-lastUwbRawPrint >= 1000) {
    printUwbHex(f);
    lastUwbRawPrint = millis();
  }
  if (f[0] != 0xAA || f[36] != 0x55 || f[2] != 0x01 ||
      (f[1] != 0x23 && f[1] != 0x25)) {
    ++uwbBadFormat;
    return;
  }
  // Documented sum modulo 256, from header through the last data byte.
  uint8_t checksum = 0;
  for (size_t i=0; i<35; ++i) checksum = (uint8_t)(checksum+f[i]);
  if (checksum != f[35]) {
    ++uwbBadChecksum;
    if (UWB_STRICT_CHECKSUM) return;
  }
  ++uwbFrames;
  // First four bytes of the 32-byte data array, little endian.
  // Factory firmware documents this as a filtered range slot; verify units
  // against the BU03-Kit OLED and raw frames before quantitative use.
  uint32_t mm = (uint32_t)f[3] | ((uint32_t)f[4]<<8) |
                ((uint32_t)f[5]<<16) | ((uint32_t)f[6]<<24);
  uwbRawMm = mm;
  if (mm < UWB_MIN_MM || mm > UWB_MAX_MM) return;
  if (!uwbValid || millis()-uwbLocalUpdateAt >= UWB_FRESH_MS)
    uwbFilteredMm = (float)mm;
  else
    uwbFilteredMm = 0.35f*(float)mm + 0.65f*uwbFilteredMm;
  uwbLocalUpdateAt = millis();
  uwbValid = true;
  ++uwbUpdates;
}
void feedUwbByte(uint8_t b) {
  ++uwbBytes;
  uartHistory[uartHistoryNext] = b;
  uartHistoryNext = (uint8_t)((uartHistoryNext + 1) % sizeof(uartHistory));
  if (uartHistoryCount < sizeof(uartHistory)) ++uartHistoryCount;
  if (uwbFramePosition == 0) {
    if (b == 0xAA) { uwbFrame[0] = b; uwbFramePosition = 1; }
    return;
  }
  uwbFrame[uwbFramePosition++] = b;
  if (uwbFramePosition == 3 &&
      ((uwbFrame[1] != 0x23 && uwbFrame[1] != 0x25) || uwbFrame[2] != 0x01)) {
    ++uwbBadFormat;
    uwbFramePosition = b == 0xAA ? 1 : 0;
    if (uwbFramePosition) uwbFrame[0] = 0xAA;
    return;
  }
  if (uwbFramePosition == UWB_FRAME_LENGTH) {
    acceptUwbFrame(uwbFrame);
    uwbFramePosition = 0;
  }
}
void pollUwb() {
  if (NODE_ID != 1) return;
  // Cap byte draining to maintain responsiveness to other subsystems.
  uint16_t budget = 512;
  while (budget-- && Serial2.available() > 0)
    feedUwbByte((uint8_t)Serial2.read());
}
void printUwbByteHistory() {
  Serial.print("UWB_LAST_BYTES ");
  uint8_t start = (uint8_t)((uartHistoryNext + sizeof(uartHistory) - uartHistoryCount) % sizeof(uartHistory));
  for (uint8_t i=0; i<uartHistoryCount; ++i) {
    uint8_t value=uartHistory[(start+i) % sizeof(uartHistory)];
    if (value<16) Serial.print('0');
    Serial.print(value,HEX);
    if (i+1<uartHistoryCount) Serial.print(' ');
  }
  Serial.println();
}
void printUwbStatus() {
  bool fresh = uwbFresh();
  uint32_t age = NODE_ID == 1 ? (millis()-uwbLocalUpdateAt)
                              : (millis()-uwbRemoteUpdateAt);
  Serial.printf("SERIAL_UWB ROLE=%s FRESH=%u DIST_M=%.3f AGE_MS=%lu SOURCE=%s\n",
                NODE_ID == 1 ? "ANCHOR" : "TAG", fresh ? 1U : 0U,
                fresh ? (double)uwbDistanceM() : -1.0,
                (unsigned long)(uwbValid ? age : 0),
                NODE_ID == 1 ? "UART2" : "ESPNOW");
  Serial.printf("SERIAL_UWB_DIAG UART_BYTES=%lu GOOD_FRAMES=%lu BAD_FORMAT=%lu "
                "BAD_CHECKSUM=%lu RAW_MM=%lu LOCAL_UPDATES=%lu STRICT_CHECK=%u\n",
                (unsigned long)uwbBytes, (unsigned long)uwbFrames,
                (unsigned long)uwbBadFormat, (unsigned long)uwbBadChecksum,
                (unsigned long)uwbRawMm, (unsigned long)uwbUpdates,
                UWB_STRICT_CHECKSUM ? 1U : 0U);
  Serial.println("SERIAL_UWB_DONE");
}

// =============== ESP-NOW NETWORK ===============
bool ensurePeer(const uint8_t *mac) {
  if (esp_now_is_peer_exist(mac)) return true;
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = ESPNOW_CHANNEL;
  peer.ifidx = WIFI_IF_STA;
  peer.encrypt = false;
  esp_err_t r = esp_now_add_peer(&peer);
  return r == ESP_OK || r == ESP_ERR_ESPNOW_EXIST;
}
void updatePeer(uint8_t id, const uint8_t *mac) {
  if (id < 1 || id > 2 || id == NODE_ID) return;
  if (peers[id].known && memcmp(peers[id].mac,mac,6) != 0 &&
      esp_now_is_peer_exist(peers[id].mac))
    esp_now_del_peer(peers[id].mac);
  memcpy(peers[id].mac,mac,6);
  peers[id].known = true;
  peers[id].lastSeen = millis();
  ensurePeer(mac);
}
bool getPeerMac(uint8_t id, uint8_t *mac, bool requireFresh=true) {
  if (id < 1 || id > 2 || id == NODE_ID || !peers[id].known) return false;
  if (requireFresh && millis()-peers[id].lastSeen > PEER_ALIVE_MS) return false;
  memcpy(mac,peers[id].mac,6);
  return true;
}
esp_err_t sendRawPacket(const uint8_t *mac, uint8_t dst, uint8_t type,
                        uint16_t transferId, uint16_t sequence,
                        const uint8_t *payload, uint16_t n) {
  if (sizeof(PacketHeader)+n > MAX_NOW_FRAME) return ESP_ERR_INVALID_SIZE;
  if (!ensurePeer(mac)) return ESP_FAIL;
  uint8_t frame[MAX_NOW_FRAME];
  PacketHeader h = {};
  h.magic=PACKET_MAGIC;
  h.version=PROTOCOL_VERSION;
  h.type=type;
  h.srcNode=NODE_ID;
  h.dstNode=dst;
  h.transferId=transferId;
  h.sequence=sequence;
  h.payloadLength=n;
  memcpy(frame,&h,sizeof(h));
  if (n && payload) memcpy(frame+sizeof(h),payload,n);
  return esp_now_send(mac,frame,sizeof(h)+n);
}
void sendHello() {
  sendRawPacket(BROADCAST_MAC,NODE_BROADCAST,MSG_HELLO,0,0,nullptr,0);
  lastHelloAt=millis();
}
void sendAck(const uint8_t *mac, uint8_t dst, uint8_t originalType,
             uint16_t transferId, uint16_t sequence, uint8_t status) {
  uint8_t p[2] = {originalType,status};
  sendRawPacket(mac,dst,MSG_ACK,transferId,sequence,p,sizeof(p));
}
void publishUwb() {
  if (NODE_ID != 1 || !uwbFresh() || millis()-lastUwbTx < UWB_TX_INTERVAL_MS) return;
  lastUwbTx=millis();
  uint8_t mac[6];
  if (!getPeerMac(2,mac)) return;
  uint32_t mm=(uint32_t)(uwbFilteredMm+0.5f);
  uint32_t raw=uwbRawMm;
  uint8_t p[8] = {(uint8_t)mm,(uint8_t)(mm>>8),(uint8_t)(mm>>16),(uint8_t)(mm>>24),
                  (uint8_t)raw,(uint8_t)(raw>>8),(uint8_t)(raw>>16),(uint8_t)(raw>>24)};
  sendRawPacket(mac,2,MSG_UWB_DISTANCE,0,0,p,sizeof(p));
}
void terminateReceive(const char *reason) {
  if (!receiveActive) return;
  if (receiveFile) receiveFile.close();
  receiveActive = false;
  if (LittleFS.exists(RECEIVED_PATH)) LittleFS.remove(RECEIVED_PATH);
  setStatus(reason);
}
void serviceBackground() {
  pollIncomingPackets();
  pollUwb();
  publishUwb();
  if (millis()-lastHelloAt >= HELLO_INTERVAL_MS) sendHello();
  if (receiveActive && !withinRange(NODE_ID == 1 ? 2 : 1))
    terminateReceive("RANGE LOST");
  if (millis()-lastLcdService >= 350) {
    lastLcdService = millis();
    refreshLCD();
  }
}
bool sendReliable(uint8_t dst, const uint8_t *mac, uint8_t type,
                  uint16_t transferId, uint16_t sequence,
                  const uint8_t *payload, uint16_t n) {
  lastReliableStatus = 3;
  for (uint8_t attempt=0; attempt<MAX_SEND_ATTEMPTS; ++attempt) {
    serviceBackground();
    if (!withinRange(dst)) { lastReliableStatus=2; return false; }
    ackReady=false;
    esp_err_t r=sendRawPacket(mac,dst,type,transferId,sequence,payload,n);
    if (r!=ESP_OK) { serviceBackground(); delay(20); continue; }
    uint32_t started=millis();
    while (millis()-started<ACK_TIMEOUT_MS) {
      serviceBackground();
      if (ackReady && ackFrom==dst && ackTransferId==transferId &&
          ackSequence==sequence && ackedMessageType==type) {
        bool ok=(ackStatus==0);
        lastReliableStatus = ackStatus;
        ackReady=false;
        return ok;
      }
      delay(1);
    }
  }
  return false;
}
bool waitForPeer(uint8_t id, uint8_t *mac, uint32_t timeoutMs) {
  uint32_t started=millis();
  while (millis()-started < timeoutMs) {
    serviceBackground();
    if (getPeerMac(id,mac)) return true;
    delay(5);
  }
  return false;
}
void onNowReceive(const esp_now_recv_info_t *info,const uint8_t *data,int len) {
  if (!info || !info->src_addr || !data ||
      len<(int)sizeof(PacketHeader) || len>(int)MAX_NOW_FRAME || !rxQueue) return;
  RxPacket p;
  memcpy(p.sourceMac,info->src_addr,6);
  p.length=(uint16_t)len;
  memcpy(p.data,data,len);
  if (xQueueSend(rxQueue,&p,0)!=pdTRUE) ++droppedPackets;
}

// =============== FILE RECEIVER (unchanged protocol) ===============
void handleFileBegin(const PacketHeader &h, const uint8_t *payload, const uint8_t *mac) {
  if (serialDownloading) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,1);
    return;
  }
  if (!withinRange(h.srcNode)) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,2);
    setStatus("OUT OF RANGE");
    return;
  }
  if (h.payloadLength != sizeof(uint32_t)) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,1);
    return;
  }
  uint32_t size=0;
  memcpy(&size,payload,sizeof(size));
  if (receiveActive && receiveTransferId==h.transferId) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,0);
    return;
  }
  if (receiveActive) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,1);
    return;
  }
  if (size > MAX_FILE_BYTES) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,1);
    setStatus("SIZE REJECTED");
    return;
  }
  if (receiveFile) receiveFile.close();
  receiveActive=false;
  if (LittleFS.exists(RECEIVED_PATH)) LittleFS.remove(RECEIVED_PATH);
  uint32_t total=LittleFS.totalBytes(), used=LittleFS.usedBytes();
  uint32_t freeBytes=total>used ? total-used : 0;
  if (size + 512U > freeBytes) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,1);
    setStatus("FLASH FULL");
    return;
  }
  receiveFile=LittleFS.open(RECEIVED_PATH,"w");
  if (!receiveFile) {
    sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,1);
    setStatus("FILE OPEN ERR");
    return;
  }
  receiveActive=true;
  receiveTransferId=h.transferId;
  receiveExpectedSize=size;
  receiveBytes=0;
  receiveExpectedSequence=0;
  receiveCrcState=0xFFFFFFFFUL;
  setStatus("RECEIVING");
  sendAck(mac,h.srcNode,MSG_FILE_BEGIN,h.transferId,h.sequence,0);
}
void handleFileData(const PacketHeader &h, const uint8_t *payload, const uint8_t *mac) {
  if (serialDownloading) {
    sendAck(mac,h.srcNode,MSG_FILE_DATA,h.transferId,h.sequence,1);
    return;
  }
  if (!withinRange(h.srcNode)) {
    terminateReceive("OUT OF RANGE");
    sendAck(mac,h.srcNode,MSG_FILE_DATA,h.transferId,h.sequence,2);
    return;
  }
  if (!receiveActive || h.transferId!=receiveTransferId) {
    sendAck(mac,h.srcNode,MSG_FILE_DATA,h.transferId,h.sequence,1);
    return;
  }
  if (h.sequence<receiveExpectedSequence) {
    sendAck(mac,h.srcNode,MSG_FILE_DATA,h.transferId,h.sequence,0);
    return;
  }
  if (h.sequence!=receiveExpectedSequence ||
      receiveBytes+h.payloadLength>receiveExpectedSize || !receiveFile) {
    sendAck(mac,h.srcNode,MSG_FILE_DATA,h.transferId,h.sequence,1);
    return;
  }
  size_t wrote=receiveFile.write(payload,h.payloadLength);
  if (wrote!=h.payloadLength) {
    sendAck(mac,h.srcNode,MSG_FILE_DATA,h.transferId,h.sequence,1);
    setStatus("FLASH WRITE ERR");
    return;
  }
  receiveCrcState=crc32Update(receiveCrcState,payload,h.payloadLength);
  receiveBytes+=h.payloadLength;
  ++receiveExpectedSequence;
  sendAck(mac,h.srcNode,MSG_FILE_DATA,h.transferId,h.sequence,0);
}
void handleFileEnd(const PacketHeader &h,const uint8_t *payload,const uint8_t *mac) {
  if (serialDownloading || !withinRange(h.srcNode)) {
    terminateReceive("OUT OF RANGE");
    sendAck(mac,h.srcNode,MSG_FILE_END,h.transferId,h.sequence,2);
    return;
  }
  if (h.payloadLength!=sizeof(uint32_t)) {
    sendAck(mac,h.srcNode,MSG_FILE_END,h.transferId,h.sequence,1);
    return;
  }
  uint32_t expectedCrc=0;
  memcpy(&expectedCrc,payload,sizeof(expectedCrc));
  if (!receiveActive && h.transferId==lastCompletedTransferId &&
      receiveBytes==lastCompletedSize) {
    sendAck(mac,h.srcNode,MSG_FILE_END,h.transferId,h.sequence,0);
    return;
  }
  bool valid=receiveActive && receiveTransferId==h.transferId &&
             receiveBytes==receiveExpectedSize &&
             crc32Finish(receiveCrcState)==expectedCrc;
  if (receiveFile) receiveFile.close();
  if (valid) {
    receiveActive=false;
    lastCompletedTransferId=h.transferId;
    lastCompletedSize=receiveBytes;
    sendAck(mac,h.srcNode,MSG_FILE_END,h.transferId,h.sequence,0);
    setStatus("FILE RECEIVED");
    Serial.printf("[N%u] Received %lu bytes; CRC32=%08lX\n", NODE_ID,
                  (unsigned long)receiveBytes,(unsigned long)expectedCrc);
  } else {
    receiveActive=false;
    if (LittleFS.exists(RECEIVED_PATH)) LittleFS.remove(RECEIVED_PATH);
    sendAck(mac,h.srcNode,MSG_FILE_END,h.transferId,h.sequence,1);
    setStatus("CRC/END ERROR");
  }
}
void dispatchPacket(const RxPacket &packet) {
  PacketHeader h;
  memcpy(&h,packet.data,sizeof(h));
  if (h.magic!=PACKET_MAGIC || h.version!=PROTOCOL_VERSION ||
      sizeof(PacketHeader)+h.payloadLength != packet.length) return;
  if (h.dstNode!=NODE_ID && h.dstNode!=NODE_BROADCAST) return;
  if (h.srcNode<1 || h.srcNode>2 || h.srcNode==NODE_ID) return;
  updatePeer(h.srcNode,packet.sourceMac);
  const uint8_t *payload=packet.data+sizeof(PacketHeader);
  switch(h.type) {
    case MSG_HELLO: break;
    case MSG_ACK:
      if (h.payloadLength>=2) {
        ackFrom=h.srcNode;
        ackTransferId=h.transferId;
        ackSequence=h.sequence;
        ackedMessageType=payload[0];
        ackStatus=payload[1];
        ackReady=true;
      }
      break;
    case MSG_FILE_BEGIN:
      if (h.dstNode==NODE_ID) handleFileBegin(h,payload,packet.sourceMac);
      break;
    case MSG_FILE_DATA:
      if (h.dstNode==NODE_ID) handleFileData(h,payload,packet.sourceMac);
      break;
    case MSG_FILE_END:
      if (h.dstNode==NODE_ID) handleFileEnd(h,payload,packet.sourceMac);
      break;
    case MSG_UWB_DISTANCE:
      // Node 1 owns the measurement; Node 2 receives an unsigned LE32 mm value.
      if (NODE_ID==2 && h.srcNode==1 && h.dstNode==2 && h.payloadLength==8) {
        uint32_t mm=(uint32_t)payload[0] | ((uint32_t)payload[1]<<8) |
                    ((uint32_t)payload[2]<<16) | ((uint32_t)payload[3]<<24);
        uint32_t raw=(uint32_t)payload[4] | ((uint32_t)payload[5]<<8) |
                     ((uint32_t)payload[6]<<16) | ((uint32_t)payload[7]<<24);
        // Accept even invalid raw range as a fresh DENY state so Node 2 does
        // not keep an earlier, falsely allowed measurement until timeout.
        if (mm>=UWB_MIN_MM && mm<=UWB_MAX_MM) {
          uwbRemoteMm=mm;
          uwbRemoteRawMm=raw;
          uwbRemoteUpdateAt=millis();
          uwbValid=true;
        }
      }
      break;
    case MSG_FILE_ABORT:
      if (receiveActive && h.transferId==receiveTransferId) {
        if (receiveFile) receiveFile.close();
        receiveActive=false;
        if (LittleFS.exists(RECEIVED_PATH)) LittleFS.remove(RECEIVED_PATH);
        setStatus("TRANSFER ABORT");
      }
      break;
    default: break;
  }
}
void pollIncomingPackets() {
  if (!rxQueue) return;
  RxPacket p;
  while (xQueueReceive(rxQueue,&p,0)==pdTRUE)
    dispatchPacket(p);
}

// =============== SERIAL HOST FILE STREAMING ===============
bool readSerialExact(uint8_t *buffer,size_t count,uint32_t timeoutMs) {
  size_t received=0;
  uint32_t lastProgress=millis();
  while (received<count) {
    int available=Serial.available();
    if (available>0) {
      size_t take=min((size_t)available,count-received);
      size_t n=Serial.readBytes(buffer+received,take);
      if (n>0) {received+=n; lastProgress=millis();}
    } else {
      serviceBackground();
      if (millis()-lastProgress>timeoutMs) return false;
      delay(1);
    }
  }
  return true;
}
void sendAbort(const uint8_t *mac,uint8_t dst,uint16_t transferId) {
  sendRawPacket(mac,dst,MSG_FILE_ABORT,transferId,0,nullptr,0);
}
void commandSendFile(uint8_t dst,uint32_t fileSize) {
  if (receiveActive || serialDownloading) {
    Serial.println("SERIAL_SEND_DONE FAIL NODE_BUSY"); return;
  }
  if (dst<1 || dst>2 || dst==NODE_ID) {
    Serial.println("SERIAL_SEND_DONE FAIL BAD_DESTINATION"); return;
  }
  if (fileSize>MAX_FILE_BYTES) {
    Serial.println("SERIAL_SEND_DONE FAIL FILE_TOO_LARGE"); return;
  }
  setStatus("FINDING PEER");
  uint8_t mac[6];
  if (!waitForPeer(dst,mac,8000)) {
    setStatus("PEER NOT FOUND");
    Serial.println("SERIAL_SEND_DONE FAIL PEER_NOT_FOUND"); return;
  }
  serviceBackground();
  if (!withinRange(dst)) {
    setStatus("OUT OF RANGE");
    Serial.println("SERIAL_SEND_DONE FAIL OUT_OF_RANGE"); return;
  }
  uint16_t transferId=(uint16_t)((millis()^(NODE_ID<<12)^++nextTransferId)&0xFFFFU);
  if (!transferId) transferId=++nextTransferId;
  setStatus("START TRANSFER");
  if (!sendReliable(dst,mac,MSG_FILE_BEGIN,transferId,0,
                    (const uint8_t *)&fileSize,sizeof(fileSize))) {
    setStatus(lastReliableStatus == 2 ? "OUT OF RANGE" : "BEGIN FAILED");
    Serial.println(lastReliableStatus == 2 ? "SERIAL_SEND_DONE FAIL OUT_OF_RANGE" :
                   "SERIAL_SEND_DONE FAIL BEGIN_FAILED"); return;
  }
  Serial.printf("SERIAL_READY %lu\n",(unsigned long)fileSize);
  uint32_t remaining=fileSize, crc=0xFFFFFFFFUL;
  uint16_t sequence=0;
  uint8_t buffer[DATA_CHUNK];
  while (remaining) {
    serviceBackground();
    if (!withinRange(dst)) {
      sendAbort(mac,dst,transferId);
      setStatus("OUT OF RANGE");
      Serial.println("SERIAL_SEND_DONE FAIL OUT_OF_RANGE"); return;
    }
    uint16_t n=(uint16_t)min((uint32_t)DATA_CHUNK,remaining);
    Serial.printf("SERIAL_CHUNK %u\n",n);
    Serial.flush();
    if (!readSerialExact(buffer,n,20000)) {
      sendAbort(mac,dst,transferId);
      setStatus("SERIAL TIMEOUT");
      Serial.println("SERIAL_SEND_DONE FAIL SERIAL_TIMEOUT"); return;
    }
    crc=crc32Update(crc,buffer,n);
    if (!sendReliable(dst,mac,MSG_FILE_DATA,transferId,sequence,buffer,n)) {
      sendAbort(mac,dst,transferId);
      setStatus(lastReliableStatus == 2 ? "OUT OF RANGE" : "CHUNK SEND ERR");
      Serial.println(lastReliableStatus == 2 ? "SERIAL_SEND_DONE FAIL OUT_OF_RANGE" :
                     "SERIAL_SEND_DONE FAIL CHUNK_FAILED"); return;
    }
    remaining-=n;
    ++sequence;
  }
  uint32_t finalCrc=crc32Finish(crc);
  if (!sendReliable(dst,mac,MSG_FILE_END,transferId,0,
                    (const uint8_t *)&finalCrc,sizeof(finalCrc))) {
    sendAbort(mac,dst,transferId);
    setStatus(lastReliableStatus == 2 ? "OUT OF RANGE" : "END/CRC FAILED");
    Serial.println(lastReliableStatus == 2 ? "SERIAL_SEND_DONE FAIL OUT_OF_RANGE" :
                   "SERIAL_SEND_DONE FAIL END_OR_CRC_FAILED"); return;
  }
  setStatus("SEND COMPLETE");
  Serial.printf("SERIAL_SEND_DONE OK %lu CRC32=%08lX\n",
                (unsigned long)fileSize,(unsigned long)finalCrc);
  setStatus("READY");
}
void commandGetFile() {
  if (receiveActive) {
    Serial.println("SERIAL_ERROR RECEIVE_BUSY"); return;
  }
  if (!LittleFS.exists(RECEIVED_PATH)) {
    Serial.println("SERIAL_ERROR NO_RECEIVED_FILE"); return;
  }
  File f=LittleFS.open(RECEIVED_PATH,"r");
  if (!f) {Serial.println("SERIAL_ERROR FILE_OPEN_FAILED"); return;}
  // During the binary stream, suppress diagnostics to avoid corrupting the
  // downloaded file, but keep UWB sensing and ESP-NOW peer state serviced.
  serialDownloading = true;
  uwbRawEnabled = false;
  Serial.printf("SERIAL_FILE %lu\n",(unsigned long)f.size());
  Serial.flush();
  uint8_t buffer[256];
  while (f.available()) {
    size_t n=f.read(buffer,sizeof(buffer));
    if (!n) break;
    size_t offset=0;
    while (offset<n) {
      size_t wrote=Serial.write(buffer+offset,n-offset);
      if (!wrote) delay(1); else offset+=wrote;
      pollIncomingPackets();
      pollUwb();
      publishUwb();
      if (millis()-lastHelloAt>=HELLO_INTERVAL_MS) sendHello();
    }
    serviceBackground();
  }
  f.close();
  Serial.print("\nSERIAL_FILE_DONE\n");
  Serial.flush();
  serialDownloading = false;
}
void commandStatus() {
  uint8_t other = NODE_ID == 1 ? 2U : 1U;
  uint32_t age = NODE_ID == 1 ? millis()-uwbLocalUpdateAt : millis()-uwbRemoteUpdateAt;
  Serial.printf("SERIAL_STATUS NODE=%u ROLE=%s PEER=%u FRESH=%u DIST_M=%.3f RAW_M=%.3f "
                "ALLOWED=%u AGE_MS=%lu RX_FILE=%u RX_BUSY=%u LIMIT_M=2.000 UWB_FRAMES=%lu BAD_CHECKSUM=%lu\n",
                NODE_ID, NODE_ID==1 ? "ANCHOR" : "TAG", peerCount(),
                uwbFresh()?1U:0U, uwbFresh()?(double)uwbDistanceM():-1.0,
                uwbFresh()?(double)(NODE_ID==1 ? uwbRawMm : uwbRemoteRawMm)/1000.0:-1.0,
                withinRange(other)?1U:0U, (unsigned long)(uwbValid?age:0),
                LittleFS.exists(RECEIVED_PATH)?1U:0U, receiveActive?1U:0U,
                (unsigned long)uwbFrames,(unsigned long)uwbBadChecksum);
  Serial.println("SERIAL_STATUS_DONE");
}
void commandInfo() {
  uint8_t macBytes[6];
  esp_read_mac(macBytes,ESP_MAC_WIFI_STA);
  char macString[20];
  printMac(macBytes,macString,sizeof(macString));
  Serial.printf("SERIAL_INFO NODE=%u MAC=%s CHANNEL=%u PEERS=%u RX_FILE=%u DROPPED=%lu\n",
                NODE_ID,macString,ESPNOW_CHANNEL,peerCount(),
                LittleFS.exists(RECEIVED_PATH)?1U:0U,(unsigned long)droppedPackets);
  for (uint8_t id=1; id<=2; ++id) {
    if (id != NODE_ID && peers[id].known) {
      char other[20];
      printMac(peers[id].mac,other,sizeof(other));
      Serial.printf("SERIAL_PEER ID=%u MAC=%s AGE_MS=%lu\n",id,other,
                    (unsigned long)(millis()-peers[id].lastSeen));
    }
  }
  Serial.println("SERIAL_INFO_DONE");
}
void processSerialLine(const char *line) {
  unsigned int dst=0;
  unsigned long size=0;
  if (sscanf(line,"PC_SEND %u %lu",&dst,&size)==2) {
    if (dst>255) Serial.println("SERIAL_SEND_DONE FAIL BAD_DESTINATION");
    else commandSendFile((uint8_t)dst,(uint32_t)size);
    return;
  }
  if (!strcmp(line,"PC_GET")) {commandGetFile();return;}
  if (!strcmp(line,"PC_INFO")) {commandInfo();return;}
  if (!strcmp(line,"PC_STATUS")) {commandStatus();return;}
  if (!strcmp(line,"PC_DISTANCES") || !strcmp(line,"PC_NEIGHBORS")) {
    printUwbStatus();return;
  }
  if (!strcmp(line,"PC_UWB_BYTES")) {printUwbByteHistory();return;}
  if (!strcmp(line,"PC_UWB_RAW ON")) {
    uwbRawEnabled=true;Serial.println("SERIAL_UWB_RAW ON");return;
  }
  if (!strcmp(line,"PC_UWB_RAW OFF")) {
    uwbRawEnabled=false;Serial.println("SERIAL_UWB_RAW OFF");return;
  }
  if (!strcmp(line,"PC_HELP")) {
    Serial.println("SERIAL_HELP PC_STATUS | PC_INFO | PC_GET | PC_SEND <node> <bytes> | PC_DISTANCES | PC_NEIGHBORS | PC_UWB_BYTES | PC_UWB_RAW ON/OFF");
    return;
  }
  Serial.println("SERIAL_ERROR UNKNOWN_COMMAND");
}
void processSerialCommands() {
  while (Serial.available()>0) {
    char c=(char)Serial.read();
    if (c=='\r') continue;
    if (c=='\n') {
      serialLine[serialLineLength]='\0';
      if (serialLineLength) processSerialLine(serialLine);
      serialLineLength=0;
    } else if (serialLineLength<sizeof(serialLine)-1) {
      serialLine[serialLineLength++]=c;
    } else {
      serialLineLength=0;
      Serial.println("SERIAL_ERROR COMMAND_TOO_LONG");
    }
  }
}

// =============== SETUP / LOOP ===============
void setup() {
  Serial.begin(115200);
  Serial.setTimeout(100);
  delay(250);
  Wire.begin(LCD_SDA_PIN,LCD_SCL_PIN);
  lcd.init();
  lcd.backlight();
  lcdWriteLine(0,"ProxiMesh Node "+String(NODE_ID));
  lcdWriteLine(1,"Starting radio");
  if (!LittleFS.begin(true)) {
    setStatus("LITTLEFS ERROR");while (true) delay(1000);
  }
  rxQueue=xQueueCreate(20,sizeof(RxPacket));
  if (!rxQueue) {setStatus("QUEUE ERROR");while(true)delay(1000);}
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  delay(100);
  esp_err_t channelResult=esp_wifi_set_channel(ESPNOW_CHANNEL,WIFI_SECOND_CHAN_NONE);
  if (channelResult!=ESP_OK)
    Serial.printf("Wi-Fi channel set failed: %d\n",(int)channelResult);
  if (esp_now_init()!=ESP_OK) {
    setStatus("ESPNOW ERROR");while(true)delay(1000);
  }
  esp_now_register_recv_cb(onNowReceive);
  if (!ensurePeer(BROADCAST_MAC)) {
    setStatus("BCAST PEER ERR");while(true)delay(1000);
  }
  uint8_t ownMac[6];
  esp_read_mac(ownMac,ESP_MAC_WIFI_STA);
  char macString[20];
  printMac(ownMac,macString,sizeof(macString));
  Serial.printf("BOOT NODE=%u MAC=%s CHANNEL=%u MAX_FILE=%lu\n",
                NODE_ID,macString,ESPNOW_CHANNEL,(unsigned long)MAX_FILE_BYTES);
  if (NODE_ID==1) {
    Serial2.setRxBufferSize(1024);
    Serial2.begin(BU03_UART_BAUD,SERIAL_8N1,BU03_UART_RX_PIN,-1);
    Serial.println("[UWB] ANCHOR: BU03 PA2 -> ESP32 GPIO16; UART2=115200");
  } else {
    Serial.println("[UWB] TAG: ESP-NOW distance telemetry from Node 1");
  }
  nextTransferId=(uint16_t)((millis()+NODE_ID*977U)&0xFFFFU);
  if (!nextTransferId) nextTransferId=NODE_ID;
  setStatus("READY");
  sendHello();
}
void loop() {
  serviceBackground();
  processSerialCommands();
  static uint32_t lastLcd=0;
  if (millis()-lastLcd >= 1000) {
    refreshLCD();
    lastLcd=millis();
  }
  delay(1);
}
