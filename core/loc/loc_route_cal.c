/* ROUTE_1D reference calibration. See loc.h. */
#include "loc.h"
#include <math.h>
#include <string.h>

void loc_rcal_cfg_default(loc_rcal_cfg_t *c, float anchor_z, float tag_z)
{
    memset(c, 0, sizeof(*c));
    c->anchor_z = anchor_z;
    c->tag_z = tag_z;
    c->sigma_r_m = 0.10f;
    c->sigma_bias_m = 0.30f;
    c->min_span_m = 1.0f;
    c->max_rms_m = 0.15f;
    c->valid_drds = 0.9f;
    c->min_obs = 20;
}

const char *loc_rcal_status_name(loc_rcal_status_t s)
{
    switch (s) {
    case LOC_RCAL_OK: return "OK";
    case LOC_RCAL_TOO_FEW: return "TOO_FEW";
    case LOC_RCAL_SPAN: return "SPAN";
    case LOC_RCAL_NO_CONVERGE: return "NO_CONVERGE";
    case LOC_RCAL_RESIDUAL: return "RESIDUAL";
    }
    return "?";
}

typedef struct {
    const loc_route_t *r;
    const loc_rcal_obs_t *obs;
    uint16_t n;
    const loc_rcal_cfg_t *cfg;
    /* inlier gate: |residual under gate_p| <= gate (gate <= 0: everything inside the route) */
    double gate_p[3];
    double gate;
} fit_ctx;

/* On the route, with 1 mm of slack for accumulated float error at the ends (the model clamps). */
static int inside(const fit_ctx *c, uint16_t i)
{
    float s = c->obs[i].s_m;
    return s >= -1e-3f && s <= loc_route_length(c->r) + 1e-3f && isfinite(c->obs[i].range_m);
}

/* Residual of sample i under p = (x, y, b); optional gradient of the model wrt p. */
static double resid(const fit_ctx *c, const double *p, uint16_t i, double *g)
{
    float px, py;
    loc_route_xy(c->r, c->obs[i].s_m, &px, &py);
    double dx = p[0] - px, dy = p[1] - py, dz = (double)c->cfg->anchor_z - c->cfg->tag_z;
    double h = sqrt(dx * dx + dy * dy + dz * dz);
    if (g) {
        g[0] = h > 1e-9 ? dx / h : 0.0;
        g[1] = h > 1e-9 ? dy / h : 0.0;
        g[2] = 1.0;
    }
    return h + p[2] - c->obs[i].range_m;
}

static int used(const fit_ctx *c, uint16_t i)
{
    if (!inside(c, i)) return 0;
    if (c->gate <= 0.0) return 1;
    return fabs(resid(c, c->gate_p, i, NULL)) <= c->gate;
}

/* Cost (with the bias prior), normal matrix A = J'WJ + prior, gradient v = J'We + prior. */
static double accumulate(const fit_ctx *c, const double *p, double A[3][3], double v[3], uint16_t *n_used,
                         double *sse)
{
    double w = 1.0 / ((double)c->cfg->sigma_r_m * c->cfg->sigma_r_m);
    double wb = 1.0 / ((double)c->cfg->sigma_bias_m * c->cfg->sigma_bias_m);
    if (A) memset(A, 0, sizeof(double) * 9);
    if (v) memset(v, 0, sizeof(double) * 3);
    double e2 = 0.0;
    uint16_t k = 0;
    for (uint16_t i = 0; i < c->n; i++) {
        if (!used(c, i)) continue;
        double g[3], e = resid(c, p, i, g);
        e2 += e * e;
        k++;
        if (A)
            for (int a = 0; a < 3; a++) {
                v[a] += w * g[a] * e;
                for (int b = 0; b < 3; b++) A[a][b] += w * g[a] * g[b];
            }
    }
    if (A) {
        A[2][2] += wb;
        v[2] += wb * p[2];
    }
    if (n_used) *n_used = k;
    if (sse) *sse = e2;
    return w * e2 + wb * p[2] * p[2];
}

/* Solves M x = y for 3x3 M by Gaussian elimination with partial pivoting. */
static int solve3(double M[3][3], double y[3], double x[3])
{
    double a[3][4];
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) a[i][j] = M[i][j];
        a[i][3] = y[i];
    }
    for (int col = 0; col < 3; col++) {
        int piv = col;
        for (int r = col + 1; r < 3; r++)
            if (fabs(a[r][col]) > fabs(a[piv][col])) piv = r;
        if (fabs(a[piv][col]) < 1e-15) return -1;
        if (piv != col)
            for (int j = 0; j < 4; j++) { double t = a[col][j]; a[col][j] = a[piv][j]; a[piv][j] = t; }
        for (int r = 0; r < 3; r++) {
            if (r == col) continue;
            double f = a[r][col] / a[col][col];
            for (int j = col; j < 4; j++) a[r][j] -= f * a[col][j];
        }
    }
    for (int i = 0; i < 3; i++) x[i] = a[i][3] / a[i][i];
    return 0;
}

/* Cost of q over every stride-th used sample, with the best b for (x, y) in closed form. */
static double grid_cost(const fit_ctx *c, double q[3], uint16_t stride)
{
    double w = 1.0 / ((double)c->cfg->sigma_r_m * c->cfg->sigma_r_m);
    double wb = 1.0 / ((double)c->cfg->sigma_bias_m * c->cfg->sigma_bias_m);
    double sum = 0.0, sum2 = 0.0;
    uint16_t k = 0, j = 0;
    q[2] = 0.0;
    for (uint16_t i = 0; i < c->n; i++) {
        if (!used(c, i) || (j++ % stride)) continue;
        double d = -resid(c, q, i, NULL); /* range - h */
        sum += d;
        sum2 += d * d;
        k++;
    }
    if (!k) return INFINITY;
    q[2] = w * sum / (w * k + wb);
    /* sum (d - b)^2 = sum2 - 2 b sum + k b^2 */
    return w * (sum2 - 2.0 * q[2] * sum + k * q[2] * q[2]) + wb * q[2] * q[2];
}

/* Grid start: x and y over the route's bounding box +-3 m every 0.5 m, on at most ~64 samples
 * (the run on the car stays well under a second), best b in closed form. */
static void grid_start(const fit_ctx *c, uint16_t n_inside, double p[3])
{
    uint16_t stride = n_inside > 64 ? (uint16_t)(n_inside / 64) : 1;
    float xmin = 1e9f, xmax = -1e9f, ymin = 1e9f, ymax = -1e9f;
    for (uint8_t i = 0; i < c->r->n; i++) {
        if (c->r->p[i].x < xmin) xmin = c->r->p[i].x;
        if (c->r->p[i].x > xmax) xmax = c->r->p[i].x;
        if (c->r->p[i].y < ymin) ymin = c->r->p[i].y;
        if (c->r->p[i].y > ymax) ymax = c->r->p[i].y;
    }
    double best = INFINITY;
    for (double x = xmin - 3.0; x <= xmax + 3.0 + 1e-9; x += 0.5)
        for (double y = ymin - 3.0; y <= ymax + 3.0 + 1e-9; y += 0.5) {
            double q[3] = {x, y, 0.0};
            double cost = grid_cost(c, q, stride);
            if (cost < best) {
                best = cost;
                memcpy(p, q, sizeof q);
            }
        }
}

static int lm(const fit_ctx *c, double p[3], uint8_t *iters)
{
    double lambda = 1e-3;
    double A[3][3], v[3];
    double cost = accumulate(c, p, A, v, NULL, NULL);
    for (int it = 0; it < LOC_RCAL_MAX_ITER; it++) {
        *iters = (uint8_t)(it + 1);
        double M[3][3], y[3], d[3];
        for (int a = 0; a < 3; a++) {
            for (int b = 0; b < 3; b++) M[a][b] = A[a][b];
            M[a][a] += lambda * A[a][a] + 1e-9;
            y[a] = -v[a];
        }
        if (solve3(M, y, d) != 0) return -1;
        double q[3] = {p[0] + d[0], p[1] + d[1], p[2] + d[2]};
        double A2[3][3], v2[3];
        double cost2 = accumulate(c, q, A2, v2, NULL, NULL);
        if (cost2 <= cost) {
            memcpy(p, q, sizeof q);
            memcpy(A, A2, sizeof A2);
            memcpy(v, v2, sizeof v2);
            double rel = (cost - cost2) / (cost > 1e-12 ? cost : 1e-12);
            cost = cost2;
            lambda = lambda * 0.3 > 1e-9 ? lambda * 0.3 : 1e-9;
            if (fabs(d[0]) + fabs(d[1]) + fabs(d[2]) < 1e-6 || rel < 1e-10) return 0;
        } else {
            lambda *= 10.0;
            if (lambda > 1e9) return 0; /* no further descent: at a minimum to working precision */
        }
    }
    return 0; /* iteration cap: keep the best point found */
}

loc_rcal_status_t loc_route_cal_fit(const loc_route_t *route, const loc_rcal_obs_t *obs, uint16_t n,
                                    const loc_rcal_cfg_t *cfg, loc_rcal_result_t *out)
{
    memset(out, 0, sizeof(*out));
    fit_ctx c = {route, obs, n, cfg, {0, 0, 0}, 0.0};
    float smin = 1e9f, smax = -1e9f;
    uint16_t k = 0;
    for (uint16_t i = 0; i < n; i++) {
        if (!inside(&c, i)) { out->n_outside++; continue; }
        k++;
        if (obs[i].s_m < smin) smin = obs[i].s_m;
        if (obs[i].s_m > smax) smax = obs[i].s_m;
    }
    out->n_used = k;
    if (k < cfg->min_obs || k < 4) return out->status = LOC_RCAL_TOO_FEW;
    if (smax - smin < cfg->min_span_m) return out->status = LOC_RCAL_SPAN;

    double p[3] = {0, 0, 0};
    uint8_t it = 0, total_it = 0;
    grid_start(&c, k, p);
    if (lm(&c, p, &it) != 0) return out->status = LOC_RCAL_NO_CONVERGE;
    total_it = it;
    /* robust passes: gate at 3 RMS of the current inliers (at least 0.15 m) around the current
     * fit and refit, until the inlier set stops changing; outliers inflate the first RMS, so
     * one pass is not enough */
    double sse;
    uint16_t n_in, n_prev = k;
    for (int pass = 0; pass < 5; pass++) {
        accumulate(&c, p, NULL, NULL, &n_in, &sse);
        double rms = sqrt(sse / (n_in > 3 ? n_in - 3 : 1));
        memcpy(c.gate_p, p, sizeof p);
        c.gate = 3.0 * rms > 0.15 ? 3.0 * rms : 0.15;
        accumulate(&c, p, NULL, NULL, &n_in, NULL);
        if (pass > 0 && n_in == n_prev) break;
        n_prev = n_in;
        if (n_in < 4 || lm(&c, p, &it) != 0) return out->status = LOC_RCAL_NO_CONVERGE;
        total_it = (uint8_t)(total_it + it > 255 ? 255 : total_it + it);
    }

    double A[3][3], v[3];
    uint16_t n2;
    accumulate(&c, p, A, v, &n2, &sse);
    out->anchor.x = (float)p[0];
    out->anchor.y = (float)p[1];
    out->anchor.z = cfg->anchor_z;
    out->bias_m = (float)p[2];
    out->n_used = n2;
    out->n_rejected = (uint16_t)(k - n2);
    out->iterations = total_it;
    out->rms_m = (float)sqrt(sse / (n2 > 3 ? n2 - 3 : 1));
    if (n2 < cfg->min_obs) return out->status = LOC_RCAL_TOO_FEW;

    /* spread: inverse of the information matrix, rescaled from sigma_r to the residual RMS */
    double floor_r = cfg->sigma_r_m / 5.0, sr = out->rms_m > floor_r ? out->rms_m : floor_r;
    double scale = (sr * sr) / ((double)cfg->sigma_r_m * cfg->sigma_r_m);
    if (A[1][1] > 1e-12 * (A[0][0] + A[2][2])) {
        double Ainv[3][3];
        for (int col = 0; col < 3; col++) {
            double e[3] = {0, 0, 0}, x[3];
            e[col] = 1.0;
            double M[3][3];
            memcpy(M, A, sizeof M);
            if (solve3(M, e, x) != 0) { x[0] = x[1] = x[2] = INFINITY; }
            for (int r = 0; r < 3; r++) Ainv[r][col] = x[r];
        }
        out->sd_x_m = (float)sqrt(fabs(Ainv[0][0] * scale));
        out->sd_y_m = (float)sqrt(fabs(Ainv[1][1] * scale));
        out->sd_b_m = (float)sqrt(fabs(Ainv[2][2] * scale));
    } else { /* fitted exactly on the lane line: the offset carries no information; (x, b) alone */
        double det = A[0][0] * A[2][2] - A[0][2] * A[2][0];
        out->sd_x_m = det > 0.0 ? (float)sqrt(A[2][2] / det * scale) : INFINITY;
        out->sd_b_m = det > 0.0 ? (float)sqrt(A[0][0] / det * scale) : INFINITY;
        out->sd_y_m = -1.0f;
    }

    /* geometry report along the route with the fitted reference */
    float len = loc_route_length(route), mind = INFINITY;
    int total = 0, good = 0;
    for (float s = 0.0f; s <= len + 1e-4f; s += 0.05f) {
        float d;
        loc_route_range_model(route, &out->anchor, cfg->tag_z, s, &d);
        d = fabsf(d);
        if (d < mind) mind = d;
        total++;
        if (d >= cfg->valid_drds) good++;
    }
    out->min_drds = mind;
    out->valid_frac = total ? (float)good / (float)total : 0.0f;
    out->status = out->rms_m > cfg->max_rms_m ? LOC_RCAL_RESIDUAL : LOC_RCAL_OK;
    return out->status;
}
