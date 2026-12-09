#include "car_oper.h"

arm_block_t arm_check(const arm_in_t *in) {
    if (in->power_checked) {
        if (!in->sense_ok) return ARM_SENSE_FAILED;
        /* rail first: with the motor rail off the drivers are unpowered and nFAULT means nothing */
        if (!in->rail_on) return ARM_RAIL_OFF;
        if (in->vbat_low) return ARM_VBAT_LOW;
    }
    if (in->nfault_low) return ARM_DRIVER_FAULT;
    return ARM_OK;
}

const char *arm_block_text(arm_block_t b) {
    switch (b) {
    case ARM_OK: return "ok";
    case ARM_SENSE_FAILED: return "rail/battery sense not running";
    case ARM_RAIL_OFF: return "motor rail off (kill switch)";
    case ARM_VBAT_LOW: return "battery low";
    case ARM_DRIVER_FAULT: return "driver fault (nFAULT low)";
    }
    return "?";
}

void btn_init(btn_t *b, bool pressed_now) {
    b->raw_last = pressed_now;
    b->stable_ms = 0;
    b->pressed = pressed_now;
    b->held_ms = 0;
    b->long_fired = pressed_now;
}

btn_event_t btn_step(btn_t *b, const btn_cfg_t *c, bool pressed_raw, uint32_t dt_ms) {
    btn_event_t ev = BTN_NONE;
    if (pressed_raw != b->raw_last) {
        b->raw_last = pressed_raw;
        b->stable_ms = 0;
    } else if (b->stable_ms < c->debounce_ms) {
        b->stable_ms += dt_ms;
    }
    if (b->stable_ms >= c->debounce_ms && pressed_raw != b->pressed) {
        b->pressed = pressed_raw;
        if (pressed_raw) {
            b->held_ms = 0;
            b->long_fired = false;
        } else if (!b->long_fired) {
            ev = BTN_ARM;
        }
    }
    if (b->pressed && !b->long_fired) {
        b->held_ms += dt_ms;
        if (b->held_ms >= c->long_ms) {
            b->long_fired = true;
            ev = BTN_DISARM;
        }
    }
    return ev;
}

led_mode_t led_mode(bool armed, uint32_t faults, arm_block_t block) {
    if (faults) return LED_FAULT;
    if (armed) return LED_ARMED;
    return block == ARM_OK ? LED_READY : LED_BLOCKED;
}

bool led_on(led_mode_t m, uint32_t now_ms) {
    switch (m) {
    case LED_READY: return now_ms % 2000u < 100u;
    case LED_BLOCKED: return now_ms % 1000u < 500u;
    case LED_ARMED: return true;
    case LED_FAULT: return now_ms % 200u < 100u;
    }
    return false;
}
