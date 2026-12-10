/* pm_espnow: ESP-NOW adapter. All traffic is broadcast on one fixed Wi-Fi channel.
 *
 * The channel comes from NVS (namespace "proximesh", key "channel", u8, 1..13,
 * default 1) so it can match the UGV's Wi-Fi web interface, which fixes the
 * channel ESP-NOW has to share. Change it with pm_espnow_nvs_set_channel() (the
 * node CLI wraps it) and reboot.
 */
#ifndef PM_ESPNOW_H
#define PM_ESPNOW_H

#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"

#ifdef __cplusplus
extern "C" {
#endif

#define PM_ESPNOW_NVS_NAMESPACE "proximesh"
#define PM_ESPNOW_NVS_KEY_CHANNEL "channel"
#define PM_ESPNOW_DEFAULT_CHANNEL 1
#define PM_ESPNOW_NVS_KEY_LINKS "links"
#define PM_ESPNOW_LINKS_MAX 65 /* "links" text including the terminator; equals PM_NET_LINKS_TEXT_MAX */
#define PM_ESPNOW_MAX_FRAME 250
#define PM_ESPNOW_RX_DEPTH 32 /* IF-WIRE 4.8 Q_RADIO_RX: drop newest, count */

typedef struct {
    uint8_t data[PM_ESPNOW_MAX_FRAME];
    uint8_t len;
    int8_t rssi_dbm;
    uint8_t channel;
    uint8_t src_mac[6];
    uint32_t rx_time_us; /* esp_timer, taken in the Wi-Fi callback */
} pm_espnow_rx;

/* NVS must already be initialised. Returns the stored channel or the default. */
uint8_t pm_espnow_nvs_get_channel(void);
esp_err_t pm_espnow_nvs_set_channel(uint8_t channel); /* 1..13 */

/* Allowed-link list (pm_net_set_links), stored as text: "all" or comma-separated node ids.
 * get writes the stored text, or "all" when unset. set stores the text as given; the caller
 * validates it with pm_net_links_parse first. */
esp_err_t pm_espnow_nvs_get_links(char *out, size_t cap);
esp_err_t pm_espnow_nvs_set_links(const char *text);

/* Start Wi-Fi (station, no connection), pin the channel and bring up ESP-NOW with a broadcast peer. */
esp_err_t pm_espnow_init(uint8_t channel);

/* Broadcast one frame (<= 250 bytes). Matches the pm_net io.send contract: 0 on success. */
int pm_espnow_send(const uint8_t *frame, size_t len);

/* Wait for the next received frame. Returns 1 and fills *out, or 0 on timeout. */
int pm_espnow_recv(pm_espnow_rx *out, TickType_t wait);

uint32_t pm_espnow_rx_dropped(void);
uint32_t pm_espnow_tx_failed(void);
uint8_t pm_espnow_channel(void);

#ifdef __cplusplus
}
#endif
#endif
