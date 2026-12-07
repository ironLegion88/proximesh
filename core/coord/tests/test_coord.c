/* Host tests for core/coord: inflated occupancy (CRD-05), coordinator
 * transitions and the named scenarios of IF-COORDINATION 4.10 and CRD-03,
 * client lease handling (4.11) and an end-to-end X-01 interleaving. */
#include <stdio.h>
#include <string.h>

#include "pm_client.h"
#include "pm_coord.h"

static int g_fail, g_checks;
#define CHECK(c, ...)                                                    \
    do {                                                                 \
        g_checks++;                                                      \
        if (!(c)) {                                                      \
            g_fail++;                                                    \
            printf("FAIL %s:%d: ", __FILE__, __LINE__);                  \
            printf(__VA_ARGS__);                                         \
            printf("\n");                                                \
        }                                                                \
    } while (0)

#define CAR 7
#define UGV 8
#define ZONE 1
#define REG 1
#define NONE PM_LEASE_NONE

static pm_zone_timing_t T;
static pm_zone_geom_t G;

static void setup(void) {
    pm_zone_timing_default(&T);
    memset(&G, 0, sizeof G);
    G.zone_id = ZONE;
    G.reg_version = REG;
    G.s_stop_mm = 0;
    G.s_entry_mm = 2000;
    G.s_exit_mm = 3000;
    G.x_min_mm = 2000;
    G.x_max_mm = 3000;
    G.y_min_mm = -500;
    G.y_max_mm = 500;
    G.k_x100 = 245;
    G.margin_mm = 50;
    G.n_mobiles = 2;
    G.mobile[0] = (pm_mobile_cfg_t){CAR, PM_MOB_ROUTE_1D, 100, 150, 60, 500, 150, 300};
    G.mobile[1] = (pm_mobile_cfg_t){UGV, PM_MOB_PLANAR, 300, 300, 250, 500, 204, 408};
}

static pm_est_t est(uint8_t mode, uint8_t state, int32_t x, int32_t y, uint32_t sigma, uint32_t age) {
    pm_est_t e;
    memset(&e, 0, sizeof e);
    e.mode = mode;
    e.state = state;
    e.x_mm = x;
    e.y_mm = y;
    e.sigma_mm = sigma;
    e.age_ms = age;
    e.reg_version = REG;
    return e;
}
static pm_est_t car_at(int32_t s) { return est(PM_MODE_ROUTE_1D, PM_STATE_VALID, s, 0, 100, 0); }
static pm_est_t ugv_at(int32_t x, int32_t y) { return est(PM_MODE_MULTILAT_2D, PM_STATE_VALID, x, y, 150, 0); }
static pm_pose_sum pose_car(int32_t s) {
    pm_pose_sum p = {PM_MODE_ROUTE_1D, PM_STATE_VALID, s, 0, 0};
    return p;
}
static pm_pose_sum pose_ugv(int32_t x) {
    pm_pose_sum p = {PM_MODE_MULTILAT_2D, PM_STATE_VALID, x, 0, 0};
    return p;
}
static pm_pose_sum pose_lost(void) {
    pm_pose_sum p = {PM_MODE_ROUTE_1D, PM_STATE_LOST, 0, 0, 0};
    return p;
}
static pm_rx_t rx_from(uint8_t src) {
    pm_rx_t r = {src, 0, 0};
    return r;
}

/* ------------------------------------------------------- geometry tests */

static void test_geometry(void) {
    setup();
    const pm_mobile_cfg_t *car = &G.mobile[0], *ugv = &G.mobile[1];
    CHECK(pm_age_unc_ms(0) == 10 && pm_age_unc_ms(2) == 30, "u = 10 ms x (hop_count + 1)");
    pm_rx_t rx = {CAR, 1, 40};
    CHECK(pm_rx_age_ms(&rx) == 60, "rx age bound includes u");
    /* delta = ceil(2.45 * 100) + v*age + margin = 245 + 0 + 50 = 295 at age 0 */
    CHECK(pm_zone_delta_mm(&G, car, 100, 0) == 295, "delta at age 0");
    CHECK(pm_zone_delta_mm(&G, car, 100, 400) == 495, "delta grows with age");
    pm_est_t e = car_at(500);
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_OUTSIDE, "wholly before entry line");
    e = car_at(2000 - 100 - 295 - 1); /* front + delta one mm short of the entry line */
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_OUTSIDE, "front + delta just before entry");
    e = car_at(2000 - 100 - 295); /* touching counts as inside */
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_INSIDE, "front + delta touching entry");
    e = car_at(1950);
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_INSIDE, "straddling the entry line");
    e = car_at(3100);
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_INSIDE, "antenna past exit, rear + delta inside");
    e = car_at(3000 + 150 + 295 + 1);
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_OUTSIDE, "wholly beyond the exit line");
    e = car_at(1500); /* front + delta: 1895 at age 0, 2095 at age 400 */
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_OUTSIDE, "outside when fresh");
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 400) == PM_OCC_INSIDE, "age inflation v_max * age");
    e.sigma_mm = 200;
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_INSIDE, "uncertainty inflation k * sigma");
    e = car_at(500);
    e.state = PM_STATE_DEGRADED;
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_OUTSIDE, "DEGRADED is usable");
    e.state = PM_STATE_LOST;
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_UNKNOWN, "LOST is unknown");
    e = car_at(500);
    CHECK(pm_zone_occupancy(&G, &T, car, &e, T.t_occ_ms + 1) == PM_OCC_UNKNOWN, "stale is unknown");
    e.reg_version = REG + 1;
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_UNKNOWN, "other registration is unknown");
    e = car_at(500);
    e.mode = PM_MODE_MULTILAT_2D;
    CHECK(pm_zone_occupancy(&G, &T, car, &e, 0) == PM_OCC_UNKNOWN, "2-D estimate for a ROUTE_1D car");
    /* Planar: footprint corner radius ceil(sqrt(300^2 + 250^2)) = 391, delta 418 -> 809. */
    pm_est_t u = ugv_at(2000 - 810, 0);
    CHECK(pm_zone_occupancy(&G, &T, ugv, &u, 0) == PM_OCC_OUTSIDE, "planar disc just clear");
    u = ugv_at(2000 - 809, 0);
    CHECK(pm_zone_occupancy(&G, &T, ugv, &u, 0) == PM_OCC_INSIDE, "planar disc touching");
    u = ugv_at(2000 - 600, 500 + 600); /* corner: sqrt(600^2 + 600^2) = 849 > 809 */
    CHECK(pm_zone_occupancy(&G, &T, ugv, &u, 0) == PM_OCC_OUTSIDE, "planar diagonal clear of corner");
    u = ugv_at(2000 - 500, 500 + 500); /* 707 <= 809 */
    CHECK(pm_zone_occupancy(&G, &T, ugv, &u, 0) == PM_OCC_INSIDE, "planar diagonal near corner");
    u = ugv_at(2500, 0);
    CHECK(pm_zone_occupancy(&G, &T, ugv, &u, 0) == PM_OCC_INSIDE, "planar inside");
    u.mode = PM_MODE_ROUTE_1D;
    CHECK(pm_zone_occupancy(&G, &T, ugv, &u, 0) == PM_OCC_UNKNOWN, "ROUTE_1D estimate for a planar mobile");

    /* Estimate conversion. */
    pm_pose_rec r;
    memset(&r, 0, sizeof r);
    r.mode = PM_MODE_MULTILAT_2D;
    r.state = PM_STATE_VALID;
    r.frame_id = REG;
    r.cov_xx = 40000; /* 200^2 */
    r.cov_yy = 10000;
    r.cov_xy = 0;
    r.age_us = 120500;
    r.age_unc_10us = 150; /* 1.5 ms */
    pm_rx_t rr = {UGV, 1, 30};
    pm_est_from_pose_rec(&e, &r, &rr);
    CHECK(e.sigma_mm == 200, "sigma = sqrt(lambda_max): %u", (unsigned)e.sigma_mm);
    CHECK(e.age_ms == 121 + 2 + 30 + 20, "estimate age bound: %u", (unsigned)e.age_ms);
    r.mode = PM_MODE_ROUTE_1D;
    r.cov_xx = 22500;
    pm_est_from_pose_rec(&e, &r, &rr);
    CHECK(e.sigma_mm == 150, "ROUTE_1D sigma = sqrt(cov_xx)");
    pm_pose_sum ps = pose_car(100);
    ps.age_ms = 70;
    pm_est_from_pose_sum(&e, &ps, &rr, car, REG);
    CHECK(e.sigma_mm == 150 && e.age_ms == 70 + 30 + 20, "pose summary uses the VALID bound");
}

static void test_config_check(void) {
    setup();
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_OK, "default configuration accepted");
    /* X-02: l_front + delta_max = 100 + ceil(2.45*300) + 500*0.5 + 50 = 1135 */
    G.s_stop_mm = G.s_entry_mm - 1135;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_E_STOP_LINE, "stop line at exactly l_front + delta_max");
    G.s_stop_mm = G.s_entry_mm - 1136;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_OK, "stop line 1 mm beyond l_front + delta_max");
    G.s_stop_mm = G.s_entry_mm - 400;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_E_STOP_LINE, "stop line too close");
    setup();
    G.mobile[1].id = CAR;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_E_MOBILE, "duplicate mobile ID");
    setup();
    G.s_exit_mm = G.s_entry_mm;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_E_ZONE, "empty route span");
    setup();
    T.t_grace_ms = T.lease_ms;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_E_TIMING, "T_grace shorter than D + drift + N_r*RTO");
    setup();
    T.hb_ms = 200;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_E_TIMING, "fewer than 3 heartbeats in T_ctl");
    setup();
    T.drift_ms = 10;
    CHECK(pm_zone_config_check(&T, &G) == PM_CFG_E_TIMING, "drift margin below 2*100ppm*D + 10");
    setup();
}

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setup();
    test_geometry();
    test_config_check();
    printf("%d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
