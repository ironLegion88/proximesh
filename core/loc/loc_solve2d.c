#include "loc.h"
#include <math.h>
#include <string.h>

void loc_solve_cfg_default(loc_solve_cfg_t *c, float tag_z_m)
{
    memset(c, 0, sizeof(*c));
    c->tag_z_m = tag_z_m;
    c->sigma_r_m = 0.10f;
    c->hdop_valid = 2.0f;
    c->hdop_degraded = 5.0f;
    c->resid_valid_m = 0.20f;
    c->resid_degraded_m = 0.40f;
    c->r95_valid_m = 0.50f;
    c->r95_degraded_m = 1.00f;
    c->age_valid_ms = 250;
    c->age_lost_ms = 500;
    c->fde_z = 3.0f;
    c->max_iter = 20;
}

typedef struct {
    float x, y, rms, hdop, cxx, cxy, cyy; /* c** = (J'J)^-1 */
    float res[LOC_MAX_REFS];
    float lev[LOC_MAX_REFS];
    uint8_t iters, converged;
} sub_t;

/* Horizontal range from slant range and height difference. */
static float horiz(float r_m, float dz)
{
    float q = r_m * r_m - dz * dz;
    return q > 0.0f ? sqrtf(q) : 0.0f;
}

static int fit(const loc_anchor_t *a, const float *d, uint8_t mask, uint8_t max_iter, sub_t *o)
{
    int idx[LOC_MAX_REFS], n = 0;
    for (int i = 0; i < LOC_MAX_REFS; i++)
        if (mask & (1u << i)) idx[n++] = i;
    if (n < 3) return -1;

    /* linear initialisation: subtract the first circle equation from the others */
    const loc_anchor_t *a0 = &a[idx[0]];
    double A11 = 0, A12 = 0, A22 = 0, b1 = 0, b2 = 0;
    for (int k = 1; k < n; k++) {
        const loc_anchor_t *ak = &a[idx[k]];
        double rx = 2.0 * (ak->x - a0->x), ry = 2.0 * (ak->y - a0->y);
        double rhs = (double)d[idx[0]] * d[idx[0]] - (double)d[idx[k]] * d[idx[k]] +
                     (double)ak->x * ak->x + (double)ak->y * ak->y -
                     (double)a0->x * a0->x - (double)a0->y * a0->y;
        A11 += rx * rx; A12 += rx * ry; A22 += ry * ry;
        b1 += rx * rhs; b2 += ry * rhs;
    }
    double det = A11 * A22 - A12 * A12;
    if (!(det > 1e-9 * (A11 * A22 + 1e-30))) return -1; /* collinear */
    double x = (A22 * b1 - A12 * b2) / det, y = (A11 * b2 - A12 * b1) / det;

    double H11 = 0, H12 = 0, H22 = 0;
    o->converged = 0;
    for (o->iters = 0; o->iters < max_iter; ) {
        double g1 = 0, g2 = 0;
        H11 = H12 = H22 = 0;
        for (int k = 0; k < n; k++) {
            double dx = x - a[idx[k]].x, dy = y - a[idx[k]].y;
            double rho = sqrt(dx * dx + dy * dy);
            if (rho < 1e-6) { dx = 1e-6; rho = 1e-6; }
            double jx = dx / rho, jy = dy / rho, e = rho - d[idx[k]];
            H11 += jx * jx; H12 += jx * jy; H22 += jy * jy;
            g1 += jx * e; g2 += jy * e;
        }
        det = H11 * H22 - H12 * H12;
        if (!(det > 1e-9)) return -1;
        double sx = -(H22 * g1 - H12 * g2) / det, sy = -(H11 * g2 - H12 * g1) / det;
        x += sx; y += sy;
        o->iters++;
        if (sx * sx + sy * sy < 1e-12) { o->converged = 1; break; }
    }
    det = H11 * H22 - H12 * H12;
    double cxx = H22 / det, cxy = -H12 / det, cyy = H11 / det;
    double ss = 0;
    for (int k = 0; k < n; k++) {
        double dx = x - a[idx[k]].x, dy = y - a[idx[k]].y;
        double rho = sqrt(dx * dx + dy * dy);
        if (rho < 1e-6) rho = 1e-6;
        double jx = dx / rho, jy = dy / rho;
        o->res[idx[k]] = (float)(d[idx[k]] - rho);
        o->lev[idx[k]] = (float)(jx * jx * cxx + 2 * jx * jy * cxy + jy * jy * cyy);
        ss += (double)o->res[idx[k]] * o->res[idx[k]];
    }
    o->x = (float)x; o->y = (float)y;
    o->rms = (float)sqrt(ss / n);
    o->cxx = (float)cxx; o->cxy = (float)cxy; o->cyy = (float)cyy;
    o->hdop = (float)sqrt(cxx + cyy);
    return 0;
}

int loc_solve_2d(const loc_anchor_t anchors[LOC_MAX_REFS], const loc_snapshot_t *snap,
                 const loc_solve_cfg_t *cfg, loc_fix_t *fix)
{
    float d[LOC_MAX_REFS];
    uint8_t mask = 0;
    memset(fix, 0, sizeof(*fix));
    fix->validity = LOC_LOST;
    for (int i = 0; i < LOC_MAX_REFS; i++) {
        if (!(snap->mask & (1u << i))) continue;
        if (!anchors[i].registered) { fix->rejected_mask |= (uint8_t)(1u << i); continue; }
        d[i] = horiz((float)snap->range_mm[i] * 0.001f, anchors[i].z - cfg->tag_z_m);
        mask |= (uint8_t)(1u << i);
    }
    if (fix->rejected_mask) fix->reason_bits |= LOC_R_REGISTRATION;

    sub_t s;
    if (fit(anchors, d, mask, cfg->max_iter ? cfg->max_iter : 20, &s) != 0) {
        int n = 0;
        for (int i = 0; i < LOC_MAX_REFS; i++) n += (mask >> i) & 1;
        fix->reason_bits |= n < 3 ? LOC_R_INSUFFICIENT_RANGES : LOC_R_GEOMETRY_POOR;
        return -1;
    }

    /* fault detection: largest normalised residual, one exclusion at most */
    int n_used = 0;
    for (int i = 0; i < LOC_MAX_REFS; i++) n_used += (mask >> i) & 1;
    int excluded = 0, ambiguous = 0;
    if (cfg->fde_z > 0.0f && n_used >= 4) {
        int worst = -1; float wz = 0, wz2 = 0;
        for (int i = 0; i < LOC_MAX_REFS; i++) {
            if (!(mask & (1u << i))) continue;
            float v = 1.0f - s.lev[i];
            if (v < 0.05f) continue;
            /* signed: NLOS only lengthens a range, so only a positive residual is a bias */
            float z = s.res[i] / (cfg->sigma_r_m * sqrtf(v));
            if (z > wz) { wz2 = wz; wz = z; worst = i; }
            else if (z > wz2) wz2 = z;
        }
        /* two near-equal candidates (tag nearly collinear with two anchors): the
         * culprit cannot be told apart, so exclude nothing and flag the fix */
        if (worst >= 0 && wz > cfg->fde_z && wz2 > 0.95f * wz) { ambiguous = 1; worst = -1; }
        if (worst >= 0 && wz > cfg->fde_z) {
            sub_t t;
            uint8_t m2 = (uint8_t)(mask & ~(1u << worst));
            if (fit(anchors, d, m2, cfg->max_iter ? cfg->max_iter : 20, &t) == 0) {
                s = t; mask = m2; n_used--; excluded = 1;
                fix->rejected_mask |= (uint8_t)(1u << worst);
            }
        }
    }

    fix->x = s.x; fix->y = s.y;
    float v = cfg->sigma_r_m * cfg->sigma_r_m;
    fix->pxx = v * s.cxx; fix->pxy = v * s.cxy; fix->pyy = v * s.cyy;
    fix->hdop = s.hdop; fix->rms_m = s.rms;
    memcpy(fix->resid_m, s.res, sizeof(fix->resid_m));
    fix->used_mask = mask; fix->n_used = (uint8_t)n_used;
    fix->iterations = s.iters; fix->converged = s.converged;
    {
        float tr = fix->pxx + fix->pyy, dt = fix->pxx - fix->pyy;
        float lmax = 0.5f * (tr + sqrtf(dt * dt + 4.0f * fix->pxy * fix->pxy));
        fix->r95_m = 2.45f * sqrtf(lmax);
    }

    loc_validity_t val = LOC_VALID;
    uint16_t rb = fix->reason_bits;
#define DEMOTE(level, bit) do { rb |= (bit); if ((level) < val) val = (level); } while (0)
    if (!fix->converged) DEMOTE(LOC_LOST, LOC_R_GEOMETRY_POOR);
    if (fix->hdop > cfg->hdop_degraded) DEMOTE(LOC_LOST, LOC_R_GEOMETRY_POOR);
    else if (fix->hdop > cfg->hdop_valid) DEMOTE(LOC_DEGRADED, LOC_R_GEOMETRY_POOR);
    if (fix->rms_m > cfg->resid_degraded_m) DEMOTE(LOC_LOST, LOC_R_RESIDUAL_HIGH);
    else if (fix->rms_m > cfg->resid_valid_m) DEMOTE(LOC_DEGRADED, LOC_R_RESIDUAL_HIGH);
    if (fix->r95_m > cfg->r95_degraded_m) DEMOTE(LOC_LOST, LOC_R_COVARIANCE_HIGH);
    else if (fix->r95_m > cfg->r95_valid_m) DEMOTE(LOC_DEGRADED, LOC_R_COVARIANCE_HIGH);
    if (snap->oldest_age_ms > cfg->age_lost_ms) DEMOTE(LOC_LOST, LOC_R_STALE);
    else if (snap->oldest_age_ms > cfg->age_valid_ms) DEMOTE(LOC_DEGRADED, LOC_R_STALE);
    if (ambiguous) DEMOTE(LOC_DEGRADED, LOC_R_RESIDUAL_HIGH);
    if (excluded && n_used < 4) DEMOTE(LOC_DEGRADED, LOC_R_RESIDUAL_HIGH); /* no redundancy left */
    if (cfg->bounds_enable &&
        (fix->x < cfg->x_min - 0.5f || fix->x > cfg->x_max + 0.5f ||
         fix->y < cfg->y_min - 0.5f || fix->y > cfg->y_max + 0.5f))
        DEMOTE(LOC_LOST, LOC_R_OUT_OF_BOUNDS);
#undef DEMOTE
    fix->validity = val;
    fix->reason_bits = rb;
    return 0;
}
