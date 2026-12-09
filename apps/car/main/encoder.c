#include "encoder.h"
#include "car_config.h"
#include "car_pins.h"
#include "driver/gpio.h"
#include "driver/pulse_cnt.h"
#include "esp_attr.h"

#define LIM 30000

static pcnt_unit_handle_t s_unit[WHEEL_N];
static volatile int64_t s_acc[WHEEL_N];
static const bool k_inv[WHEEL_N] = {CAR_ENC_FL_INVERT, CAR_ENC_RL_INVERT, CAR_ENC_FR_INVERT, CAR_ENC_RR_INVERT};

static bool IRAM_ATTR on_reach(pcnt_unit_handle_t u, const pcnt_watch_event_data_t *e, void *ctx) {
    (void)u;
    s_acc[(int)(intptr_t)ctx] += e->watch_point_value; /* +LIM or -LIM; the hardware restarts from 0 */
    return false;
}

static void make(int idx, int a, int b) {
    pcnt_unit_config_t uc = {.low_limit = -LIM, .high_limit = LIM};
    ESP_ERROR_CHECK(pcnt_new_unit(&uc, &s_unit[idx]));
    pcnt_glitch_filter_config_t f = {.max_glitch_ns = 1000};
    ESP_ERROR_CHECK(pcnt_unit_set_glitch_filter(s_unit[idx], &f));
    gpio_set_pull_mode(a, GPIO_PULLUP_ONLY);
    gpio_set_pull_mode(b, GPIO_PULLUP_ONLY);
    pcnt_channel_handle_t ca, cb;
    pcnt_chan_config_t cca = {.edge_gpio_num = a, .level_gpio_num = b};
    pcnt_chan_config_t ccb = {.edge_gpio_num = b, .level_gpio_num = a};
    ESP_ERROR_CHECK(pcnt_new_channel(s_unit[idx], &cca, &ca));
    ESP_ERROR_CHECK(pcnt_new_channel(s_unit[idx], &ccb, &cb));
    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(ca, PCNT_CHANNEL_EDGE_ACTION_DECREASE, PCNT_CHANNEL_EDGE_ACTION_INCREASE));
    ESP_ERROR_CHECK(pcnt_channel_set_level_action(ca, PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_INVERSE));
    ESP_ERROR_CHECK(pcnt_channel_set_edge_action(cb, PCNT_CHANNEL_EDGE_ACTION_INCREASE, PCNT_CHANNEL_EDGE_ACTION_DECREASE));
    ESP_ERROR_CHECK(pcnt_channel_set_level_action(cb, PCNT_CHANNEL_LEVEL_ACTION_KEEP, PCNT_CHANNEL_LEVEL_ACTION_INVERSE));
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(s_unit[idx], LIM));
    ESP_ERROR_CHECK(pcnt_unit_add_watch_point(s_unit[idx], -LIM));
    pcnt_event_callbacks_t cbs = {.on_reach = on_reach};
    ESP_ERROR_CHECK(pcnt_unit_register_event_callbacks(s_unit[idx], &cbs, (void *)(intptr_t)idx));
    ESP_ERROR_CHECK(pcnt_unit_enable(s_unit[idx]));
    ESP_ERROR_CHECK(pcnt_unit_clear_count(s_unit[idx]));
    ESP_ERROR_CHECK(pcnt_unit_start(s_unit[idx]));
}

void encoder_init(void) {
    make(WHEEL_FL, CAR_PIN_ENC_FL_A, CAR_PIN_ENC_FL_B);
    make(WHEEL_RL, CAR_PIN_ENC_RL_A, CAR_PIN_ENC_RL_B);
    make(WHEEL_FR, CAR_PIN_ENC_FR_A, CAR_PIN_ENC_FR_B);
    make(WHEEL_RR, CAR_PIN_ENC_RR_A, CAR_PIN_ENC_RR_B);
}

int64_t encoder_count(wheel_t w) {
    int cnt = 0;
    int64_t acc;
    int64_t v;
    /* read acc and count consistently across a possible limit event */
    do {
        acc = s_acc[w];
        pcnt_unit_get_count(s_unit[w], &cnt);
    } while (acc != s_acc[w]);
    v = acc + cnt;
    return k_inv[w] ? -v : v;
}
