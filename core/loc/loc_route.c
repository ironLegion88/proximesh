#include "loc.h"
#include <math.h>
#include <string.h>

int loc_route_init(loc_route_t *r, const loc_pt_t *pts, uint8_t n)
{
    if (n < 2 || n > LOC_MAX_ROUTE_PTS) return -1;
    memset(r, 0, sizeof(*r));
    r->n = n;
    for (uint8_t i = 0; i < n; i++) {
        r->p[i] = pts[i];
        if (i) {
            float dx = pts[i].x - pts[i - 1].x, dy = pts[i].y - pts[i - 1].y;
            float l = sqrtf(dx * dx + dy * dy);
            if (l < 1e-4f) return -1;
            r->cum[i] = r->cum[i - 1] + l;
        }
    }
    return 0;
}

float loc_route_length(const loc_route_t *r) { return r->cum[r->n - 1]; }

static uint8_t seg_of(const loc_route_t *r, float s)
{
    uint8_t k = 0;
    while (k + 2 < r->n && s > r->cum[k + 1]) k++;
    return k;
}

static void seg_geom(const loc_route_t *r, uint8_t k, float *tx, float *ty, float *len)
{
    *len = r->cum[k + 1] - r->cum[k];
    *tx = (r->p[k + 1].x - r->p[k].x) / *len;
    *ty = (r->p[k + 1].y - r->p[k].y) / *len;
}

void loc_route_xy(const loc_route_t *r, float s, float *x, float *y)
{
    if (s < 0) s = 0;
    if (s > loc_route_length(r)) s = loc_route_length(r);
    uint8_t k = seg_of(r, s);
    float tx, ty, l;
    seg_geom(r, k, &tx, &ty, &l);
    *x = r->p[k].x + tx * (s - r->cum[k]);
    *y = r->p[k].y + ty * (s - r->cum[k]);
}

float loc_route_range_model(const loc_route_t *r, const loc_pt3_t *a, float tag_z, float s,
                            float *drds)
{
    float x, y, tx, ty, l, dz = a->z - tag_z;
    if (s < 0) s = 0;
    if (s > loc_route_length(r)) s = loc_route_length(r);
    uint8_t k = seg_of(r, s);
    seg_geom(r, k, &tx, &ty, &l);
    loc_route_xy(r, s, &x, &y);
    float dx = x - a->x, dy = y - a->y;
    float h = sqrtf(dx * dx + dy * dy + dz * dz);
    if (drds) *drds = h > 1e-6f ? (dx * tx + dy * ty) / h : 0.0f;
    return h;
}

uint8_t loc_route_candidates(const loc_route_t *r, const loc_pt3_t *a, float tag_z, float range_m,
                             float out[LOC_MAX_CANDIDATES])
{
    float dz = a->z - tag_z, q = range_m * range_m - dz * dz;
    float d = q > 0 ? sqrtf(q) : 0.0f;
    const float tol = 0.10f;
    uint8_t n = 0;
    float tmp[LOC_MAX_CANDIDATES + 2];
    for (uint8_t k = 0; k + 1 < r->n; k++) {
        float tx, ty, l;
        seg_geom(r, k, &tx, &ty, &l);
        float wx = r->p[k].x - a->x, wy = r->p[k].y - a->y;
        float b = wx * tx + wy * ty, c = wx * wx + wy * wy - d * d;
        float disc = b * b - c;
        float u[2]; int nu = 0;
        if (disc >= 0) {
            float sq = sqrtf(disc);
            u[nu++] = -b - sq;
            if (sq > 1e-4f) u[nu++] = -b + sq;
        } else {
            /* near-tangent: use the closest approach if within tolerance of d */
            float ustar = -b;
            float pq = wx * wx + wy * wy - b * b;
            float perp = sqrtf(pq > 0 ? pq : 0.0f);
            if (perp - d < tol && perp - d > -tol) u[nu++] = ustar;
        }
        for (int i = 0; i < nu; i++) {
            if (u[i] < -tol || u[i] > l + tol) continue;
            float uc = u[i] < 0 ? 0 : (u[i] > l ? l : u[i]);
            if (n < LOC_MAX_CANDIDATES) tmp[n++] = r->cum[k] + uc;
        }
    }
    /* sort ascending, merge duplicates at segment joints */
    for (uint8_t i = 1; i < n; i++) {
        float v = tmp[i]; int j = i - 1;
        while (j >= 0 && tmp[j] > v) { tmp[j + 1] = tmp[j]; j--; }
        tmp[j + 1] = v;
    }
    uint8_t m = 0;
    for (uint8_t i = 0; i < n; i++)
        if (m == 0 || tmp[i] - out[m - 1] > 0.02f) out[m++] = tmp[i];
    return m;
}

int loc_route_check_monotonic(const loc_route_t *r, const loc_pt3_t *a, float tag_z, float step,
                              float min_required, float *min_abs)
{
    float L = loc_route_length(r), mn = 1e9f;
    if (step <= 0) step = 0.05f;
    for (float s = 0; s <= L + 1e-4f; s += step) {
        float g;
        loc_route_range_model(r, a, tag_z, s, &g);
        if (fabsf(g) < mn) mn = fabsf(g);
    }
    if (min_abs) *min_abs = mn;
    return mn >= min_required;
}

/* ------------------------------------------------------------ estimator */

void loc_route1d_cfg_default(loc_route1d_cfg_t *c)
{
    c->sigma_r_m = 0.10f;
    c->odo_var_per_m = 0.0025f;
    c->nis_gate = 9.0f;
    c->min_drds = 0.2f;
    c->valid_drds = 0.9f;
    c->t_fresh_range_ms = 300;
    c->t_odo_only_ms = 1000;
    c->two_sigma_valid_m = 0.30f;
    c->two_sigma_degraded_m = 0.60f;
    c->ambiguity_sep_m = 0.10f;
    c->promote_n = 3;
    c->diverge_n = 6;
}

void loc_route1d_init(loc_route1d_t *e, const loc_route_t *route, const loc_pt3_t *anchor,
                      float tag_z, const loc_route1d_cfg_t *cfg)
{
    memset(e, 0, sizeof(*e));
    e->route = route; e->anchor = *anchor; e->tag_z = tag_z; e->cfg = *cfg;
    e->lane_monotonic = (uint8_t)loc_route_check_monotonic(route, anchor, tag_z, 0.05f,
                                                           cfg->valid_drds, 0);
}

static void reset_quality(loc_route1d_t *e)
{
    e->qualifying = 0; e->gated_streak = 0; e->recent_gated = 0; e->valid_latched = 0;
    e->ambiguous = 0;
}

void loc_route1d_set_start(loc_route1d_t *e, float s, float sigma, uint32_t now)
{
    e->s_m = s; e->var_s = sigma * sigma; e->init = 1;
    e->last_range_ms = now; e->last_odo_ms = now;
    reset_quality(e);
}

void loc_route1d_odometry(loc_route1d_t *e, float ds, uint32_t now)
{
    e->last_odo_ms = now;
    if (!e->init) return;
    e->s_m += ds;
    float L = loc_route_length(e->route);
    if (e->s_m < 0) e->s_m = 0;
    if (e->s_m > L) e->s_m = L;
    e->var_s += e->cfg.odo_var_per_m * fabsf(ds);
}

loc_route1d_update_t loc_route1d_range(loc_route1d_t *e, float range_m, uint32_t now)
{
    float cand[LOC_MAX_CANDIDATES];
    uint8_t n = loc_route_candidates(e->route, &e->anchor, e->tag_z, range_m, cand);
    if (n == 0) return LOC_UPD_NO_SOLUTION;
    float sr2 = e->cfg.sigma_r_m * e->cfg.sigma_r_m;

    if (!e->init) {
        if (n > 1) { e->ambiguous = 1; return LOC_UPD_AMBIGUOUS_INIT; }
        float g;
        loc_route_range_model(e->route, &e->anchor, e->tag_z, cand[0], &g);
        if (fabsf(g) < e->cfg.min_drds) return LOC_UPD_ILL_CONDITIONED;
        e->s_m = cand[0]; e->var_s = sr2 / (g * g); e->init = 1;
        e->last_range_ms = now; reset_quality(e);
        e->n_applied++;
        return LOC_UPD_APPLIED;
    }

    int best = -1, in_gate = 0;
    float best_nis = 1e30f, best_r = 0;
    for (uint8_t i = 0; i < n; i++) {
        float g;
        loc_route_range_model(e->route, &e->anchor, e->tag_z, cand[i], &g);
        if (fabsf(g) < e->cfg.min_drds) continue;
        float R = sr2 / (g * g), nu = cand[i] - e->s_m;
        float nis = nu * nu / (e->var_s + R);
        if (nis <= e->cfg.nis_gate) in_gate++;
        if (nis < best_nis) { best_nis = nis; best = i; best_r = R; }
    }
    e->last_ill_cond = 0;
    if (best < 0) { e->last_ill_cond = 1; return LOC_UPD_ILL_CONDITIONED; }
    e->last_nis = best_nis;
    e->recent_gated = (uint8_t)((e->recent_gated << 1) & 7u);
    if (best_nis > e->cfg.nis_gate) {
        e->recent_gated |= 1u;
        e->gated_streak++; e->n_gated++;
        e->qualifying = 0; e->valid_latched = 0;
        if (e->gated_streak >= e->cfg.diverge_n) { e->init = 0; reset_quality(e); }
        return LOC_UPD_GATED;
    }
    float K = e->var_s / (e->var_s + best_r);
    e->s_m += K * (cand[best] - e->s_m);
    e->var_s *= (1.0f - K);
    e->gated_streak = 0;
    e->ambiguous = in_gate > 1;
    e->last_range_ms = now;
    e->n_applied++;
    {
        float g; loc_route_range_model(e->route, &e->anchor, e->tag_z, e->s_m, &g);
        int ok = !e->ambiguous && e->lane_monotonic && fabsf(g) >= e->cfg.valid_drds &&
                 2.0f * sqrtf(e->var_s) <= e->cfg.two_sigma_valid_m;
        if (ok) { if (e->qualifying < 255) e->qualifying++; } else { e->qualifying = 0; e->valid_latched = 0; }
        if (e->qualifying >= e->cfg.promote_n) e->valid_latched = 1;
    }
    return LOC_UPD_APPLIED;
}

void loc_route1d_estimate(const loc_route1d_t *e, uint32_t now, loc_route1d_est_t *o)
{
    memset(o, 0, sizeof(*o));
    o->last_nis = e->last_nis;
    if (!e->init) {
        o->validity = LOC_LOST;
        o->reason_bits = LOC_R_INIT | (e->ambiguous ? LOC_R_AMBIGUOUS : 0);
        if (e->gated_streak == 0 && e->n_gated >= e->cfg.diverge_n && e->n_applied)
            o->reason_bits |= LOC_R_FILTER_DIVERGED;
        return;
    }
    o->s_m = e->s_m; o->sigma_s_m = sqrtf(e->var_s);
    loc_route_xy(e->route, e->s_m, &o->x_m, &o->y_m);

    loc_validity_t v = LOC_VALID;
    uint16_t rb = 0;
    uint32_t age = now - e->last_range_ms;
    float two = 2.0f * o->sigma_s_m;
    if (age > e->cfg.t_odo_only_ms) { v = LOC_LOST; rb |= LOC_R_STALE; }
    else if (age > e->cfg.t_fresh_range_ms) { v = LOC_DEGRADED; rb |= LOC_R_STALE; }
    if (two > e->cfg.two_sigma_degraded_m) { v = LOC_LOST; rb |= LOC_R_COVARIANCE_HIGH; }
    else if (two > e->cfg.two_sigma_valid_m) { if (v > LOC_DEGRADED) v = LOC_DEGRADED; rb |= LOC_R_COVARIANCE_HIGH; }
    if (!e->lane_monotonic) { if (v > LOC_DEGRADED) v = LOC_DEGRADED; rb |= LOC_R_GEOMETRY_POOR; }
    else {
        float g; loc_route_range_model(e->route, &e->anchor, e->tag_z, e->s_m, &g);
        if (fabsf(g) < e->cfg.valid_drds) { if (v > LOC_DEGRADED) v = LOC_DEGRADED; rb |= LOC_R_GEOMETRY_POOR; }
    }
    if (e->ambiguous) { if (v > LOC_DEGRADED) v = LOC_DEGRADED; rb |= LOC_R_AMBIGUOUS; }
    if (e->recent_gated) { if (v > LOC_DEGRADED) v = LOC_DEGRADED; rb |= LOC_R_FILTER_DIVERGED; }
    if (v == LOC_VALID && !e->valid_latched) { v = LOC_DEGRADED; rb |= LOC_R_INIT; }
    o->validity = v; o->reason_bits = rb;
}
