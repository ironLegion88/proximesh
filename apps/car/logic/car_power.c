#include "car_power.h"

uint32_t divider_source_mv(const divider_t *d, uint32_t pin_mv) {
    if (d->r_bot_ohm == 0) return 0;
    float v = (float)pin_mv * ((float)d->r_top_ohm + (float)d->r_bot_ohm) / (float)d->r_bot_ohm * d->trim;
    if (!(v > 0.0f)) return 0;
    if (v > 1.0e9f) return 1000000000u;
    return (uint32_t)(v + 0.5f);
}

bool rail_on_step(bool was_on, const rail_cfg_t *c, uint32_t rail_mv) {
    if (rail_mv > c->on_mv) return true;
    if (rail_mv < c->off_mv) return false;
    return was_on;
}

void vbat_init(vbat_t *b) { b->init = false; b->low = false; b->below_ms = 0; }

bool vbat_step(vbat_t *b, const vbat_cfg_t *c, uint32_t pack_mv, uint32_t dt_ms) {
    if (!b->init) {
        b->init = true;
        b->low = pack_mv < c->low_mv;
        b->below_ms = 0;
        return b->low;
    }
    if (b->low) {
        if (pack_mv > c->low_mv + c->hyst_mv) { b->low = false; b->below_ms = 0; }
    } else if (pack_mv < c->low_mv) {
        if (b->below_ms < c->hold_ms) b->below_ms += dt_ms;
        if (b->below_ms >= c->hold_ms) b->low = true;
    } else {
        b->below_ms = 0;
    }
    return b->low;
}
