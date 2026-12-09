#include "wheel_enc.h"

static float absf(float v) { return v < 0.0f ? -v : v; }

void side_speed_init(side_speed_t *s) { s->over_ms = 0; s->disagree = false; s->events = 0; }

float side_speed_step(side_speed_t *s, const side_speed_cfg_t *c, float v_front, float v_rear, uint32_t dt_ms) {
    if (absf(v_front - v_rear) > c->disagree_mps) {
        if (s->over_ms < c->disagree_ms) s->over_ms += dt_ms;
        if (s->over_ms >= c->disagree_ms && !s->disagree) { s->disagree = true; s->events++; }
    } else {
        s->over_ms = 0;
        s->disagree = false;
    }
    return 0.5f * (v_front + v_rear);
}

void wheel_stall_init(wheel_stall_t *w, int64_t count) { w->ref = count; w->still_ms = 0; }

bool wheel_stall_step(wheel_stall_t *w, const wheel_stall_cfg_t *c, float duty, int64_t count, uint32_t dt_ms) {
    if (!(absf(duty) >= c->duty_min)) { /* not commanded: restart the window here */
        w->ref = count;
        w->still_ms = 0;
        return false;
    }
    int64_t moved = count - w->ref;
    if (duty < 0.0f) moved = -moved;
    if (moved >= c->min_counts) {
        w->ref = count;
        w->still_ms = 0;
        return false;
    }
    if (moved < 0) w->ref = count; /* pushed backwards: progress counts again from here */
    if (w->still_ms < c->time_ms) w->still_ms += dt_ms;
    return w->still_ms >= c->time_ms;
}

bool underspeed_step(uint32_t *slow_ms, const underspeed_cfg_t *c, float target_mps, float v_mps, uint32_t dt_ms) {
    float t = absf(target_mps);
    if (!(t >= c->min_target_mps)) { *slow_ms = 0; return false; }
    float v_dir = target_mps < 0.0f ? -v_mps : v_mps; /* speed in the target direction */
    if (v_dir < c->frac * t) {
        if (*slow_ms < c->time_ms) *slow_ms += dt_ms;
    } else {
        *slow_ms = 0;
    }
    return *slow_ms >= c->time_ms;
}
