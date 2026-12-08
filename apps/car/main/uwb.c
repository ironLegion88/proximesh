/* BU03 range reader. See uwb.h. */
#include "uwb.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "bu03_uart2.h"
#include "car_config.h"
#include "car_pins.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nav.h"
#include "nvs.h"
#include "nvs_flash.h"

#define UWB_UART UART_NUM_1
#define UWB_NVS_NAMESPACE "proximesh" /* shared with pm_espnow and car_link_mesh */
#define UWB_RX_BUF 1024

static const char *TAG = "uwb";
static bool s_self;
static bu03_stream_t s_st;
static volatile unsigned s_dump;
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
/* Written by the reader task, read by the CLI under s_lock. */
typedef struct {
    uint32_t used, zero, too_far, csum_dropped, bytes;
    uint32_t last_mm, last_slot[4];
    uint8_t last_len;
    int64_t last_us;
    uint32_t rate_hz;
} uwb_stats_t;
static uwb_stats_t s_k;

bool uwb_self_estimating(void) { return s_self; }

int uwb_cfg_set(long on) {
    if (on != 0 && on != 1) return -1;
    nvs_handle_t h;
    if (nvs_open(UWB_NVS_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) return -1;
    esp_err_t e = nvs_set_u8(h, "uwb", (uint8_t)on);
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e == ESP_OK ? 0 : -1;
}

void uwb_dump(unsigned n) { s_dump = n; }

static void on_frame(void *ctx, const bu03_frame_t *f) {
    (void)ctx;
    int64_t now = esp_timer_get_time();
    if (s_dump) {
        s_dump--;
        printf("bu03 len=%02x csum=%s slot0=%" PRIu32 " slot1=%" PRIu32 " slot2=%" PRIu32 " slot3=%" PRIu32 " |",
               f->length_byte, f->checksum_ok ? "ok" : "BAD", f->slot[0], f->slot[1], f->slot[2], f->slot[3]);
        for (int i = 0; i < BU03_FRAME_LEN; i++) printf(" %02x", f->raw[i]);
        printf("\n");
    }
    uint32_t mm = f->slot[0] * CAR_UWB_MM_PER_UNIT;
    bool use = false;
    portENTER_CRITICAL(&s_lock);
    s_k.last_len = f->length_byte;
    memcpy(s_k.last_slot, f->slot, sizeof s_k.last_slot);
    s_k.last_mm = mm;
    s_k.last_us = now;
    if (!f->checksum_ok && CAR_UWB_STRICT_CHECKSUM) s_k.csum_dropped++;
    else if (f->slot[0] == 0) s_k.zero++; /* no range in this frame */
    else if (mm > CAR_UWB_MAX_RANGE_MM) s_k.too_far++;
    else { s_k.used++; use = true; }
    portEXIT_CRITICAL(&s_lock);
    if (use) nav_on_range_mm(mm);
}

static void reader_task(void *arg) {
    (void)arg;
    uint8_t buf[128];
    uint32_t win_frames = 0;
    int64_t win_start = esp_timer_get_time();
    for (;;) {
        int n = uart_read_bytes(UWB_UART, buf, sizeof buf, pdMS_TO_TICKS(20));
        if (n > 0) {
            win_frames += bu03_stream_feed(&s_st, buf, (size_t)n, on_frame, NULL);
            portENTER_CRITICAL(&s_lock);
            s_k.bytes += (uint32_t)n;
            portEXIT_CRITICAL(&s_lock);
        }
        int64_t now = esp_timer_get_time();
        if (now - win_start >= 1000000) {
            portENTER_CRITICAL(&s_lock);
            s_k.rate_hz = win_frames;
            portEXIT_CRITICAL(&s_lock);
            win_frames = 0;
            win_start = now;
        }
    }
}

void uwb_init(void) {
    esp_err_t e = nvs_flash_init(); /* the mesh link's own call is then a no-op */
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        e = nvs_flash_erase();
        if (e == ESP_OK) e = nvs_flash_init();
    }
    nvs_handle_t h;
    uint8_t v = 0;
    if (e == ESP_OK && nvs_open(UWB_NVS_NAMESPACE, NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_u8(h, "uwb", &v) != ESP_OK) v = 0;
        nvs_close(h);
    }
    if (v != 1) {
        ESP_LOGI(TAG, "BU03 reader off: positions come from the mesh (`uwb on` and reset to estimate on the car)");
        return;
    }
    bu03_stream_init(&s_st, false); /* checksum policy is applied per frame, so the dump shows bad ones too */
    uart_config_t c = {.baud_rate = 115200, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE,
                       .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
                       .source_clk = UART_SCLK_DEFAULT};
    e = uart_driver_install(UWB_UART, UWB_RX_BUF, 0, 0, NULL, 0);
    if (e == ESP_OK) e = uart_param_config(UWB_UART, &c);
    if (e == ESP_OK) e = uart_set_pin(UWB_UART, UART_PIN_NO_CHANGE, CAR_PIN_UWB_RX, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
    if (e == ESP_OK) e = gpio_pullup_en(CAR_PIN_UWB_RX); /* idle high when the BU03 is unplugged */
    if (e != ESP_OK) {
        ESP_LOGE(TAG, "UART%d on GPIO%d failed (%s): no BU03 ranges, the car's position stays LOST", UWB_UART,
                 CAR_PIN_UWB_RX, esp_err_to_name(e));
        s_self = true; /* still the estimator: publishing LOST is the honest answer */
        return;
    }
    s_self = true;
    /* Core 0 with the mesh task; below the control task, above the console. */
    if (xTaskCreatePinnedToCore(reader_task, "uwb", 3072, NULL, 6, NULL, 0) != pdPASS)
        ESP_LOGE(TAG, "reader task failed: no BU03 ranges");
    else
        ESP_LOGI(TAG, "BU03 reader on UART%d RX GPIO%d, 115200 8N1; the car estimates its own position", UWB_UART,
                 CAR_PIN_UWB_RX);
}

void uwb_print(void) {
    if (!s_self) {
        printf("uwb: off (positions from the mesh); `uwb on` and reset to read the BU03 here\n");
        return;
    }
    uwb_stats_t k;
    portENTER_CRITICAL(&s_lock);
    k = s_k;
    portEXIT_CRITICAL(&s_lock);
    int64_t now = esp_timer_get_time();
    printf("uwb: GPIO%d bytes=%" PRIu32 " frames=%" PRIu32 " (%" PRIu32 "/s) used=%" PRIu32 " zero=%" PRIu32
           " too_far=%" PRIu32 " csum_dropped=%" PRIu32 "\n", CAR_PIN_UWB_RX, k.bytes, s_st.frames, k.rate_hz, k.used,
           k.zero, k.too_far, k.csum_dropped);
    printf("  parser: bad_format=%" PRIu32 " bad_checksum=%" PRIu32 " skipped_bytes=%" PRIu32 "\n", s_st.bad_format,
           s_st.bad_checksum, s_st.skipped_bytes);
    if (k.last_us)
        printf("  last: %" PRIu32 " mm (slots %" PRIu32 " %" PRIu32 " %" PRIu32 " %" PRIu32 ", len %02x) %lld ms ago\n",
               k.last_mm, k.last_slot[0], k.last_slot[1], k.last_slot[2], k.last_slot[3], k.last_len,
               (long long)((now - k.last_us) / 1000));
    else
        printf("  last: no frame yet\n");
}
