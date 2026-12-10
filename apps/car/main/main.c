/* ProxiMesh demonstration car controller (Glyph S3). Motors are off by default and on every fault. */
#include <math.h>
#include <stdio.h>
#include "cal.h"
#include "car_config.h"
#include "car_ctl.h"
#include "car_link.h"
#include "car_pins.h"
#include "car_sm.h"
#include "driver/gpio.h"
#include "encoder.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "motor.h"
#include "nav.h"
#include "power.h"
#include "safety.h"
#include "speed_pi.h"
#include "sdkconfig.h"
#include "uwb.h"
#include "wheel_enc.h"

#define FW_VERSION "0.3.0"
static const char *TAG = "car";
car_ctl_t g_ctl;

static speed_pi_t s_pi[2];
static wheel_stall_t s_stall[WHEEL_N];
static uint32_t s_slow_ms[SIDE_N];
static bool s_halt_printed;
static const wheel_stall_cfg_t k_stall = {.duty_min = CAR_STALL_DUTY_MIN, .time_ms = CAR_STALL_TIME_MS,
                                          .min_counts = CAR_STALL_MIN_COUNTS};
static const underspeed_cfg_t k_slow = {.frac = CAR_STALL_SPEED_FRAC, .min_target_mps = CAR_STALL_MIN_TARGET_MPS,
                                        .time_ms = CAR_STALL_TIME_MS};
static const char *const k_wheel_name[WHEEL_N] = {"front left", "rear left", "front right", "rear right"};
static uint32_t s_faults_seen;
static const btn_cfg_t k_btn = {.debounce_ms = CAR_BTN_DEBOUNCE_MS, .long_ms = CAR_BTN_LONG_MS};

#define CAR_PIN_ON_UART0(p) ((p) == 43 || (p) == 44)
#if defined(CONFIG_ESP_CONSOLE_UART_NUM) && CONFIG_ESP_CONSOLE_UART_NUM == 0 && \
    (CAR_PIN_ON_UART0(CAR_PIN_L_IN1) || CAR_PIN_ON_UART0(CAR_PIN_L_IN2))
#error "left DRV8833 inputs on UART0's pads (GPIO43/44) while the console uses UART0: keep the console on USB"
#endif
static void led_set(bool on) {
#if CAR_STATUS_LED
    gpio_set_level(CAR_PIN_STATUS_LED, on == (bool)CAR_STATUS_LED_ACTIVE_HIGH);
#else
    (void)on;
#endif
}

static float clampf(float v, float lim) { return v > lim ? lim : (v < -lim ? -lim : v); }

/* ARM buttons, both active low: SW1 where the board fits it and the Glyph's BOOT button. They are read as two
 * contacts in parallel into one debouncer, so either behaves exactly as the ARM button. */
static bool arm_btn_pressed(void) {
    return gpio_get_level(CAR_PIN_ARM_BTN) == 0 || gpio_get_level(CAR_PIN_BOOT_BTN) == 0;
}

static void arm_inputs(arm_in_t *in) {
    power_state_t p; power_get(&p);
    in->power_checked = p.checked; in->sense_ok = p.sense_ok; in->rail_on = p.rail_on; in->vbat_low = p.vbat_low;
    in->nfault_low = safety_nfault_low();
}

arm_block_t car_arm(void) {
    arm_in_t in; arm_inputs(&in);
    arm_block_t b = arm_check(&in);
    if (b != ARM_OK) return b;
    safety_clear_faults();
    g_ctl.stop_cmd = false;
    g_ctl.armed = true;
    return ARM_OK;
}

void car_disarm(void) {
    g_ctl.armed = false; g_ctl.bench_run = false;
    safety_disable_drivers();
}

static void control_task(void *arg) {
    (void)arg;
    esp_task_wdt_add(NULL);
    car_cfg_t cfg = car_default_cfg();
    car_sm_t sm; car_sm_init(&sm);
    int64_t last_us = esp_timer_get_time();
    btn_t btn; btn_init(&btn, arm_btn_pressed());
    car_state_t last_state = CAR_STOPPED;
    TickType_t wake = xTaskGetTickCount();

    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(CAR_CTRL_PERIOD_MS));
        esp_task_wdt_reset();
        int64_t now = esp_timer_get_time();
        float dt = (float)(now - last_us) * 1e-6f;
        last_us = now;
        if (dt <= 0.0f) continue;

        nav_update(now, dt);
        nav_state_t n; nav_get(&n);
        uint32_t now_ms = (uint32_t)(now / 1000);

        power_update(CAR_CTRL_PERIOD_MS);

        /* ARM button (SW1 or BOOT): a short press arms on release if the arming gate allows it, a long press
         * disarms. The motor kill switch is independent hardware. */
        switch (btn_step(&btn, &k_btn, arm_btn_pressed(), CAR_CTRL_PERIOD_MS)) {
        case BTN_ARM: {
            arm_block_t b = car_arm();
            if (b == ARM_OK) ESP_LOGI(TAG, "ARM button: armed");
            else ESP_LOGW(TAG, "ARM button: refused, %s", arm_block_text(b));
            break;
        }
        case BTN_DISARM:
            car_disarm();
            ESP_LOGI(TAG, "ARM button (long press): disarmed");
            break;
        default:
            break;
        }

        if (g_ctl.start_request) { nav_set_start(0.0f); g_ctl.start_request = false; }

        /* Driver fault held low while awake: the ISR catches the edge, this catches the level. */
        if (safety_nfault_low() && motor_nsleep_is_high()) safety_fault(FAULT_DRIVER);
        /* A latched fault disarms: motion needs a new arm, which clears it. */
        uint32_t faults = safety_faults();
        if (faults & ~s_faults_seen & FAULT_DRIVER) ESP_LOGE(TAG, "driver fault (nFAULT low): nSLEEP low");
        s_faults_seen = faults;
        if (faults && g_ctl.armed) {
            car_disarm();
            ESP_LOGE(TAG, "disarmed: fault 0x%x latched; arm to clear", (unsigned)faults);
        }
        /* The arming preconditions hold for as long as the car is armed: kill switch off, battery low or the
         * sense failing disarms it, and turning the rail back on needs a new arm. */
        if (g_ctl.armed) {
            arm_in_t ai; arm_inputs(&ai);
            arm_block_t b = arm_check(&ai);
            if (b != ARM_OK) {
                car_disarm();
                ESP_LOGE(TAG, "disarmed: %s", arm_block_text(b));
            }
        }

        bool run_ok = safety_run_enable_valid();
        bool want = false;
        float target = 0.0f;
        bool open_loop = false;

        if (g_ctl.bench) {
            want = g_ctl.armed && g_ctl.bench_run && !g_ctl.stop_cmd && run_ok && safety_faults() == 0;
            target = g_ctl.bench_mps; open_loop = g_ctl.bench_open_loop;
            if (!run_ok) g_ctl.bench_run = false;
            sm.state = CAR_STOPPED;
        } else {
            car_link_status_t ls; car_link_poll(&ls);
            car_in_t in = {.now_ms = now_ms, .armed = g_ctl.armed, .fault = safety_faults() != 0,
                           .stop_cmd = g_ctl.stop_cmd, .run_enable = run_ok, .progress_known = n.progress_known,
                           .s_m = n.s_m, .coord_fresh = ls.coord_fresh, .lease_valid = ls.lease_valid,
                           .lease_remaining_ms = ls.lease_remaining_ms, .release_acked = ls.release_acked};
            car_out_t out;
            car_sm_step(&sm, &cfg, &in, &out);
            want = out.drive_allowed; target = out.speed_target_mps;
            if (out.send_request) car_link_request(n.s_m, sm.state == CAR_STOPPED_IN_ZONE);
            if (out.send_release) car_link_release();
            car_link_report_stopped_in_zone(out.in_zone_stopped);
            if (sm.state != last_state) {
                /* tell the zone client: committed to the zone, or gave it up before entry */
                if (sm.state == CAR_CROSSING) car_link_entered();
                else if (sm.state == CAR_STOPPED && (last_state == CAR_APPROACH || last_state == CAR_WAIT_AT_LINE))
                    car_link_abort();
                ESP_LOGI(TAG, "state %s -> %s (s=%.2f)", car_state_name(last_state), car_state_name(sm.state), (double)n.s_m);
                last_state = sm.state;
            }
        }

        if (want) {
            if (!motor_nsleep_is_high() && !safety_try_enable_drivers()) want = false;
        }
        if (!want) {
            safety_disable_drivers();
            speed_pi_reset(&s_pi[0]); speed_pi_reset(&s_pi[1]);
            for (int w = 0; w < WHEEL_N; w++) wheel_stall_init(&s_stall[w], n.count[w]);
            s_slow_ms[0] = s_slow_ms[1] = 0;
        } else {
            float v[SIDE_N] = {n.v_l, n.v_r};
            for (int i = 0; i < SIDE_N; i++) {
                float d = clampf(open_loop ? g_ctl.bench_duty : speed_pi_step(&s_pi[i], target, v[i], dt), CAR_DUTY_MAX);
                motor_set_duty((motor_side_t)i, d);
                /* stall: a wheel of a driven side that does not turn, or a side far below its target.
                 * The no-wheels bench image skips it. */
                if (CAR_NO_WHEELS) continue;
                for (int w = 2 * i; w < 2 * i + 2; w++) {
                    if (wheel_stall_step(&s_stall[w], &k_stall, d, n.count[w], CAR_CTRL_PERIOD_MS)) {
                        safety_fault(FAULT_STALL);
                        ESP_LOGE(TAG, "stall fault: %s wheel not turning at duty %.2f", k_wheel_name[w], (double)d);
                    }
                }
                if (!open_loop && underspeed_step(&s_slow_ms[i], &k_slow, target, v[i], CAR_CTRL_PERIOD_MS)) {
                    safety_fault(FAULT_STALL);
                    ESP_LOGE(TAG, "stall fault: %s side at %.3f m/s for a %.3f m/s target", i ? "right" : "left",
                             (double)v[i], (double)target);
                }
            }
        }

        {
            arm_in_t ai; arm_inputs(&ai);
            led_set(led_on(led_mode(g_ctl.armed, safety_faults(), arm_check(&ai)), now_ms));
        }

        /* G15 measurement: wheels stationary after the first expiry since the latest grant; one line per stop */
        car_stop_trace_t tr; safety_trace_get(&tr);
        if (tr.pending && tr.nsleep_done && !tr.halt_done && n.stationary) {
            safety_trace_halt(n.last_move_us > tr.t_expiry_us ? n.last_move_us : tr.t_expiry_us);
            s_halt_printed = false;
        }
        safety_trace_get(&tr);
        if (tr.halt_done && !s_halt_printed) {
            s_halt_printed = true;
            printf("[G15] T_stop=%lld us, T_halt=%lld us\n", (long long)(tr.t_nsleep_low_us - tr.t_expiry_us),
                   (long long)(tr.t_halt_us - tr.t_expiry_us));
        }
    }
}

void app_main(void) {
    /* First action: drivers off. External pull-downs cover the time before this line. */
    motor_init();
    safety_init();
    safety_nfault_init();
    power_init();
    gpio_config_t b = {.pin_bit_mask = (1ULL << CAR_PIN_ARM_BTN) | (1ULL << CAR_PIN_BOOT_BTN), .mode = GPIO_MODE_INPUT,
                       .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config(&b);
#if CAR_STATUS_LED
    gpio_config_t led = {.pin_bit_mask = 1ULL << CAR_PIN_STATUS_LED, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&led);
    led_set(false);
#endif
    encoder_init();
    nav_init();
    uwb_init(); /* first: the link asks whether the car is its own position estimator */
    cal_init(); /* stored lane reference, if any (NVS is up after uwb_init) */
    car_link_init();
    speed_pi_init(&s_pi[0], CAR_PI_KP, CAR_PI_KI, CAR_PI_KFF, CAR_DUTY_MAX);
    speed_pi_init(&s_pi[1], CAR_PI_KP, CAR_PI_KI, CAR_PI_KFF, CAR_DUTY_MAX);
    ESP_LOGI(TAG, "ProxiMesh car fw %s: drivers OFF, disarmed", FW_VERSION);
    if (CAR_NO_WHEELS)
        ESP_LOGW(TAG, "NO-WHEELS bench image: stall check OFF. For a bare Glyph only; never fit it to the car.");
    xTaskCreatePinnedToCore(control_task, "ctrl", 4096, NULL, configMAX_PRIORITIES - 2, NULL, 1);
    cli_start();
}
