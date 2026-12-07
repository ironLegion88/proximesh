/* Host tests for core/loc. All data here is SIMULATED. */
#include "loc.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int g_checks, g_fail;
#define CHECK(c) do { g_checks++; if (!(c)) { g_fail++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)
#define NEAR(a, b, tol) CHECK(fabs((double)(a) - (double)(b)) <= (tol))

/* deterministic noise: LCG + Box-Muller */
static uint32_t g_rng = 12345u;
static double urand(void)
{
    g_rng = g_rng * 1664525u + 1013904223u;
    return ((g_rng >> 8) + 0.5) / 16777216.0;
}
static double grand(void)
{
    return sqrt(-2.0 * log(urand())) * cos(6.283185307179586 * urand());
}

/* ---------------------------------------------------------------- ingest */
static loc_range_obs_t obs(uint8_t ref, uint32_t mm, uint32_t t)
{
    loc_range_obs_t o = { ref, 1, mm, t };
    return o;
}

static void test_ingest(void)
{
    loc_ingest_t s; loc_ingest_cfg_t c;
    loc_ingest_cfg_default(&c);
    loc_ingest_init(&s);
    loc_range_obs_t o;

    o = obs(0, 2000, 1000); CHECK(loc_ingest(&s, &c, &o, 1000) == LOC_ING_ACCEPTED);
    o = obs(LOC_MAX_REFS, 2000, 1100); CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_REJ_MALFORMED);
    o = obs(1, 2000, 1100); o.status_ok = 0; CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_REJ_STATUS);
    o = obs(1, 10, 1100); CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_REJ_IMPLAUSIBLE);
    o = obs(1, 60000, 1100); CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_REJ_IMPLAUSIBLE);
    o = obs(1, 50, 1100); CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_ACCEPTED); /* bound inclusive */
    o = obs(0, 2000, 1000); CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_REJ_DUP);
    o = obs(0, 2000, 900); CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_REJ_DUP);
    o = obs(2, 2000, 500); CHECK(loc_ingest(&s, &c, &o, 1100) == LOC_ING_REJ_STALE);
    /* rate: 2000 -> 3000 mm in 200 ms = 5000 mm/s > 3000 */
    o = obs(0, 3000, 1200); CHECK(loc_ingest(&s, &c, &o, 1200) == LOC_ING_REJ_RATE);
    o = obs(0, 2100, 1200); CHECK(loc_ingest(&s, &c, &o, 1200) == LOC_ING_ACCEPTED);
    /* persistent jump resyncs after 3 rate rejects */
    o = obs(0, 4000, 1400); CHECK(loc_ingest(&s, &c, &o, 1400) == LOC_ING_REJ_RATE);
    o = obs(0, 4010, 1600); CHECK(loc_ingest(&s, &c, &o, 1600) == LOC_ING_REJ_RATE);
    o = obs(0, 4020, 1800); CHECK(loc_ingest(&s, &c, &o, 1800) == LOC_ING_ACCEPTED);
    /* counters */
    CHECK(s.count[LOC_ING_REJ_MALFORMED] == 1);
    CHECK(s.count[LOC_ING_REJ_STATUS] == 1);
    CHECK(s.count[LOC_ING_REJ_IMPLAUSIBLE] == 2);
    CHECK(s.count[LOC_ING_REJ_DUP] == 2);
    CHECK(s.count[LOC_ING_REJ_STALE] == 1);
    CHECK(s.count[LOC_ING_REJ_RATE] == 3);
    CHECK(s.count[LOC_ING_ACCEPTED] == 4);

    /* snapshot honours freshness */
    loc_snapshot_t sn;
    loc_ingest_snapshot(&s, 1800, 300, &sn);
    CHECK(sn.mask == 0x01); /* ref 0 at 1800; ref 1 at 1100 is 700 ms old -> excluded */
    o = obs(1, 100, 1750); CHECK(loc_ingest(&s, &c, &o, 1800) == LOC_ING_ACCEPTED);
    loc_ingest_snapshot(&s, 1800, 300, &sn);
    CHECK(sn.mask == 0x03);
    CHECK(sn.oldest_age_ms == 50 && sn.age_spread_ms == 50);

    /* malformed fuzz: random bytes as observations never crash or accept junk silently */
    loc_ingest_init(&s);
    for (int i = 0; i < 5000; i++) {
        loc_range_obs_t f = { (uint8_t)(urand() * 256), (uint8_t)(urand() * 3),
                              (uint32_t)(urand() * 4e9), (uint32_t)(urand() * 4e9) };
        (void)loc_ingest(&s, &c, &f, (uint32_t)(urand() * 4e9));
    }
    uint32_t tot = 0;
    for (int i = 0; i < LOC_ING_RESULT_COUNT; i++) tot += s.count[i];
    CHECK(tot == 5000);
}

/* -------------------------------------------------------------- solver */
static void layout(loc_anchor_t a[LOC_MAX_REFS], int four, float z)
{
    memset(a, 0, sizeof(loc_anchor_t) * LOC_MAX_REFS);
    float xs[4] = { 0, 6, 3, 6 }, ys[4] = { 0, 0, 5, 5 };
    if (four) { xs[2] = 6; ys[2] = 5; xs[3] = 0; ys[3] = 5; }
    for (int i = 0; i < (four ? 4 : 3); i++) { a[i].x = xs[i]; a[i].y = ys[i]; a[i].z = z; a[i].registered = 1; }
}

static void make_snap(const loc_anchor_t *a, int n, double x, double y, float tag_z,
                      double sigma, loc_snapshot_t *sn)
{
    memset(sn, 0, sizeof(*sn));
    for (int i = 0; i < n; i++) {
        double dx = x - a[i].x, dy = y - a[i].y, dz = a[i].z - tag_z;
        double r = sqrt(dx * dx + dy * dy + dz * dz) + sigma * grand();
        sn->mask |= (uint8_t)(1u << i);
        sn->range_mm[i] = (uint32_t)(r * 1000.0 + 0.5);
    }
}

static void test_solver_exact(void)
{
    loc_anchor_t a[LOC_MAX_REFS]; loc_solve_cfg_t c; loc_fix_t f; loc_snapshot_t sn;
    loc_solve_cfg_default(&c, 0.3f);
    for (int four = 0; four < 2; four++) {
        layout(a, four, 2.0f);
        for (double x = 1.0; x < 5.5; x += 1.3)
            for (double y = 1.0; y < 4.5; y += 1.1) {
                make_snap(a, four ? 4 : 3, x, y, 0.3f, 0.0, &sn);
                CHECK(loc_solve_2d(a, &sn, &c, &f) == 0);
                /* integer-mm range quantisation limits the accuracy to ~1-2 mm */
                NEAR(f.x, x, 0.002); NEAR(f.y, y, 0.002);
                CHECK(f.converged);
            }
    }
    /* far outside the anchor hull still solves */
    layout(a, 0, 2.0f);
    make_snap(a, 3, 4.0, -1.0, 0.3f, 0.0, &sn);
    CHECK(loc_solve_2d(a, &sn, &c, &f) == 0);
    NEAR(f.x, 4.0, 0.01); NEAR(f.y, -1.0, 0.01);
}

static void test_solver_validity(void)
{
    loc_anchor_t a[LOC_MAX_REFS]; loc_solve_cfg_t c; loc_fix_t f; loc_snapshot_t sn;
    loc_solve_cfg_default(&c, 0.3f);
    layout(a, 0, 2.0f);
    make_snap(a, 3, 3.0, 2.0, 0.3f, 0.02, &sn);
    CHECK(loc_solve_2d(a, &sn, &c, &f) == 0);
    CHECK(f.validity == LOC_VALID && f.n_used == 3 && f.reason_bits == 0);
    CHECK(f.hdop > 0.5f && f.hdop < 2.0f);

    /* stale snapshot */
    sn.oldest_age_ms = 300;
    loc_solve_2d(a, &sn, &c, &f);
    CHECK(f.validity == LOC_DEGRADED && (f.reason_bits & LOC_R_STALE));
    sn.oldest_age_ms = 600;
    loc_solve_2d(a, &sn, &c, &f);
    CHECK(f.validity == LOC_LOST && (f.reason_bits & LOC_R_STALE));
    sn.oldest_age_ms = 0;

    /* two ranges: no fix */
    sn.mask = 0x03;
    CHECK(loc_solve_2d(a, &sn, &c, &f) == -1);
    CHECK(f.validity == LOC_LOST && (f.reason_bits & LOC_R_INSUFFICIENT_RANGES));

    /* unregistered anchor is not used */
    make_snap(a, 3, 3.0, 2.0, 0.3f, 0.02, &sn);
    a[2].registered = 0;
    CHECK(loc_solve_2d(a, &sn, &c, &f) == -1);
    CHECK(f.reason_bits & LOC_R_REGISTRATION);
    a[2].registered = 1;

    /* collinear anchors */
    loc_anchor_t col[LOC_MAX_REFS]; memset(col, 0, sizeof(col));
    for (int i = 0; i < 3; i++) { col[i].x = (float)(i * 2); col[i].y = 0; col[i].z = 2; col[i].registered = 1; }
    make_snap(col, 3, 2.0, 3.0, 0.3f, 0.0, &sn);
    CHECK(loc_solve_2d(col, &sn, &c, &f) == -1);
    CHECK(f.reason_bits & LOC_R_GEOMETRY_POOR);

    /* near-collinear: poor HDOP is not VALID */
    for (int i = 0; i < 3; i++) { col[i].x = (float)(i * 2); col[i].y = (i == 1) ? 0.1f : 0.0f; }
    make_snap(col, 3, 12.0, 1.0, 0.3f, 0.0, &sn); /* far along the baseline */
    int rc = loc_solve_2d(col, &sn, &c, &f);
    CHECK(rc == -1 || f.validity != LOC_VALID);

    /* high residual: one range 1 m long with only 3 anchors cannot be detected but
     * 5 anchors give a high residual and no VALID */
    loc_anchor_t b[LOC_MAX_REFS]; layout(b, 1, 2.0f);
    b[4].x = 3; b[4].y = 2.5f; b[4].z = 2; b[4].registered = 1;
    make_snap(b, 5, 3.0, 2.0, 0.3f, 0.0, &sn);
    sn.range_mm[4] += 300;
    c.fde_z = 0; /* FDE off */
    CHECK(loc_solve_2d(b, &sn, &c, &f) == 0);
    CHECK(f.validity != LOC_VALID && (f.reason_bits & LOC_R_RESIDUAL_HIGH));

    /* arena bounds */
    loc_solve_cfg_default(&c, 0.3f);
    c.bounds_enable = 1; c.x_min = 0; c.x_max = 6; c.y_min = 0; c.y_max = 5;
    make_snap(a, 3, 3.0, 9.0, 0.3f, 0.0, &sn);
    loc_solve_2d(a, &sn, &c, &f);
    CHECK(f.validity == LOC_LOST);
}

static void test_solver_mc_cov(void)
{
    loc_anchor_t a[LOC_MAX_REFS]; loc_solve_cfg_t c; loc_fix_t f, f0; loc_snapshot_t sn;
    const double sigma = 0.05; const int N = 4000;
    loc_solve_cfg_default(&c, 2.0f); /* tag at anchor height: horizontal range == slant range */
    c.sigma_r_m = (float)sigma; c.fde_z = 0;
    layout(a, 1, 2.0f);
    make_snap(a, 4, 2.5, 2.0, 2.0f, 0.0, &sn);
    loc_solve_2d(a, &sn, &c, &f0);
    double sx = 0, sy = 0, sxx = 0, syy = 0;
    for (int i = 0; i < N; i++) {
        make_snap(a, 4, 2.5, 2.0, 2.0f, sigma, &sn);
        loc_solve_2d(a, &sn, &c, &f);
        double ex = f.x - 2.5, ey = f.y - 2.0;
        sx += ex; sy += ey; sxx += ex * ex; syy += ey * ey;
    }
    double var = (sxx - sx * sx / N) / (N - 1) + (syy - sy * sy / N) / (N - 1);
    double pred = (double)f0.pxx + (double)f0.pyy;
    CHECK(fabs(var - pred) / pred < 0.10);
}

typedef struct { int hit, wrong, silent, fp; } fde_stats_t;

static fde_stats_t fde_trial_set(const loc_anchor_t *a, loc_solve_cfg_t *c, double sigma, int total)
{
    loc_fix_t f; loc_snapshot_t sn; fde_stats_t r = { 0, 0, 0, 0 };
    c->sigma_r_m = (float)sigma;
    for (int t = 0; t < total; t++) {
        double x = 1.0 + 4.0 * urand(), y = 1.0 + 3.0 * urand();
        int bad = (int)(urand() * 4) & 3;
        make_snap(a, 4, x, y, 0.3f, sigma, &sn);
        sn.range_mm[bad] += (uint32_t)(500.0 + 1000.0 * urand());
        if (loc_solve_2d(a, &sn, c, &f) != 0) { r.silent++; continue; }
        if (f.rejected_mask == (1u << bad)) r.hit++;
        else if (f.rejected_mask) r.wrong++;
        else if (f.validity == LOC_VALID) r.silent++;   /* biased fix reported VALID */
    }
    for (int t = 0; t < total; t++) {
        make_snap(a, 4, 1.0 + 4.0 * urand(), 1.0 + 3.0 * urand(), 0.3f, sigma, &sn);
        if (loc_solve_2d(a, &sn, c, &f) == 0 && f.rejected_mask) r.fp++;
    }
    return r;
}

static void test_solver_fde(void)
{
    /* 4 anchors leave 2 redundant degrees of freedom. When the tag is nearly
     * collinear with two anchors, a bias on either looks the same; the solver then
     * excludes nothing and reports DEGRADED instead of guessing. */
    loc_anchor_t a[LOC_MAX_REFS]; loc_solve_cfg_t c; int total = 300;
    loc_solve_cfg_default(&c, 0.3f);
    layout(a, 1, 2.0f);
    double sig[2] = { 0.02, 0.05 };
    for (int k = 0; k < 2; k++) {
        fde_stats_t r = fde_trial_set(a, &c, sig[k], total);
        printf("  FDE sigma %.2f: excluded the bad range %d/%d, wrong exclusion %d, biased fix left VALID %d, false exclusions %d/%d" "%c", sig[k], r.hit, total, r.wrong, r.silent, r.fp, total, 10);
        CHECK(r.wrong <= total / 50);
        CHECK(r.silent == 0);
        CHECK(r.hit >= (int)(0.50 * total));
        CHECK(r.fp <= total / 20);
    }
}

/* --------------------------------------------------------------- route */
static const loc_pt_t STRAIGHT[2] = { { 0, 0 }, { 8, 0 } };
static const loc_pt3_t ANCH = { -2.0f, 0.0f, 0.5f };
#define TAGZ 0.3f

static double slant(double s) { return sqrt((s + 2.0) * (s + 2.0) + 0.2 * 0.2); }

static void test_route_geometry(void)
{
    loc_route_t r; float mn, c[LOC_MAX_CANDIDATES];
    CHECK(loc_route_init(&r, STRAIGHT, 2) == 0);
    NEAR(loc_route_length(&r), 8.0, 1e-5);
    CHECK(loc_route_check_monotonic(&r, &ANCH, TAGZ, 0.05f, 0.9f, &mn) == 1);
    CHECK(mn > 0.95f);
    /* anchor beside the middle of the route: not monotonic */
    loc_pt3_t side = { 4.0f, 1.0f, 0.5f };
    CHECK(loc_route_check_monotonic(&r, &side, TAGZ, 0.05f, 0.9f, &mn) == 0);
    CHECK(mn < 0.1f);
    /* candidate on a straight route is unique and inverts the model */
    double s = 3.2; uint8_t n = loc_route_candidates(&r, &ANCH, TAGZ, (float)slant(s), c);
    CHECK(n == 1); NEAR(c[0], s, 1e-3);
    CHECK(loc_route_candidates(&r, &ANCH, TAGZ, 0.1f, c) == 0); /* closer than the route start */
    CHECK(loc_route_init(&r, STRAIGHT, 1) == -1);
    loc_pt_t dup[2] = { { 0, 0 }, { 0, 0 } };
    CHECK(loc_route_init(&r, dup, 2) == -1);

    /* U-shaped route with the anchor inside: several solutions */
    loc_pt_t u[4] = { { 0, 0 }, { 4, 0 }, { 4, 2 }, { 0, 2 } };
    loc_route_t ru; CHECK(loc_route_init(&ru, u, 4) == 0);
    loc_pt3_t in = { 2.0f, 1.0f, 0.3f };
    n = loc_route_candidates(&ru, &in, 0.3f, 1.5f, c);
    CHECK(n >= 3);
    for (uint8_t i = 1; i < n; i++) CHECK(c[i] > c[i - 1]);
    for (uint8_t i = 0; i < n; i++) NEAR(loc_route_range_model(&ru, &in, 0.3f, c[i], 0), 1.5, 1e-3);
}

static void feed_track(loc_route1d_t *e, double *s, int ticks, uint32_t *t, double sigma)
{
    for (int k = 0; k < ticks; k++) {
        *t += 200; *s += 0.1;
        loc_route1d_odometry(e, 0.1f, *t);
        loc_route1d_range(e, (float)(slant(*s) + sigma * grand()), *t);
    }
}

static void test_route_tracking(void)
{
    loc_route_t r; loc_route1d_t e; loc_route1d_cfg_t c; loc_route1d_est_t est;
    loc_route_init(&r, STRAIGHT, 2); loc_route1d_cfg_default(&c);
    loc_route1d_init(&e, &r, &ANCH, TAGZ, &c);
    CHECK(e.lane_monotonic);
    loc_route1d_estimate(&e, 0, &est);
    CHECK(est.validity == LOC_LOST && (est.reason_bits & LOC_R_INIT));

    double s = 1.0; uint32_t t = 0;
    CHECK(loc_route1d_range(&e, (float)slant(s), t) == LOC_UPD_APPLIED); /* unique -> init */
    loc_route1d_estimate(&e, t, &est);
    CHECK(est.validity == LOC_DEGRADED);           /* promotion needs 3 qualifying updates */
    double se = 0; int cnt = 0, valid_seen = 0;
    for (int k = 0; k < 60; k++) {
        feed_track(&e, &s, 1, &t, 0.05);
        loc_route1d_estimate(&e, t, &est);
        if (k == 0) CHECK(est.validity != LOC_VALID);
        if (k >= 3) CHECK(est.validity == LOC_VALID);
        valid_seen += est.validity == LOC_VALID;
        if (k >= 10) { se += (est.s_m - s) * (est.s_m - s); cnt++; }
    }
    double rms = sqrt(se / cnt);
    printf("  route tracking rms %.3f m\n", rms);
    CHECK(rms < 0.08);
    CHECK(est.sigma_s_m < 0.15f);
    CHECK(est.validity == LOC_VALID);

    /* staleness: no ranges, odometry continues */
    loc_route1d_estimate(&e, t + 250, &est); CHECK(est.validity == LOC_VALID);
    loc_route1d_estimate(&e, t + 500, &est);
    CHECK(est.validity == LOC_DEGRADED && (est.reason_bits & LOC_R_STALE));
    loc_route1d_estimate(&e, t + 1500, &est);
    CHECK(est.validity == LOC_LOST && (est.reason_bits & LOC_R_STALE));

    /* injected odometry slip: odometry claims 1 m that did not happen */
    loc_route1d_estimate(&e, t, &est); CHECK(est.validity == LOC_VALID);
    t += 200; loc_route1d_odometry(&e, 1.0f, t);
    CHECK(loc_route1d_range(&e, (float)slant(s), t) == LOC_UPD_GATED);
    loc_route1d_estimate(&e, t, &est);
    CHECK(est.validity == LOC_DEGRADED && (est.reason_bits & LOC_R_FILTER_DIVERGED));
    for (int k = 0; k < 4; k++) {
        t += 200; loc_route1d_range(&e, (float)slant(s), t);
        loc_route1d_estimate(&e, t, &est); CHECK(est.validity == LOC_DEGRADED);
    }
    t += 200; CHECK(loc_route1d_range(&e, (float)slant(s), t) == LOC_UPD_GATED); /* 6th */
    loc_route1d_estimate(&e, t, &est);
    CHECK(est.validity == LOC_LOST);
    /* recovery: unique solution re-initialises, VALID only after 3 qualifying updates */
    for (int k = 0; k < 6; k++) {
        t += 200; loc_route1d_range(&e, (float)slant(s), t);
    }
    loc_route1d_estimate(&e, t, &est);
    CHECK(est.validity == LOC_VALID);
    NEAR(est.s_m, s, 0.15);

    /* a single NLOS outlier is gated and demotes immediately */
    t += 200; CHECK(loc_route1d_range(&e, (float)slant(s) + 0.8f, t) == LOC_UPD_GATED);
    loc_route1d_estimate(&e, t, &est); CHECK(est.validity == LOC_DEGRADED);
    for (int k = 0; k < 3; k++) { t += 200; loc_route1d_range(&e, (float)slant(s), t); }
    loc_route1d_estimate(&e, t, &est); CHECK(est.validity == LOC_VALID);
}

static void test_route_sigma_model(void)
{
    loc_route_t r; loc_route1d_t e; loc_route1d_cfg_t c; loc_route1d_est_t est;
    loc_route_init(&r, STRAIGHT, 2); loc_route1d_cfg_default(&c);
    c.odo_var_per_m = 0.0f;
    loc_route1d_init(&e, &r, &ANCH, TAGZ, &c);
    float g; loc_route_range_model(&r, &ANCH, TAGZ, 4.0f, &g);
    float rng = (float)slant(4.0);
    for (int i = 1; i <= 25; i++) {
        loc_route1d_range(&e, rng, (uint32_t)(i * 100));
        loc_route1d_estimate(&e, (uint32_t)(i * 100), &est);
        if (i == 1 || i == 4 || i == 25)
            NEAR(est.sigma_s_m, c.sigma_r_m / fabsf(g) / sqrt((double)i), 0.002);
    }
}

static void test_route_ambiguity(void)
{
    loc_pt_t u[4] = { { 0, 0 }, { 4, 0 }, { 4, 2 }, { 0, 2 } };
    loc_route_t r; loc_route1d_t e; loc_route1d_cfg_t c; loc_route1d_est_t est;
    loc_pt3_t in = { 2.0f, 1.0f, 0.3f };
    loc_route_init(&r, u, 4); loc_route1d_cfg_default(&c);
    loc_route1d_init(&e, &r, &in, 0.3f, &c);
    CHECK(!e.lane_monotonic);
    /* no start hint: ambiguous, stays LOST */
    CHECK(loc_route1d_range(&e, 1.5f, 0) == LOC_UPD_AMBIGUOUS_INIT);
    loc_route1d_estimate(&e, 0, &est);
    CHECK(est.validity == LOC_LOST && (est.reason_bits & LOC_R_AMBIGUOUS));
    /* hint resolves it; geometry keeps it from VALID */
    float cand[LOC_MAX_CANDIDATES];
    uint8_t n = loc_route_candidates(&r, &in, 0.3f, 1.5f, cand);
    loc_route1d_set_start(&e, cand[0], 0.2f, 0);
    CHECK(loc_route1d_range(&e, 1.5f, 100) == LOC_UPD_APPLIED);
    NEAR(e.s_m, cand[0], 0.1);
    loc_route1d_estimate(&e, 100, &est);
    CHECK(est.validity == LOC_DEGRADED && (est.reason_bits & LOC_R_GEOMETRY_POOR));
    (void)n;
}

static void test_route_ambiguity_flag(void)
{
    /* a route that folds back so that two solutions are both inside the gate */
    loc_pt_t u[3] = { { 0, 0 }, { 3, 0 }, { 3, 0.3f } };
    loc_route_t r; loc_route1d_t e; loc_route1d_cfg_t c; loc_route1d_est_t est;
    loc_pt3_t a = { 3.2f, 0.15f, 0.3f };
    loc_route_init(&r, u, 3); loc_route1d_cfg_default(&c);
    loc_route1d_init(&e, &r, &a, 0.3f, &c);
    float cand[LOC_MAX_CANDIDATES];
    uint8_t n = loc_route_candidates(&r, &a, 0.3f, 0.3f, cand);
    CHECK(n >= 2);
    loc_route1d_set_start(&e, cand[n - 1], 0.5f, 0);
    loc_route1d_range(&e, 0.3f, 100);
    loc_route1d_estimate(&e, 100, &est);
    CHECK(est.validity != LOC_VALID);
}

/* ------------------------------------------------------------ CSV mode */
static int cmp_f(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return (x > y) - (x < y); }

static int csv_multilat(const char *path)
{
    FILE *fp = fopen(path, "r");
    if (!fp) { printf("cannot open %s\n", path); return 1; }
    loc_anchor_t a[LOC_MAX_REFS]; memset(a, 0, sizeof(a));
    const float ax[3] = { 0, 6, 3 }, ay[3] = { 0, 0, 5 };
    for (int i = 0; i < 3; i++) { a[i].x = ax[i]; a[i].y = ay[i]; a[i].z = 2.0f; a[i].registered = 1; }
    loc_ingest_t ing; loc_ingest_cfg_t ic; loc_solve_cfg_t sc;
    loc_ingest_cfg_default(&ic); ic.max_age_ms = 150;
    loc_ingest_init(&ing); loc_solve_cfg_default(&sc, 0.3f);
    static float errs[4000]; int ne = 0, rounds = 0, valid = 0;
    char line[256]; long cur_t = -1; double tx = 0, ty = 0;
    for (;;) {
        int eof = fgets(line, sizeof line, fp) == NULL;
        long t = -1, ref = 0, mm = 0, gx = 0, gy = 0;
        if (!eof) {
            if (line[0] == '#' || line[0] == 't') continue;
            if (sscanf(line, "%ld,%ld,%ld,%ld,%ld", &t, &ref, &mm, &gx, &gy) != 5) continue;
        }
        if (cur_t >= 0 && (eof || t != cur_t)) {
            loc_snapshot_t sn; loc_fix_t f;
            loc_ingest_snapshot(&ing, (uint32_t)cur_t, 150, &sn);
            rounds++;
            if (loc_solve_2d(a, &sn, &sc, &f) == 0) {
                if (ne < 4000) errs[ne++] = (float)hypot(f.x - tx, f.y - ty);
                valid += f.validity == LOC_VALID;
            }
        }
        if (eof) break;
        cur_t = t; tx = gx / 1000.0; ty = gy / 1000.0;
        loc_range_obs_t o = { (uint8_t)ref, 1, (uint32_t)mm, (uint32_t)t };
        loc_ingest(&ing, &ic, &o, (uint32_t)t);
    }
    fclose(fp);
    if (ne < 10) { printf("too few fixes\n"); return 1; }
    qsort(errs, (size_t)ne, sizeof(float), cmp_f);
    float med = errs[ne / 2], p90 = errs[(int)(ne * 0.9)];
    printf("multilat csv: rounds %d fixes %d valid %d median %.3f p90 %.3f m\n", rounds, ne, valid, med, p90);
    CHECK(ne >= rounds * 7 / 10);
    CHECK(med < 0.10f);
    CHECK(p90 < 0.40f);
    return 0;
}

static int csv_route(const char *path)
{
    FILE *fp = fopen(path, "r");
    if (!fp) { printf("cannot open %s\n", path); return 1; }
    loc_route_t r; loc_route1d_t e; loc_route1d_cfg_t c; loc_route1d_est_t est;
    loc_route_init(&r, STRAIGHT, 2); loc_route1d_cfg_default(&c);
    loc_route1d_init(&e, &r, &ANCH, TAGZ, &c);
    char line[256]; int n = 0, valid = 0; double se = 0; int ne = 0;
    while (fgets(line, sizeof line, fp)) {
        if (line[0] == '#' || line[0] == 't') continue;
        long t, mm, odo, gs; char rs[32];
        if (sscanf(line, "%ld,%31[^,],%ld,%ld", &t, rs, &odo, &gs) != 4) continue;
        loc_route1d_odometry(&e, (float)odo / 1000.0f, (uint32_t)t);
        if (rs[0]) { mm = atol(rs); loc_route1d_range(&e, (float)mm / 1000.0f, (uint32_t)t); }
        loc_route1d_estimate(&e, (uint32_t)t, &est);
        n++;
        if (n > 15 && est.validity != LOC_LOST) {
            double d = est.s_m - gs / 1000.0; se += d * d; ne++;
            valid += est.validity == LOC_VALID;
        }
    }
    fclose(fp);
    double rms = ne ? sqrt(se / ne) : 99;
    printf("route csv: ticks %d tracked %d valid %d rms %.3f m\n", n, ne, valid, rms);
    CHECK(ne > n * 9 / 10);
    CHECK(valid > ne / 2);
    CHECK(rms < 0.15);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "--csv")) {
        int rc = !strcmp(argv[2], "multilat") ? csv_multilat(argv[3]) : csv_route(argv[3]);
        printf("%d checks, %d failed\n", g_checks, g_fail);
        return rc || g_fail;
    }
    test_ingest();
    test_solver_exact();
    test_solver_validity();
    test_solver_mc_cov();
    test_solver_fde();
    test_route_geometry();
    test_route_tracking();
    test_route_sigma_model();
    test_route_ambiguity();
    test_route_ambiguity_flag();
    printf("%d checks, %d failed\n", g_checks, g_fail);
    return g_fail != 0;
}
