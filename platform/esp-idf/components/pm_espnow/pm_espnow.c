#include "pm_espnow.h"

#include <string.h>

#include "esp_event.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/queue.h"
#include "nvs.h"

static QueueHandle_t s_rxq;
static volatile uint32_t s_rx_dropped, s_tx_failed;
static uint8_t s_channel = PM_ESPNOW_DEFAULT_CHANNEL;
static const uint8_t BROADCAST_MAC[6] = { 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF };

uint8_t pm_espnow_nvs_get_channel(void) {
    nvs_handle_t h;
    uint8_t ch = PM_ESPNOW_DEFAULT_CHANNEL;
    if (nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_u8(h, PM_ESPNOW_NVS_KEY_CHANNEL, &ch) != ESP_OK) ch = PM_ESPNOW_DEFAULT_CHANNEL;
        nvs_close(h);
    }
    return (ch >= 1 && ch <= 13) ? ch : PM_ESPNOW_DEFAULT_CHANNEL;
}

esp_err_t pm_espnow_nvs_set_channel(uint8_t channel) {
    nvs_handle_t h;
    if (channel < 1 || channel > 13) return ESP_ERR_INVALID_ARG;
    esp_err_t e = nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READWRITE, &h);
    if (e != ESP_OK) return e;
    e = nvs_set_u8(h, PM_ESPNOW_NVS_KEY_CHANNEL, channel);
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e;
}

esp_err_t pm_espnow_nvs_get_links(char *out, size_t cap) {
    nvs_handle_t h;
    size_t n = cap;
    if (!out || cap < 4) return ESP_ERR_INVALID_ARG;
    memcpy(out, "all", 4);
    if (nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READONLY, &h) != ESP_OK) return ESP_OK;
    if (nvs_get_str(h, PM_ESPNOW_NVS_KEY_LINKS, out, &n) != ESP_OK) memcpy(out, "all", 4);
    nvs_close(h);
    return ESP_OK;
}

esp_err_t pm_espnow_nvs_set_links(const char *text) {
    nvs_handle_t h;
    if (!text || strlen(text) >= PM_ESPNOW_LINKS_MAX) return ESP_ERR_INVALID_ARG;
    esp_err_t e = nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READWRITE, &h);
    if (e != ESP_OK) return e;
    e = nvs_set_str(h, PM_ESPNOW_NVS_KEY_LINKS, text);
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e;
}

static void on_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
    pm_espnow_rx rx;
    if (len <= 0 || len > PM_ESPNOW_MAX_FRAME || !info) return;
    memcpy(rx.data, data, (size_t)len);
    rx.len = (uint8_t)len;
    rx.rssi_dbm = info->rx_ctrl ? (int8_t)info->rx_ctrl->rssi : -128;
    rx.channel = info->rx_ctrl ? (uint8_t)info->rx_ctrl->channel : s_channel;
    memcpy(rx.src_mac, info->src_addr, 6);
    rx.rx_time_us = (uint32_t)esp_timer_get_time();
    if (xQueueSend(s_rxq, &rx, 0) != pdTRUE) s_rx_dropped++; /* drop newest */
}

esp_err_t pm_espnow_init(uint8_t channel) {
    if (channel < 1 || channel > 13) channel = PM_ESPNOW_DEFAULT_CHANNEL;
    s_channel = channel;
    s_rxq = xQueueCreate(PM_ESPNOW_RX_DEPTH, sizeof(pm_espnow_rx));
    if (!s_rxq) return ESP_ERR_NO_MEM;

    ESP_ERROR_CHECK_WITHOUT_ABORT(esp_netif_init());
    esp_err_t e = esp_event_loop_create_default();
    if (e != ESP_OK && e != ESP_ERR_INVALID_STATE) return e;
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    if ((e = esp_wifi_init(&cfg)) != ESP_OK) return e;
    if ((e = esp_wifi_set_storage(WIFI_STORAGE_RAM)) != ESP_OK) return e;
    if ((e = esp_wifi_set_mode(WIFI_MODE_STA)) != ESP_OK) return e;
    if ((e = esp_wifi_start()) != ESP_OK) return e;
    esp_wifi_set_ps(WIFI_PS_NONE); /* keep the receiver always on */
    if ((e = esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE)) != ESP_OK) return e;
    if ((e = esp_now_init()) != ESP_OK) return e;
    if ((e = esp_now_register_recv_cb(on_recv)) != ESP_OK) return e;
    esp_now_peer_info_t peer;
    memset(&peer, 0, sizeof peer);
    memcpy(peer.peer_addr, BROADCAST_MAC, 6);
    peer.channel = 0; /* current channel */
    peer.ifidx = WIFI_IF_STA;
    peer.encrypt = false;
    return esp_now_add_peer(&peer);
}

int pm_espnow_send(const uint8_t *frame, size_t len) {
    if (len == 0 || len > PM_ESPNOW_MAX_FRAME) return -1;
    if (esp_now_send(BROADCAST_MAC, frame, len) != ESP_OK) { s_tx_failed++; return -1; }
    return 0;
}

int pm_espnow_recv(pm_espnow_rx *out, TickType_t wait) { return xQueueReceive(s_rxq, out, wait) == pdTRUE; }
uint32_t pm_espnow_rx_dropped(void) { return s_rx_dropped; }
uint32_t pm_espnow_tx_failed(void) { return s_tx_failed; }
uint8_t pm_espnow_channel(void) { return s_channel; }
