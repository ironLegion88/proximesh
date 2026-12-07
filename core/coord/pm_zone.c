/* pm_zone: timing defaults, configuration checks, estimate conversion and the
 * inflated occupancy predicate. See pm_zone.h. */
#include "pm_zone.h"

#include <string.h>

uint32_t pm_age_unc_ms(uint8_t hop_count) { return 10u * ((uint32_t)hop_count + 1u); }

uint32_t pm_rx_age_ms(const pm_rx_t *rx) {
    return (uint32_t)rx->age_ms + pm_age_unc_ms(rx->hop_count);
}

void pm_zone_timing_default(pm_zone_timing_t *t) {
    memset(t, 0, sizeof *t);
    t->hb_ms = 150;
    t->t_cl_ms = 600;
    t->rto_ms = 100;
    t->n_r = 3;
    t->t_occ_ms = 500;
    t->lease_ms = 8000;
    t->t_enter_ms = 3000;
    t->t_cross_max_ms = 4000;
    t->entry_margin_ms = 1000;
    t->k_confirm = 3;
    t->t_persist_ms = 300;
    t->t_grace_ms = 9000;
    t->t_ctl_ms = 500;
    t->t_req_ms = 2000;
    t->drift_ms = (t->lease_ms + 4999u) / 5000u + 10u; /* 2 x 100 ppm x D + 10 ms */
    t->t_retry_ms = 500;
    t->t_clear_ms = 3000;
    t->t_queue_ms = 1500;
}

/* ceil(sqrt(v)) for v < 2^64. */
static uint64_t isqrt_ceil(uint64_t v) {
    uint64_t lo = 0, hi = 0xFFFFFFFFull;
    while (lo < hi) { /* smallest r with r*r >= v */
        uint64_t mid = lo + (hi - lo) / 2;
        if (mid * mid >= v) hi = mid; else lo = mid + 1;
    }
    return lo;
}

static int64_t ceil_div(int64_t a, int64_t b) { return a >= 0 ? (a + b - 1) / b : a / b; }

int32_t pm_zone_delta_mm(const pm_zone_geom_t *g, const pm_mobile_cfg_t *m, uint32_t sigma_mm,
                         uint32_t age_ms) {
    int64_t d = ceil_div((int64_t)g->k_x100 * (int64_t)sigma_mm, 100) +
                ceil_div((int64_t)m->v_max_mm_s * (int64_t)age_ms, 1000) + (int64_t)g->margin_mm;
    return d > INT32_MAX ? INT32_MAX : (int32_t)d;
}

const pm_mobile_cfg_t *pm_zone_mobile(const pm_zone_geom_t *g, uint8_t id) {
    for (uint8_t i = 0; i < g->n_mobiles && i < PM_ZONE_MAX_MOBILES; i++)
        if (g->mobile[i].id == id) return &g->mobile[i];
    return NULL;
}

static int timing_check(const pm_zone_timing_t *t) {
    if (!t->hb_ms || !t->rto_ms || !t->t_occ_ms || !t->lease_ms || !t->t_ctl_ms || !t->t_req_ms ||
        !t->t_retry_ms || !t->t_clear_ms || !t->t_queue_ms || t->k_confirm < 2)
        return 0;
    if (3u * t->hb_ms > t->t_ctl_ms || 4u * t->hb_ms > t->t_cl_ms) return 0; /* >= 3 / >= 4 heartbeats */
    if ((uint64_t)t->drift_ms * 5000u < (uint64_t)t->lease_ms + 50000u) return 0; /* 2*100ppm*D + 10 */
    if ((uint64_t)t->t_enter_ms + t->t_cross_max_ms + t->entry_margin_ms > t->lease_ms) return 0;
    if ((uint64_t)t->t_grace_ms < (uint64_t)t->lease_ms + t->drift_ms + (uint64_t)t->n_r * t->rto_ms)
        return 0;
    if (t->t_grace_ms <= t->t_req_ms) return 0;
    if ((uint64_t)t->t_req_ms < ((uint64_t)t->n_r + 1u) * t->rto_ms) return 0;
    if (t->t_persist_ms / (t->k_confirm - 1u) >= t->t_occ_ms) return 0; /* K spacing fits freshness */
    if (t->t_req_ms > 0xFFFFu || t->t_enter_ms > 0xFFFFu || t->t_ctl_ms > 0xFFFFu) return 0; /* u16 fields */
    return 1;
}

int pm_zone_config_check(const pm_zone_timing_t *t, const pm_zone_geom_t *g) {
    if (!timing_check(t)) return PM_CFG_E_TIMING;
    if (g->n_mobiles == 0 || g->n_mobiles > PM_ZONE_MAX_MOBILES || g->k_x100 == 0 || g->margin_mm < 0)
        return PM_CFG_E_MOBILE;
    bool route = false, planar = false;
    for (uint8_t i = 0; i < g->n_mobiles; i++) {
        const pm_mobile_cfg_t *m = &g->mobile[i];
        if (m->id == 0 || m->id >= 240) return PM_CFG_E_MOBILE; /* 1..239 per IF-WIRE */
        for (uint8_t j = 0; j < i; j++)
            if (g->mobile[j].id == m->id) return PM_CFG_E_MOBILE;
        if (m->l_front_mm < 0 || m->l_rear_mm < 0 || m->half_width_mm < 0 || m->v_max_mm_s < 0 ||
            m->sigma_valid_mm <= 0 || m->sigma_degraded_mm < m->sigma_valid_mm)
            return PM_CFG_E_MOBILE;
        if (m->kind == PM_MOB_ROUTE_1D) route = true;
        else if (m->kind == PM_MOB_PLANAR) planar = true;
        else return PM_CFG_E_MOBILE;
    }
    if (route && g->s_entry_mm >= g->s_exit_mm) return PM_CFG_E_ZONE;
    if (planar && (g->x_min_mm >= g->x_max_mm || g->y_min_mm >= g->y_max_mm)) return PM_CFG_E_ZONE;
    for (uint8_t i = 0; i < g->n_mobiles; i++) {
        const pm_mobile_cfg_t *m = &g->mobile[i];
        if (m->kind != PM_MOB_ROUTE_1D) continue;
        int64_t need = (int64_t)m->l_front_mm +
                       pm_zone_delta_mm(g, m, (uint32_t)m->sigma_degraded_mm, t->t_occ_ms);
        if ((int64_t)g->s_entry_mm - (int64_t)g->s_stop_mm <= need) return PM_CFG_E_STOP_LINE;
    }
    return PM_CFG_OK;
}

static uint32_t sat_add(uint64_t a) { return a > 0xFFFFFFFFull ? 0xFFFFFFFFu : (uint32_t)a; }

void pm_est_from_pose_rec(pm_est_t *e, const pm_pose_rec *r, const pm_rx_t *rx) {
    memset(e, 0, sizeof *e);
    e->mode = r->mode;
    e->state = r->state;
    e->x_mm = r->x_mm;
    e->y_mm = r->y_mm;
    e->reg_version = r->frame_id;
    uint64_t var;
    if (r->mode == PM_MODE_ROUTE_1D) {
        var = r->cov_xx; /* sigma_s^2 */
    } else { /* largest eigenvalue of [[xx, xy], [xy, yy]], rounded up */
        uint64_t xx = r->cov_xx, yy = r->cov_yy;
        uint64_t half_diff = xx > yy ? (xx - yy + 1) / 2 : (yy - xx + 1) / 2;
        uint64_t xy = (uint64_t)(r->cov_xy < 0 ? -(int64_t)r->cov_xy : (int64_t)r->cov_xy);
        var = (xx + yy + 1) / 2 + isqrt_ceil(half_diff * half_diff + xy * xy);
    }
    e->sigma_mm = (uint32_t)isqrt_ceil(var);
    e->age_ms = sat_add(((uint64_t)r->age_us + 999u) / 1000u +
                        ((uint64_t)r->age_unc_10us * 10u + 999u) / 1000u + pm_rx_age_ms(rx));
}

void pm_est_from_pose_sum(pm_est_t *e, const pm_pose_sum *p, const pm_rx_t *rx,
                          const pm_mobile_cfg_t *m, uint8_t reg_version) {
    memset(e, 0, sizeof *e);
    e->mode = p->mode;
    e->state = p->state;
    e->x_mm = p->x_mm;
    e->y_mm = p->y_mm;
    e->reg_version = reg_version;
    e->sigma_mm = (uint32_t)(p->state == PM_STATE_VALID ? m->sigma_valid_mm : m->sigma_degraded_mm);
    e->age_ms = (uint32_t)p->age_ms + pm_rx_age_ms(rx);
}

static bool mode_fits(uint8_t kind, uint8_t mode) {
    if (kind == PM_MOB_ROUTE_1D) return mode == PM_MODE_ROUTE_1D;
    if (kind == PM_MOB_PLANAR)
        return mode == PM_MODE_MULTILAT_2D || mode == PM_MODE_HALFPLANE_2D || mode == PM_MODE_SURROGATE;
    return false;
}

pm_occ_t pm_zone_occupancy(const pm_zone_geom_t *g, const pm_zone_timing_t *t,
                           const pm_mobile_cfg_t *m, const pm_est_t *e, uint32_t age_ms) {
    if (!m || !e || age_ms > t->t_occ_ms) return PM_OCC_UNKNOWN;
    if (e->state != PM_STATE_VALID && e->state != PM_STATE_DEGRADED) return PM_OCC_UNKNOWN;
    if (e->reg_version != g->reg_version || !mode_fits(m->kind, e->mode)) return PM_OCC_UNKNOWN;
    int64_t d = pm_zone_delta_mm(g, m, e->sigma_mm, age_ms);
    if (m->kind == PM_MOB_ROUTE_1D) {
        int64_t lo = (int64_t)e->x_mm - m->l_rear_mm - d, hi = (int64_t)e->x_mm + m->l_front_mm + d;
        return (hi >= g->s_entry_mm && lo <= g->s_exit_mm) ? PM_OCC_INSIDE : PM_OCC_OUTSIDE;
    }
    /* No heading: the footprint lies within the disc through its farthest corner. */
    int64_t lmax = m->l_front_mm > m->l_rear_mm ? m->l_front_mm : m->l_rear_mm;
    int64_t r = (int64_t)isqrt_ceil((uint64_t)(lmax * lmax) +
                                    (uint64_t)((int64_t)m->half_width_mm * m->half_width_mm)) + d;
    int64_t x = e->x_mm, y = e->y_mm, dx = 0, dy = 0;
    if (x < g->x_min_mm) dx = g->x_min_mm - x; else if (x > g->x_max_mm) dx = x - g->x_max_mm;
    if (y < g->y_min_mm) dy = g->y_min_mm - y; else if (y > g->y_max_mm) dy = y - g->y_max_mm;
    if (dx > r || dy > r) return PM_OCC_OUTSIDE;
    return ((uint64_t)(dx * dx) + (uint64_t)(dy * dy) <= (uint64_t)(r * r)) ? PM_OCC_INSIDE
                                                                             : PM_OCC_OUTSIDE;
}
