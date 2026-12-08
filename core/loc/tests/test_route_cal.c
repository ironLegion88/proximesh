/* ROUTE_1D reference calibration on synthetic logs: known reference and bias, Gaussian range
 * noise, NLOS outliers and the guard cases. */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "loc.h"

static int g_checks, g_fail;
#define CHECK(c) do { g_checks++; if (!(c)) { g_fail++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)
#define NEAR(a, b, tol) CHECK(fabs((double)(a) - (double)(b)) <= (tol))

static uint32_t g_rng = 12345;
static double urand(void) { g_rng = g_rng * 1664525u + 1013904223u; return ((g_rng >> 8) + 0.5) / 16777216.0; }
static double gauss(void) { return sqrt(-2.0 * log(urand())) * cos(6.283185307179586 * urand()); }

#define TAG_Z 0.10f
static loc_route_t g_r;
static loc_rcal_obs_t g_obs[400];

static void route6(void)
{
    loc_pt_t pts[2] = {{0.0f, 0.0f}, {6.0f, 0.0f}};
    loc_route_init(&g_r, pts, 2);
}

/* Samples every ds from s0 to s1 with range = h(s) + bias + noise; every outlier_every-th gets +0.8 m. */
static uint16_t simulate(loc_pt3_t a, float bias, float s0, float s1, float ds, double sigma, int outlier_every)
{
    uint16_t n = 0;
    for (float s = s0; s <= s1 + 1e-4f && n < 400; s += ds, n++) {
        float h = loc_route_range_model(&g_r, &a, TAG_Z, s, NULL);
        double r = h + bias + sigma * gauss();
        if (outlier_every && n % outlier_every == 3) r += 0.8;
        g_obs[n].s_m = s;
        g_obs[n].range_m = (float)r;
    }
    return n;
}

/* Largest range-model difference along the route between the fit and the truth. */
static double model_err(loc_pt3_t truth, float tb, const loc_rcal_result_t *f)
{
    double worst = 0.0;
    for (float s = 0.0f; s <= 6.0f; s += 0.1f) {
        double d = (loc_route_range_model(&g_r, &f->anchor, TAG_Z, s, NULL) + f->bias_m) -
                   (loc_route_range_model(&g_r, &truth, TAG_Z, s, NULL) + tb);
        if (fabs(d) > worst) worst = fabs(d);
    }
    return worst;
}

static void test_beside_route(void)
{
    loc_rcal_cfg_t c;
    loc_rcal_result_t f;
    loc_pt3_t a = {3.5f, 1.2f, 0.3f};
    route6();
    loc_rcal_cfg_default(&c, 0.3f, TAG_Z);
    uint16_t n = simulate(a, 0.12f, 0.0f, 6.0f, 0.05f, 0.05, 0);
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_OK);
    NEAR(f.anchor.x, 3.5, 0.10);
    NEAR(fabs(f.anchor.y), 1.2, 0.10); /* side of a straight route is not observable */
    NEAR(f.bias_m, 0.12, 0.08);
    NEAR(f.rms_m, 0.05, 0.015);
    CHECK(f.anchor.z == 0.3f && f.n_rejected == 0 && f.n_outside == 0);
    CHECK(f.sd_x_m > 0.0f && f.sd_x_m < 0.05f && f.sd_b_m < 0.08f);
    CHECK(model_err(a, 0.12f, &f) < 0.04);
    /* beside the middle of the route: never VALID geometry, as with the car's placeholder */
    CHECK(f.valid_frac < 0.5f && f.min_drds < 0.1f);
}

static void test_on_lane_extension(void)
{
    loc_rcal_cfg_t c;
    loc_rcal_result_t f;
    loc_pt3_t a = {7.5f, 0.2f, 0.3f};
    route6();
    loc_rcal_cfg_default(&c, 0.3f, TAG_Z);
    uint16_t n = simulate(a, 0.10f, 0.0f, 6.0f, 0.05f, 0.05, 0);
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_OK);
    /* only x + b is well observed here; the range model is what matters */
    CHECK(model_err(a, 0.10f, &f) < 0.04);
    NEAR(f.anchor.x + f.bias_m, 7.6, 0.08);
    CHECK(f.valid_frac == 1.0f && f.min_drds > 0.9f);
    CHECK(isfinite(f.sd_x_m) && isfinite(f.sd_b_m) && (f.sd_y_m < 0.0f || isfinite(f.sd_y_m)));
    /* exactly on the lane line: the offset is reported as not observable, the rest stays finite */
    loc_pt3_t on = {7.5f, 0.0f, 0.3f};
    n = simulate(on, 0.10f, 0.0f, 6.0f, 0.05f, 0.02, 0);
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_OK);
    CHECK(f.anchor.y == 0.0f && f.sd_y_m < 0.0f && isfinite(f.sd_x_m) && f.sd_x_m < 1.0f && isfinite(f.sd_b_m));
    CHECK(model_err(on, 0.10f, &f) < 0.03);
}

static void test_outliers(void)
{
    loc_rcal_cfg_t c;
    loc_rcal_result_t f;
    loc_pt3_t a = {3.5f, 1.2f, 0.3f};
    route6();
    loc_rcal_cfg_default(&c, 0.3f, TAG_Z);
    uint16_t n = simulate(a, 0.12f, 0.0f, 6.0f, 0.05f, 0.05, 10); /* 10 % NLOS, +0.8 m */
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_OK);
    CHECK(f.n_rejected >= 10 && f.n_rejected <= 16);
    NEAR(f.anchor.x, 3.5, 0.12);
    NEAR(fabs(f.anchor.y), 1.2, 0.12);
    NEAR(f.bias_m, 0.12, 0.10);
    CHECK(model_err(a, 0.12f, &f) < 0.06);
}

static void test_guards(void)
{
    loc_rcal_cfg_t c;
    loc_rcal_result_t f;
    loc_pt3_t a = {7.5f, 0.2f, 0.3f};
    route6();
    loc_rcal_cfg_default(&c, 0.3f, TAG_Z);
    uint16_t n = simulate(a, 0.0f, 0.0f, 6.0f, 0.5f, 0.02, 0); /* 13 samples */
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_TOO_FEW);
    n = simulate(a, 0.0f, 2.0f, 2.5f, 0.02f, 0.02, 0); /* 0.5 m span */
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_SPAN);
    /* samples off the route are skipped and counted */
    n = simulate(a, 0.0f, 0.0f, 6.0f, 0.1f, 0.02, 0);
    g_obs[0].s_m = -0.5f;
    g_obs[n - 1].s_m = 6.5f;
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_OK && f.n_outside == 2);
    /* ranges unrelated to s: fitted, but flagged */
    for (uint16_t i = 0; i < n; i++) g_obs[i].range_m = (float)(2.0 + 3.0 * urand());
    CHECK(loc_route_cal_fit(&g_r, g_obs, n, &c, &f) == LOC_RCAL_RESIDUAL);
    CHECK(!strcmp(loc_rcal_status_name(LOC_RCAL_RESIDUAL), "RESIDUAL"));
}

int main(void)
{
    test_beside_route();
    test_on_lane_extension();
    test_outliers();
    test_guards();
    printf("%d checks, %d failed\n", g_checks, g_fail);
    return g_fail != 0;
}
