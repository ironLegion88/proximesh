/* ProxiMesh node application skeleton: NVS init, version and node ID logging. */
#include <stdint.h>

#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "pm_wire.h"

#define PM_NODE_FW_VERSION "0.1.0"
#define PM_NODE_ID_KEY "node_id"
#define PM_NODE_ID_DEFAULT 1 /* provisioning writes the real ID to NVS */

static const char *TAG = "pm_node";

static uint8_t load_node_id(void) {
    nvs_handle_t h;
    uint8_t id = PM_NODE_ID_DEFAULT;
    if (nvs_open("proximesh", NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_u8(h, PM_NODE_ID_KEY, &id) != ESP_OK) id = PM_NODE_ID_DEFAULT;
        nvs_close(h);
    }
    return id;
}

void app_main(void) {
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    ESP_LOGI(TAG, "ProxiMesh node fw %s, wire v%u, node id %u", PM_NODE_FW_VERSION,
             (unsigned)PM_VERSION, (unsigned)load_node_id());
}
