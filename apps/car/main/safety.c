#include "safety.h"
#include "car_pins.h"
#include "driver/gpio.h"
#include "driver/gpio_filter.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "motor.h"
#include "run_wd.h"

static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static run_wd_t s_wd;
static volatile uint32_t s_faults;
static esp_timer_handle_t s_timer;
static car_stop_trace_t s_trace;
static volatile uint32_t s_nfault_events;

/* ISR-dispatched: independent of every task. */
static void IRAM_ATTR wd_expired_cb(void *arg) {
    (void)arg;
    portENTER_CRITICAL_ISR(&s_lock);
    motor_nsleep_low();
    int64_t t = esp_timer_get_time();
    run_wd_expire(&s_wd);
    if (s_trace.pending && !s_trace.nsleep_done) { s_trace.t_nsleep_low_us = t; s_trace.nsleep_done = true; }
    portEXIT_CRITICAL_ISR(&s_lock);
}

void safety_init(void) {
    run_wd_init(&s_wd);
    esp_timer_create_args_t a = {.callback = wd_expired_cb, .dispatch_method = ESP_TIMER_ISR, .name = "run_wd"};
    ESP_ERROR_CHECK(esp_timer_create(&a, &s_timer));
    motor_nsleep_low();
}

bool safety_feed_run_enable(uint32_t t_ctl_ms, uint32_t wire_age_ms, uint32_t u_ms) {
    int64_t now = esp_timer_get_time();
    bool ok;
    portENTER_CRITICAL(&s_lock);
    ok = run_wd_feed(&s_wd, now, t_ctl_ms, wire_age_ms, u_ms);
    int64_t exp = s_wd.expiry_us;
    if (ok) {
        esp_timer_stop(s_timer);
        s_trace.t_expiry_us = exp;
        s_trace.pending = true; s_trace.nsleep_done = false; s_trace.halt_done = false;
        esp_timer_start_once(s_timer, (uint64_t)(exp - now));
    }
    portEXIT_CRITICAL(&s_lock);
    if (!ok) safety_expire_now();
    return ok;
}

void safety_expire_now(void) {
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL(&s_lock);
    esp_timer_stop(s_timer);
    run_wd_expire(&s_wd);
    motor_nsleep_low();
    /* Stop trace (G15): only the first expiry after the latest grant is measured; one forced before the scheduled
     * instant is timed from now. Once nSLEEP is low that stop is measured, so a repeated withdrawal while stopped
     * (run_enable = 0 in every heartbeat during an emergency stop) or one before any grant leaves the trace, and its
     * single [G15] line, alone. */
    if (s_trace.pending && !s_trace.nsleep_done) {
        if (s_trace.t_expiry_us > now) s_trace.t_expiry_us = now;
        s_trace.t_nsleep_low_us = esp_timer_get_time();
        s_trace.nsleep_done = true;
    }
    portEXIT_CRITICAL(&s_lock);
}

bool safety_run_enable_valid(void) {
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL(&s_lock);
    bool v = run_wd_valid(&s_wd, now);
    portEXIT_CRITICAL(&s_lock);
    return v;
}

bool safety_try_enable_drivers(void) {
    int64_t now = esp_timer_get_time();
    bool ok;
    portENTER_CRITICAL(&s_lock);
    ok = run_wd_valid(&s_wd, now) && s_faults == 0;
    if (ok) motor_nsleep_high();
    portEXIT_CRITICAL(&s_lock);
    return ok;
}

void safety_disable_drivers(void) {
    portENTER_CRITICAL(&s_lock);
    motor_nsleep_low();
    portEXIT_CRITICAL(&s_lock);
    motor_outputs_zero();
}

/* Faults are also set from the nFAULT ISR, so every update holds the lock. */
void safety_fault(car_fault_t f) {
    portENTER_CRITICAL(&s_lock);
    s_faults |= (uint32_t)f;
    motor_nsleep_low();
    portEXIT_CRITICAL(&s_lock);
    motor_outputs_zero();
}
uint32_t safety_faults(void) { return s_faults; }
void safety_clear_faults(void) {
    portENTER_CRITICAL(&s_lock);
    s_faults = 0;
    portEXIT_CRITICAL(&s_lock);
}

/* nFAULT falling edge: over-current or over-temperature in either DRV8833. Only meaningful while the drivers
 * are awake; asleep, nFAULT is released and an edge can only be noise or the motor rail going down. */
#if CAR_PIN_NFAULT >= 0
static void IRAM_ATTR nfault_isr(void *arg) {
    (void)arg;
    portENTER_CRITICAL_ISR(&s_lock);
    if (motor_nsleep_is_high()) {
        motor_nsleep_low();
        s_faults |= (uint32_t)FAULT_DRIVER;
        s_nfault_events++;
    }
    portEXIT_CRITICAL_ISR(&s_lock);
}
#endif

void safety_nfault_init(void) {
#if CAR_PIN_NFAULT < 0
    ESP_LOGI("safety", "no nFAULT pin: driver faults are not reported");
#else
    gpio_config_t c = {.pin_bit_mask = 1ULL << CAR_PIN_NFAULT, .mode = GPIO_MODE_INPUT,
                       .pull_up_en = GPIO_PULLUP_ENABLE, .intr_type = GPIO_INTR_NEGEDGE};
    ESP_ERROR_CHECK(gpio_config(&c));
    /* drops pulses shorter than two IO-MUX clocks (~25 ns): switching spikes, not DRV8833 fault pulses */
    gpio_glitch_filter_handle_t f;
    gpio_pin_glitch_filter_config_t fc = {.clk_src = GLITCH_FILTER_CLK_SRC_DEFAULT, .gpio_num = CAR_PIN_NFAULT};
    if (gpio_new_pin_glitch_filter(&fc, &f) != ESP_OK || gpio_glitch_filter_enable(f) != ESP_OK)
        ESP_LOGW("safety", "nFAULT glitch filter unavailable");
    esp_err_t e = gpio_install_isr_service(ESP_INTR_FLAG_IRAM);
    if (e != ESP_OK && e != ESP_ERR_INVALID_STATE) ESP_ERROR_CHECK(e); /* INVALID_STATE: already installed */
    ESP_ERROR_CHECK(gpio_isr_handler_add(CAR_PIN_NFAULT, nfault_isr, NULL));
#endif
}

bool safety_nfault_low(void) {
#if CAR_PIN_NFAULT < 0
    return false;
#else
    return gpio_get_level(CAR_PIN_NFAULT) == 0;
#endif
}
uint32_t safety_nfault_events(void) { return s_nfault_events; }

void safety_trace_get(car_stop_trace_t *out) {
    portENTER_CRITICAL(&s_lock);
    *out = s_trace;
    portEXIT_CRITICAL(&s_lock);
}
void safety_trace_halt(int64_t t_us) {
    portENTER_CRITICAL(&s_lock);
    if (s_trace.pending && s_trace.nsleep_done && !s_trace.halt_done) { s_trace.t_halt_us = t_us; s_trace.halt_done = true; }
    portEXIT_CRITICAL(&s_lock);
}
