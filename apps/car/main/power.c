#include "power.h"
#include "car_config.h"
#include "car_pins.h"
#include "car_power.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"

#define SAMPLES 8                 /* raw readings averaged per channel and period */
#define RAW_FULL_SCALE_MV 3100    /* nominal 12 dB full scale, used only without eFuse calibration */

static const char *TAG = "power";
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static adc_oneshot_unit_handle_t s_adc;
static adc_cali_handle_t s_cali[2];
static adc_channel_t s_chan[2]; /* 0 battery, 1 rail */
static bool s_up;
static uint32_t s_since_ms;
static vbat_t s_vbat;
static power_state_t s_st;

static const divider_t k_div[2] = {
    {.r_top_ohm = CAR_VBAT_R_TOP_OHM, .r_bot_ohm = CAR_VBAT_R_BOT_OHM, .trim = CAR_VBAT_TRIM},
    {.r_top_ohm = CAR_KILL_R_TOP_OHM, .r_bot_ohm = CAR_KILL_R_BOT_OHM, .trim = CAR_KILL_TRIM},
};
static const vbat_cfg_t k_vbat = {.low_mv = CAR_VBAT_LOW_MV, .hyst_mv = CAR_VBAT_HYST_MV, .hold_ms = CAR_VBAT_HOLD_MS};
static const rail_cfg_t k_rail = {.on_mv = CAR_RAIL_ON_MV, .off_mv = CAR_RAIL_OFF_MV};

static bool setup_channel(int i, int gpio) {
    adc_unit_t unit;
    if (adc_oneshot_io_to_channel(gpio, &unit, &s_chan[i]) != ESP_OK || unit != ADC_UNIT_1) return false;
    adc_oneshot_chan_cfg_t cc = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    if (adc_oneshot_config_channel(s_adc, s_chan[i], &cc) != ESP_OK) return false;
    adc_cali_curve_fitting_config_t cf = {.unit_id = ADC_UNIT_1, .chan = s_chan[i], .atten = ADC_ATTEN_DB_12,
                                          .bitwidth = ADC_BITWIDTH_DEFAULT};
    if (adc_cali_create_scheme_curve_fitting(&cf, &s_cali[i]) != ESP_OK) s_cali[i] = NULL;
    return true;
}

void power_init(void) {
    s_st.checked = CAR_POWER_CHECKS;
    vbat_init(&s_vbat);
    if (!CAR_POWER_CHECKS) {
        ESP_LOGW(TAG, "rail and battery checks OFF (no-wheels bench image)");
        return;
    }
    adc_oneshot_unit_init_cfg_t uc = {.unit_id = ADC_UNIT_1};
    s_up = adc_oneshot_new_unit(&uc, &s_adc) == ESP_OK && setup_channel(0, CAR_PIN_VBAT_SENSE) &&
           setup_channel(1, CAR_PIN_KILL_SENSE);
    if (!s_up) {
        ESP_LOGE(TAG, "ADC1 on GPIO%d/%d failed: arming refused", CAR_PIN_VBAT_SENSE, CAR_PIN_KILL_SENSE);
        return;
    }
    s_st.calibrated = s_cali[0] != NULL && s_cali[1] != NULL;
    if (!s_st.calibrated) ESP_LOGW(TAG, "no ADC eFuse calibration: nominal scale, trim from a multimeter reading");
    s_since_ms = CAR_POWER_PERIOD_MS; /* first sample on the first update */
}

/* Pin voltage in mV, or -1 on a read error. */
static int read_pin_mv(int i) {
    int sum = 0, raw;
    for (int k = 0; k < SAMPLES; k++) {
        if (adc_oneshot_read(s_adc, s_chan[i], &raw) != ESP_OK) return -1;
        sum += raw;
    }
    raw = (sum + SAMPLES / 2) / SAMPLES;
    int mv;
    if (s_cali[i] != NULL) {
        if (adc_cali_raw_to_voltage(s_cali[i], raw, &mv) != ESP_OK) return -1;
    } else {
        mv = raw * RAW_FULL_SCALE_MV / 4095;
    }
    return mv < 0 ? 0 : mv;
}

void power_update(uint32_t dt_ms) {
    if (!s_up) return;
    s_since_ms += dt_ms;
    if (s_since_ms < CAR_POWER_PERIOD_MS) return;
    uint32_t period = s_since_ms;
    s_since_ms = 0;
    int vb = read_pin_mv(0), rl = read_pin_mv(1);
    power_state_t st;
    portENTER_CRITICAL(&s_lock);
    st = s_st;
    portEXIT_CRITICAL(&s_lock);
    if (vb < 0 || rl < 0) {
        st.sense_ok = false; /* fail safe: no arming, and an armed car disarms */
    } else {
        st.sense_ok = true;
        st.vbat_mv = divider_source_mv(&k_div[0], (uint32_t)vb);
        st.rail_mv = divider_source_mv(&k_div[1], (uint32_t)rl);
        st.vbat_low = vbat_step(&s_vbat, &k_vbat, st.vbat_mv, period);
        st.rail_on = rail_on_step(st.rail_on, &k_rail, st.rail_mv);
    }
    portENTER_CRITICAL(&s_lock);
    s_st = st;
    portEXIT_CRITICAL(&s_lock);
}

void power_get(power_state_t *out) {
    portENTER_CRITICAL(&s_lock);
    *out = s_st;
    portEXIT_CRITICAL(&s_lock);
}
