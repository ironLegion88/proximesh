/* ProxiMesh node: ESP-NOW mesh relay, optionally bridging every received frame to the host.
 * Role, node ID and Wi-Fi channel come from NVS (see node_cfg.h and the USB CLI).
 * With NVS "estop" on, BOOT is an emergency-stop button (estop.h). */
#include <stdint.h>
#include <string.h>

#include "esp_log.h"
#include "esp_mac.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "estop.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "host_link.h"
#include "node_cfg.h"
#include "node_cli.h"
#include "nvs_flash.h"
#include "pm_espnow.h"
#include "pm_net.h"
#include "pm_wire.h"

static const char *TAG = "pm_node";
static node_cfg_t s_cfg;
static pm_net s_net;

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

static uint8_t s_mac[6];

/* The bridge never hears its own transmissions, so its own NEIGHBOR_REPORT is mirrored to the host
 * here; otherwise the host would see every node's neighbours except the bridge's. */
static void bridge_mirror_own_report(const uint8_t *f, size_t n) {
    pm_header h;
    uint8_t out[PM_SERIAL_WIRE_MAX(PM_BRIDGE_ENV_LEN + PM_ESPNOW_MAX_FRAME)];
    if (pm_header_decode(f, n, &h) != PM_OK || h.type != PM_T_NEIGHBOR_REPORT || h.hop_count != 0) return;
    int l = pm_net_bridge_pack_frame((uint32_t)esp_timer_get_time(), 0, s_mac, -128, pm_espnow_channel(), f, n, out,
                                     sizeof out);
    if (l > 0) hl_write_raw(out, (size_t)l);
}

static int io_send(void *ctx, const uint8_t *f, size_t n) {
    (void)ctx;
    int r = pm_espnow_send(f, n);
    if (r == 0 && hl_binary()) bridge_mirror_own_report(f, n);
    return r;
}
static uint32_t io_random(void *ctx) { (void)ctx; return esp_random(); }

static void io_deliver(void *ctx, const pm_header *h, const uint8_t *p, size_t n) {
    (void)ctx; (void)p;
    hl_print("rx type=0x%02x from=%u hops=%u via=%u len=%u", (unsigned)h->type, (unsigned)h->origin,
             (unsigned)h->hop_count, (unsigned)h->tx_node, (unsigned)n);
}

static void io_cmd_done(void *ctx, uint16_t id, int result, uint8_t status) {
    (void)ctx;
    hl_print(result == PM_NET_CMD_ACKED ? "cmd %u acked (status %u)" : "cmd %u expired without ack (%u)", (unsigned)id,
             (unsigned)status);
}

/* Frames from a transmitter outside the allowed-link list are dropped by pm_net_rx; the host
 * must not see them either, or the dashboard would show links the lists are meant to remove. */
static int link_accepted(const pm_espnow_rx *rx) {
    pm_header h;
    if (pm_header_decode(rx->data, rx->len, &h) != PM_OK) return 1; /* not a mesh frame: forwarded as before */
    return pm_net_link_allowed(&s_net, h.tx_node);
}

static void bridge_forward(const pm_espnow_rx *rx) {
    uint8_t out[PM_SERIAL_WIRE_MAX(PM_BRIDGE_ENV_LEN + PM_ESPNOW_MAX_FRAME)];
    uint32_t delay_us = (uint32_t)esp_timer_get_time() - rx->rx_time_us;
    int n = pm_net_bridge_pack_frame(rx->rx_time_us, (uint16_t)(delay_us > 0xFFFF ? 0xFFFF : delay_us), rx->src_mac,
                                     rx->rssi_dbm, rx->channel, rx->data, rx->len, out, sizeof out);
    if (n > 0) hl_write_raw(out, (size_t)n); /* already a complete framed record */
}

static void send_telemetry(void) {
    const pm_net_stats *st = pm_net_get_stats(&s_net);
    pm_net_telemetry t = { s_cfg.node_id, (uint8_t)(PM_NET_ROLE_RELAY | (s_cfg.role == NODE_ROLE_BRIDGE ? PM_NET_ROLE_BRIDGE : 0)),
                           pm_espnow_channel(), (uint8_t)pm_net_neighbor_count(&s_net, now_ms()),
                           now_ms() / 1000, st->rx_frames, st->rx_dup, st->delivered, st->fwd_sent, st->tx_sent,
                           pm_espnow_rx_dropped() };
    uint8_t b[PM_TELEMETRY_LEN];
    if (pm_net_telemetry_encode(&t, b, sizeof b) > 0) hl_send_record(PM_LINK_HOST_TELEMETRY, b, sizeof b);
}

void app_main(void) {
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    node_cfg_load(&s_cfg);
    esp_read_mac(s_mac, ESP_MAC_WIFI_STA);
    hl_init(s_cfg.role == NODE_ROLE_BRIDGE);
    ESP_LOGI(TAG, "ProxiMesh node fw %s wire v%u id %u%s role %s ch %u net %u epoch %u", NODE_FW_VERSION_STR,
             (unsigned)PM_VERSION, (unsigned)s_cfg.node_id, s_cfg.provisioned ? "" : " (unprovisioned)",
             node_role_name(s_cfg.role), (unsigned)s_cfg.channel, (unsigned)s_cfg.net_id, (unsigned)s_cfg.epoch);
    ESP_ERROR_CHECK(pm_espnow_init(s_cfg.channel));

    pm_net_cfg nc;
    pm_net_cfg_default(&nc);
    nc.node_id = s_cfg.node_id;
    nc.net_id = s_cfg.net_id;
    nc.epoch = s_cfg.epoch;
    nc.channel = pm_espnow_channel();
    nc.role_bitmap = (uint8_t)(PM_NET_ROLE_RELAY | (s_cfg.role == NODE_ROLE_BRIDGE ? PM_NET_ROLE_BRIDGE : 0));
    nc.forward = 1;
    nc.fw_version = NODE_FW_VERSION;
    pm_net_io io = { io_send, io_random, io_deliver, NULL, io_cmd_done, NULL };
    ESP_ERROR_CHECK(pm_net_init(&s_net, &nc, &io, now_ms()) == 0 ? ESP_OK : ESP_FAIL);
    estop_init(&s_net, s_cfg.estop);

    node_cli_ctx cc = { &s_cfg, &s_net };
    node_cli_init(&cc);
    node_cli_apply_stored_links();
    if (!hl_binary()) hl_print("ProxiMesh node %s ready, type 'help'", NODE_FW_VERSION_STR);

    uint32_t next_status = now_ms() + 5000, next_telemetry = now_ms() + 1000;
    uint32_t next_report = now_ms() + 500 + esp_random() % 1500; /* nodes booted together do not report in step */
    pm_espnow_rx rx;
    for (;;) {
        int got = pm_espnow_recv(&rx, pdMS_TO_TICKS(2));
        for (int i = 0; got && i < PM_ESPNOW_RX_DEPTH; i++) {
            if (hl_binary() && link_accepted(&rx)) bridge_forward(&rx);
            pm_net_rx(&s_net, now_ms(), rx.data, rx.len, rx.rssi_dbm);
            got = pm_espnow_recv(&rx, 0);
        }
        pm_net_tick(&s_net, now_ms());
        estop_poll(now_ms());
        hl_poll(node_cli_handle);
        uint32_t t = now_ms();
        if ((int32_t)(t - next_report) >= 0) {
            next_report = t + PM_NET_REPORT_PERIOD_MS;
            pm_net_send_neighbor_report(&s_net, t, PM_NET_REPORT_HOP_LIMIT);
        }
        if ((int32_t)(t - next_telemetry) >= 0) {
            next_telemetry = t + 1000;
            if (hl_binary()) send_telemetry();
        }
        if ((int32_t)(t - next_status) >= 0) {
            next_status = t + 5000;
            if (!hl_binary()) node_cli_status(); /* status line on the USB text console */
            ESP_LOGI(TAG, "id=%u nbrs=%u filtered=%lu", (unsigned)s_cfg.node_id, (unsigned)pm_net_neighbor_count(&s_net, t),
                     (unsigned long)pm_net_get_stats(&s_net)->rx_link_filtered);
        }
    }
}
