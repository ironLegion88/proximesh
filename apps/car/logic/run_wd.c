#include "run_wd.h"

void run_wd_init(run_wd_t *w) { w->expiry_us = 0; w->armed = false; }

bool run_wd_feed(run_wd_t *w, int64_t now_us, uint32_t t_ctl_ms, uint32_t wire_age_ms, uint32_t u_ms) {
    uint64_t used = (uint64_t)wire_age_ms + u_ms;
    if (used >= t_ctl_ms) { run_wd_expire(w); return false; }
    int64_t e = now_us + (int64_t)(t_ctl_ms - used) * 1000;
    /* a re-delivered older heartbeat must not extend a newer expiry */
    if (!w->armed || e > w->expiry_us) w->expiry_us = e;
    w->armed = true;
    return true;
}

void run_wd_expire(run_wd_t *w) { w->armed = false; w->expiry_us = 0; }

bool run_wd_valid(const run_wd_t *w, int64_t now_us) { return w->armed && now_us < w->expiry_us; }
