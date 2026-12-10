/* pm_stop: COMMAND STOP receiver. See pm_stop.h. */
#include "pm_stop.h"

#include <string.h>

void pm_stop_rx_init(pm_stop_rx_t *s, uint8_t self_id, uint8_t alt_id) {
    memset(s, 0, sizeof *s);
    s->self_id = self_id;
    s->alt_id = alt_id;
}

static bool for_me(const pm_stop_rx_t *s, uint8_t target) {
    return target == PM_CMD_TARGET_ALL || target == s->self_id || (s->alt_id != 0 && target == s->alt_id);
}

int pm_stop_rx_frame(pm_stop_rx_t *s, uint32_t now_ms, const pm_header *h, const uint8_t *payload,
                     size_t len, pm_stop_t *out) {
    pm_command c;
    if (h->type != PM_T_COMMAND) return PM_STOP_NONE;
    if (pm_command_decode(payload, len, &c) != PM_OK || c.opcode != PM_OP_STOP || !for_me(s, c.target)) {
        s->n_other++;
        return PM_STOP_NONE;
    }
    memset(out, 0, sizeof *out);
    out->origin = h->origin;
    out->epoch = h->origin_epoch;
    out->command_id = c.command_id;
    out->target = c.target;
    out->reason = c.args_len ? c.args[0] : 0;
    out->hop_count = h->hop_count;
    out->age_ms = h->age_ms;

    int slot = -1, oldest = 0;
    for (int i = 0; i < PM_STOP_SEEN; i++) {
        pm_stop_seen_t *e = &s->seen[i];
        if (e->used && now_ms - e->t_ms >= PM_STOP_MEMORY_MS) e->used = false; /* forgotten */
        if (e->used && e->origin == out->origin && e->epoch == out->epoch && e->command_id == out->command_id) {
            s->n_repeat++;
            return PM_STOP_REPEAT;
        }
        if (!e->used) {
            if (slot < 0) slot = i;
        } else if (now_ms - e->t_ms > now_ms - s->seen[oldest].t_ms || !s->seen[oldest].used) {
            oldest = i;
        }
    }
    if (slot < 0) slot = oldest;
    pm_stop_seen_t *e = &s->seen[slot];
    e->used = true;
    e->origin = out->origin;
    e->epoch = out->epoch;
    e->command_id = out->command_id;
    e->t_ms = now_ms;
    s->n_new++;
    return PM_STOP_NEW;
}

const char *pm_stop_reason_name(uint8_t reason) {
    switch (reason) {
    case PM_STOP_EMERGENCY_BUTTON: return "EMERGENCY_BUTTON";
    case PM_STOP_OPERATOR: return "OPERATOR";
    default: return "?";
    }
}
