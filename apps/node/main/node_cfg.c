#include "node_cfg.h"

#include "esp_mac.h"
#include "nvs.h"
#include "pm_espnow.h"

static uint8_t get_u8(nvs_handle_t h, const char *key, uint8_t def, int *found) {
    uint8_t v = def;
    if (nvs_get_u8(h, key, &v) != ESP_OK) { v = def; if (found) *found = 0; }
    return v;
}

void node_cfg_load(node_cfg_t *c) {
    nvs_handle_t h;
    uint8_t mac[6] = { 0 };
    int found = 1;
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    c->node_id = (uint8_t)(10 + mac[5] % 200); /* unprovisioned fallback, 10..209 */
    c->role = NODE_ROLE_RELAY;
    c->net_id = 1;
    c->epoch = 0;
    c->provisioned = 0;
    c->estop = 0;
    if (nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READWRITE, &h) == ESP_OK) {
        found = 1;
        uint8_t id = get_u8(h, "node_id", 0, &found);
        if (found && id >= 1 && id <= 239) { c->node_id = id; c->provisioned = 1; }
        c->role = get_u8(h, "role", NODE_ROLE_RELAY, NULL) == NODE_ROLE_BRIDGE ? NODE_ROLE_BRIDGE : NODE_ROLE_RELAY;
        c->net_id = get_u8(h, "net_id", 1, NULL);
        c->estop = get_u8(h, "estop", 0, NULL) == 1;
        c->epoch = (uint8_t)(get_u8(h, "epoch", 0, NULL) + 1);
        nvs_set_u8(h, "epoch", c->epoch);
        nvs_commit(h);
        nvs_close(h);
    }
    c->channel = pm_espnow_nvs_get_channel();
}

esp_err_t node_cfg_set_u8(const char *key, uint8_t value) {
    nvs_handle_t h;
    esp_err_t e = nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READWRITE, &h);
    if (e != ESP_OK) return e;
    e = nvs_set_u8(h, key, value);
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e;
}

const char *node_role_name(uint8_t role) { return role == NODE_ROLE_BRIDGE ? "bridge" : "relay"; }
