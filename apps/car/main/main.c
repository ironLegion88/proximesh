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
#include "safety.h"
#include "speed_pi.h"
#include "uwb.h"

#define FW_VERSION "0.2.0"
static const char *TAG = "car";
car_ctl_t g_ctl;

static speed_pi_t s_pi[2];
static int s_stall_ms[2];
static bool s_halt_printed;

static float clampf(float v, float lim) { return v > lim ? lim : (v < -lim ? -lim : v); }

static void control_task(void *arg) {
    (void)arg;
    esp_task_wdt_add(NULL);
    car_cfg_t cfg = car_default_cfg();
    car_sm_t sm; car_sm_init(&sm);
    int64_t last_us = esp_timer_get_time();
    int btn_low_ms = 0;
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

        /* ARM button: held low 100 ms arms; the latching e-stop on the motor bus is independent hardware */
        btn_low_ms = (gpio_get_level(CAR_PIN_ARM_BTN) == 0) ? btn_low_ms + CAR_CTRL_PERIOD_MS : 0;
        if (btn_low_ms == 100) { safety_clear_faults(); g_ctl.stop_cmd = false; g_ctl.armed = true; }

        if (g_ctl.start_request) { nav_set_start(0.0f); g_ctl.start_request = false; }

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
            if (!motor_stby_is_high() && !safety_try_enable_drivers()) want = false;
        }
        if (!want) {
            safety_disable_drivers();
            speed_pi_reset(&s_pi[0]); speed_pi_reset(&s_pi[1]);
            s_stall_ms[0] = s_stall_ms[1] = 0;
        } else {
            float v[2] = {n.v_l, n.v_r};
            for (int i = 0; i < 2; i++) {
                float d = open_loop ? g_ctl.bench_duty
                                    : speed_pi_step(&s_pi[i], target, v[i], dt);
                motor_set_duty((motor_side_t)i, clampf(d, CAR_DUTY_MAX));
                /* stall: commanded motion, no wheel movement. The no-wheels bench image skips it. */
                if (!CAR_NO_WHEELS && (fabsf(target) >= CAR_STALL_MIN_TARGET_MPS || (open_loop && fabsf(g_ctl.bench_duty) > 0.3f))) {
                    float thr = open_loop ? 0.01f : CAR_STALL_SPEED_FRAC * fabsf(target);
                    if (fabsf(v[i]) < thr) s_stall_ms[i] += CAR_CTRL_PERIOD_MS; else s_stall_ms[i] = 0;
                    if (s_stall_ms[i] >= CAR_STALL_TIME_MS) {
                        safety_fault(FAULT_STALL);
                        ESP_LOGE(TAG, "stall fault on %s", i ? "right" : "left");
                    }
                }
            }
        }

        /* G15 measurement: wheels stationary after an expiry */
        car_stop_trace_t tr; safety_trace_get(&tr);
        if (tr.pending && tr.stby_done && !tr.halt_done && n.stationary) {
            safety_trace_halt(n.last_move_us > tr.t_expiry_us ? n.last_move_us : tr.t_expiry_us);
            s_halt_printed = false;
        }
        safety_trace_get(&tr);
        if (tr.halt_done && !s_halt_printed) {
            s_halt_printed = true;
            printf("[G15] T_stop=%lld us, T_halt=%lld us\n", (long long)(tr.t_stby_low_us - tr.t_expiry_us),
                   (long long)(tr.t_halt_us - tr.t_expiry_us));
        }
    }
}

void app_main(void) {
    /* First action: drivers off. External pull-downs cover the time before this line. */
    motor_init();
    safety_init();
    gpio_config_t b = {.pin_bit_mask = 1ULL << CAR_PIN_ARM_BTN, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config(&b);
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
