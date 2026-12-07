#include "loc.h"
#include <string.h>

void loc_ingest_cfg_default(loc_ingest_cfg_t *c)
{
    c->min_mm = 50;
    c->max_mm = 50000;
    c->max_rate_mm_s = 3000.0f;
    c->min_dt_ms = 50;
    c->max_age_ms = 300;
    c->resync_after = 3;
}

void loc_ingest_init(loc_ingest_t *s) { memset(s, 0, sizeof(*s)); }

static loc_ingest_result_t reject(loc_ingest_t *s, loc_ingest_result_t r)
{
    s->count[r]++;
    return r;
}

loc_ingest_result_t loc_ingest(loc_ingest_t *s, const loc_ingest_cfg_t *c,
                               const loc_range_obs_t *o, uint32_t now_ms)
{
    uint8_t i = o->ref_id;
    if (i >= LOC_MAX_REFS) return reject(s, LOC_ING_REJ_MALFORMED);
    if (!o->status_ok) return reject(s, LOC_ING_REJ_STATUS);
    if (o->range_mm < c->min_mm || o->range_mm > c->max_mm)
        return reject(s, LOC_ING_REJ_IMPLAUSIBLE);
    if ((int32_t)(now_ms - o->t_acq_ms) > (int32_t)c->max_age_ms)
        return reject(s, LOC_ING_REJ_STALE);
    if (s->has_last[i]) {
        int32_t dt = (int32_t)(o->t_acq_ms - s->last_t_ms[i]);
        if (dt <= 0) return reject(s, LOC_ING_REJ_DUP);
        uint32_t dt_eff = (uint32_t)dt < c->min_dt_ms ? c->min_dt_ms : (uint32_t)dt;
        float dr = (float)o->range_mm - (float)s->last_mm[i];
        if (dr < 0) dr = -dr;
        if (dr > c->max_rate_mm_s * (float)dt_eff / 1000.0f) {
            if (++s->rate_streak[i] < c->resync_after)
                return reject(s, LOC_ING_REJ_RATE);
            /* persistent jump: the old reference value is the outlier; resync */
        }
    }
    s->rate_streak[i] = 0;
    s->has_last[i] = 1;
    s->last_mm[i] = o->range_mm;
    s->last_t_ms[i] = o->t_acq_ms;
    s->count[LOC_ING_ACCEPTED]++;
    return LOC_ING_ACCEPTED;
}

void loc_ingest_snapshot(const loc_ingest_t *s, uint32_t now_ms, uint32_t max_age_ms,
                         loc_snapshot_t *out)
{
    uint32_t oldest = 0, newest = 0;
    int any = 0;
    memset(out, 0, sizeof(*out));
    for (uint8_t i = 0; i < LOC_MAX_REFS; i++) {
        if (!s->has_last[i]) continue;
        uint32_t age = (uint32_t)(now_ms - s->last_t_ms[i]);
        if ((int32_t)age > (int32_t)max_age_ms) continue;
        out->mask |= (uint8_t)(1u << i);
        out->range_mm[i] = s->last_mm[i];
        if (!any || age > oldest) oldest = age;
        if (!any || age < newest) newest = age;
        any = 1;
    }
    out->oldest_age_ms = oldest;
    out->age_spread_ms = oldest - newest;
}
