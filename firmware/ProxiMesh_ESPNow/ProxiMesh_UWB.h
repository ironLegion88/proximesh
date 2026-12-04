#pragma once
/*
  ProxiMesh v0.3: BU03-Kit factory-firmware UWB ranging adapter.

  Node 1: BU03-Kit ANCHOR (UWB ID 0) PA2/USART2_TX -> ESP32 GPIO16 RX2
  Node 2: BU03-Kit TAG (UWB ID 0), common ground, no serial data connection
  Both BU03-Kits powered via their own USB-C connectors.

  The BU03 factory firmware computes TWR range on the anchor and reports a
  UART2 binary frame. This code does not issue AT commands or flash the BU03.
  Configure the kits separately over their TTL USB connectors first.

  Framing described by Ai-Thinker: AA, length, version, 8x LE32 ranges,
  checksum, 55. Observed length field varies between 0x25 (37) and the
  documented 0x23 (35); BOTH accepted for a 37-byte total frame.
  First 32-bit field is anchor index 0 range, millimeters.

  Until the exact BU03 factory firmware's checksum convention is verified,
  report discrepancies; strict mode can be enabled after checking live frames.
*/

#include <Arduino.h>
#include <math.h>

namespace UWB {

static constexpr uint8_t FRAME_SIZE = 37;
static constexpr uint8_t RX_PIN = 16;
static constexpr uint32_t UART_BAUD = 115200;
static constexpr uint32_t FRESH_MS = 4000;
static constexpr uint32_t MIN_MM = 50;
static constexpr uint32_t MAX_MM = 50000;
static constexpr uint16_t OUTPUT_INTERVAL_MS = 700;
static constexpr bool STRICT_CHECKSUM = false;

static uint8_t localNode = 0;
static uint8_t buffer[FRAME_SIZE];
static uint8_t indexInFrame = 0;
static bool rawLogging = false;
static uint32_t lastRawLoggedAt = 0;
static uint32_t uartBytes = 0;
static uint32_t frameGood = 0;
static uint32_t badFormat = 0;
static uint32_t badChecksum = 0;
static uint32_t lastRawMm = 0;

static bool localValid = false;
static bool remoteValid = false;
static float localFilteredMm = 0;
static uint32_t localMeasuredAt = 0;
static uint32_t localUpdatedNumber = 0;
static uint32_t remoteMm = 0;
static uint32_t remoteUpdatedAt = 0;

inline void begin(uint8_t nodeId) {
  localNode = nodeId;
  if (localNode == 1) {
    // Receive only. Do not wire UART2_RX/PA3 for this first revision.
    Serial2.setRxBufferSize(1024);
    Serial2.begin(UART_BAUD, SERIAL_8N1, RX_PIN, -1);
    Serial.println("[UWB] ANCHOR, listening to BU03-Kit UART2 PA2 on ESP32 GPIO16");
  } else {
    Serial.println("[UWB] TAG, distance will arrive from node 1 over ESP-NOW");
  }
}

inline bool localFresh() {
  return localValid && millis() - localMeasuredAt < FRESH_MS;
}

inline bool remoteFresh() {
  return remoteValid && millis() - remoteUpdatedAt < FRESH_MS;
}

inline bool distanceMeters(float &meters) {
  if (localNode == 1 && localFresh()) {
    meters = localFilteredMm / 1000.0f;
    return true;
  }
  if (localNode == 2 && remoteFresh()) {
    meters = float(remoteMm) / 1000.0f;
    return true;
  }
  return false;
}

inline bool localDistanceForBroadcast(uint32_t &millimeters) {
  if (localNode != 1 || !localFresh()) return false;
  millimeters = (uint32_t)(localFilteredMm + 0.5f);
  return millimeters >= MIN_MM && millimeters <= MAX_MM;
}

inline void acceptRemote(uint8_t sourceNode, const uint8_t *payload, uint16_t length) {
  if (localNode != 2 || sourceNode != 1 || length != 4 || !payload) return;
  uint32_t mm = (uint32_t)payload[0] | ((uint32_t)payload[1] << 8) |
                ((uint32_t)payload[2] << 16) | ((uint32_t)payload[3] << 24);
  if (mm < MIN_MM || mm > MAX_MM) return;
  remoteMm = mm;
  remoteUpdatedAt = millis();
  remoteValid = true;
}

inline String lcdSummary(uint8_t alivePeers) {
  float distanceM = 0;
  if (distanceMeters(distanceM)) {
    char text[17];
    snprintf(text, sizeof(text), "N%u: %.2fm P%u", (unsigned)(localNode == 1 ? 2 : 1),
             (double)distanceM, (unsigned)alivePeers);
    return String(text);
  }
  return String("Peers:") + String(alivePeers) + " UWB:--";
}

inline void dumpFrame(const uint8_t *data) {
  Serial.print("UWB_UART2_HEX ");
  for (uint8_t i = 0; i < FRAME_SIZE; ++i) {
    if (data[i] < 16) Serial.print('0');
    Serial.print(data[i], HEX);
    if (i + 1 < FRAME_SIZE) Serial.print(' ');
  }
  Serial.println();
}

inline void processFrame(const uint8_t *frame) {
  if (rawLogging && millis() - lastRawLoggedAt > 1000) {
    dumpFrame(frame);
    lastRawLoggedAt = millis();
  }

  // Some firmware versions put 37 (0x25) in length; the published table
  // instead describes 35 bytes from version through tail. Check both.
  if (frame[0] != 0xAA || frame[36] != 0x55 || frame[2] != 0x01 ||
      (frame[1] != 0x25 && frame[1] != 0x23)) {
    ++badFormat;
    return;
  }

  uint8_t sum = 0;
  for (uint8_t i = 0; i < 35; ++i) sum = (uint8_t)(sum + frame[i]);
  if (sum != frame[35]) {
    ++badChecksum;
    if (STRICT_CHECKSUM) return;
  }

  ++frameGood; // Structurally valid, checksum validity counted separately.

  // Anchor 0's ranging value occupies payload bytes 0..3 (frame[3..6]).
  // BU03 distance representation: unsigned LE32 millimeters.
  uint32_t mm = (uint32_t)frame[3] | ((uint32_t)frame[4] << 8) |
                ((uint32_t)frame[5] << 16) | ((uint32_t)frame[6] << 24);
  lastRawMm = mm;
  if (mm < MIN_MM || mm > MAX_MM) return;

  if (!localValid || millis() - localMeasuredAt >= FRESH_MS) {
    localFilteredMm = float(mm);
  } else {
    // Small additional smoothing on top of the BU03 factory firmware filter.
    localFilteredMm = 0.35f * float(mm) + 0.65f * localFilteredMm;
  }
  localValid = true;
  localMeasuredAt = millis();
  ++localUpdatedNumber;
}

inline void ingestByte(uint8_t byteValue) {
  ++uartBytes;
  if (indexInFrame == 0) {
    if (byteValue != 0xAA) return;
    buffer[0] = byteValue;
    indexInFrame = 1;
    return;
  }
  buffer[indexInFrame++] = byteValue;
  if (indexInFrame == 3) {
    if ((buffer[1] != 0x25 && buffer[1] != 0x23) || buffer[2] != 0x01) {
      ++badFormat;
      indexInFrame = (byteValue == 0xAA) ? 1 : 0;
      if (indexInFrame == 1) buffer[0] = 0xAA;
      return;
    }
  }
  if (indexInFrame == FRAME_SIZE) {
    processFrame(buffer);
    indexInFrame = 0;
  }
}

inline void poll() {
  if (localNode != 1) return;
  // Drain with a cap to avoid starving ESP-NOW during a UART burst.
  uint16_t budget = 400;
  while (budget-- && Serial2.available() > 0) {
    ingestByte((uint8_t)Serial2.read());
  }
}

inline void printStatus() {
  float meters = 0;
  bool fresh = distanceMeters(meters);
  Serial.printf("SERIAL_UWB ROLE=%s FRESH=%u DIST_M=%.3f AGE_MS=%lu SOURCE=%s\n",
                localNode == 1 ? "ANCHOR" : "TAG", fresh ? 1 : 0,
                fresh ? (double)meters : -1.0,
                (unsigned long)(localNode == 1 ? (localValid ? millis() - localMeasuredAt : 0) :
                                 (remoteValid ? millis() - remoteUpdatedAt : 0)),
                localNode == 1 ? "UART2" : "ESPNOW");
  Serial.printf("SERIAL_UWB_DIAG UART_BYTES=%lu GOOD_FRAMES=%lu BAD_FORMAT=%lu "
                "BAD_CHECKSUM=%lu RAW_MM=%lu LOCAL_UPDATES=%lu\n",
                (unsigned long)uartBytes, (unsigned long)frameGood,
                (unsigned long)badFormat, (unsigned long)badChecksum,
                (unsigned long)lastRawMm, (unsigned long)localUpdatedNumber);
  Serial.println("SERIAL_UWB_DONE");
}

inline void setRawLogging(bool enabled) {
  rawLogging = enabled;
  Serial.println(enabled ? "SERIAL_UWB_RAW ON" : "SERIAL_UWB_RAW OFF");
}

} // namespace UWB
