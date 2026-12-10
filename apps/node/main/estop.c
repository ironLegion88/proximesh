/* Emergency-stop button of a fixed node. See estop.h and logic/node_estop.h. */
#include "estop.h"

#include <stdio.h>

#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "host_link.h"
#include "node_cfg.h"
#include "node_estop.h"
#include "pm_wire.h"

#define ESTOP_GPIO GPIO_NUM_0 /* BOOT button, active low */

static const char *TAG = "estop";
static node_estop_t s_e;
static pm_net *s_net;
static uint32_t s_sent, s_send_fail;

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }
static bool pressed(void) { return gpio_get_level(ESTOP_GPIO) == 0; }

static void send_due(uint32_t now) {
    uint16_t id;
    uint8_t copy;
    while (node_estop_due(&s_e, now, &id, &copy)) {
        uint8_t p[16];
        int n = node_estop_payload(id, p, sizeof p);
        pm_net_opts o = { 0 /* CONTROL */, NODE_ESTOP_HOP_LIMIT, NODE_ESTOP_LIFETIME_MS };
        int r = n < 0 ? n : pm_net_send(s_net, now, PM_T_COMMAND, PM_NODE_BROADCAST, p, (size_t)n, &o);
        if (r < 0) {
            s_send_fail++;
            hl_print("estop: STOP cmd %04x copy %u/%u send FAILED (%d)", (unsigned)id, (unsigned)copy,
                     (unsigned)NODE_ESTOP_COPIES, r);
            ESP_LOGE(TAG, "STOP cmd %04x copy %u/%u send failed (%d)", (unsigned)id, (unsigned)copy,
                     (unsigned)NODE_ESTOP_COPIES, r);
        } else {
            s_sent++;
            hl_print("estop: STOP cmd %04x copy %u/%u sent t=%lu ms seq=%d", (unsigned)id, (unsigned)copy,
                     (unsigned)NODE_ESTOP_COPIES, (unsigned long)now, r);
            ESP_LOGW(TAG, "STOP cmd %04x copy %u/%u sent seq=%d", (unsigned)id, (unsigned)copy,
                     (unsigned)NODE_ESTOP_COPIES, r);
        }
    }
}

static void log_fired(const char *source, uint32_t now) {
    hl_print("estop: FIRED by %s t=%lu ms: STOP to every node, cmd %04x, %u copies %u ms apart, hop limit %u",
             source, (unsigned long)now, (unsigned)s_e.burst_id, (unsigned)NODE_ESTOP_COPIES,
             (unsigned)NODE_ESTOP_GAP_MS, (unsigned)NODE_ESTOP_HOP_LIMIT);
    ESP_LOGW(TAG, "FIRED by %s: STOP to every node, cmd %04x", source, (unsigned)s_e.burst_id);
}

void estop_init(pm_net *net, bool enabled) {
    s_net = net;
    gpio_config_t io = { .pin_bit_mask = 1ULL << ESTOP_GPIO, .mode = GPIO_MODE_INPUT,
                         .pull_up_en = GPIO_PULLUP_ENABLE, .pull_down_en = GPIO_PULLDOWN_DISABLE,
                         .intr_type = GPIO_INTR_DISABLE };
    esp_err_t e = gpio_config(&io);
    if (e != ESP_OK) ESP_LOGE(TAG, "GPIO0 config failed: %s", esp_err_to_name(e));
    node_estop_init(&s_e, enabled, pressed(), (uint16_t)esp_random(), now_ms());
    ESP_LOGI(TAG, "e-stop button %s", enabled ? "ON: BOOT sends STOP to every node" : "off");
}

void estop_poll(uint32_t now) {
    if (node_estop_button(&s_e, pressed(), now)) log_fired("BOOT button", now);
    send_due(now);
}

int estop_set(bool on) {
    node_estop_enable(&s_e, on, pressed(), now_ms());
    return node_cfg_set_u8("estop", on ? 1 : 0) == ESP_OK ? 0 : -1;
}

bool estop_enabled(void) { return s_e.enabled; }

bool estop_fire(const char *source) {
    uint32_t now = now_ms();
    if (!node_estop_fire(&s_e, now)) return false;
    log_fired(source, now);
    send_due(now); /* the first copy goes now, as for a press */
    return true;
}

void estop_describe(char *buf, size_t cap) {
    snprintf(buf, cap, "%s fired=%lu sent=%lu fail=%lu", s_e.enabled ? "on" : "off", (unsigned long)s_e.n_fired,
             (unsigned long)s_sent, (unsigned long)s_send_fail);
}
