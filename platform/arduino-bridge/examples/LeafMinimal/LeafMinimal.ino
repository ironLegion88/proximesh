// Joins the mesh as a leaf, prints ZONE_STATUS and the run_enable verdict, and sends a status frame once a second.
// The sketch owns Wi-Fi; set the channel your router or soft-AP uses, and set every ProxiMesh node to the same one.
#include <WiFi.h>
#include <ProxiMeshBridge.h>

pm::EspNowLeaf leaf;

void setup() {
  Serial.begin(115200);
  WiFi.mode(WIFI_STA);  // ESP-NOW needs the Wi-Fi driver; this sketch does not connect to an access point
  pm::LeafConfig cfg;
  cfg.net_id = 1;
  cfg.node_id = 30;
  cfg.origin_epoch = (uint8_t)esp_random();
  cfg.seq_start = (uint16_t)esp_random();
  leaf.begin(cfg);
}

void loop() {
  static uint32_t lastTx = 0, lastPrint = 0;
  leaf.poll();
  uint32_t now = millis();
  if (now - lastTx >= 1000) {
    lastTx = now;
    leaf.sendHello(100, 0x0001, 0x01);
  }
  if (now - lastPrint >= 500) {
    lastPrint = now;
    Serial.printf("ch %u  run_enable %d  status %d\n", leaf.channel(), leaf.core().motionPermitted(now),
                  leaf.core().hasStatus());
  }
}
