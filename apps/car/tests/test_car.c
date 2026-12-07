#include <math.h>
#include <stdio.h>
#include "car_sm.h"
#include "run_wd.h"
#include "speed_pi.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

static car_cfg_t cfg(void) {
    car_cfg_t c = {.request_point_m = 2.0f, .stop_line_m = 3.0f, .brake_margin_m = 0.15f,
                   .exit_line_m = 4.0f, .route_end_m = 6.0f, .v_cruise_mps = 0.3f,
                   .v_approach_mps = 0.15f, .v_cross_mps = 0.2f, .t_cross_max_ms = 4000,
                   .entry_margin_ms = 1000, .t_retry_ms = 500};
    return c;
}
static car_in_t base(void) {
    car_in_t i = {0};
    i.armed = true; i.run_enable = true; i.progress_known = true; i.coord_fresh = true;
    return i;
}

static void test_default_off(void) {
    car_cfg_t c = cfg(); car_sm_t sm; car_out_t o; car_in_t i = base();
    car_sm_init(&sm);
    i.armed = false;
    car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED && !o.drive_allowed);
    i.armed = true; i.run_enable = false;
    car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED && !o.drive_allowed);
    i.run_enable = true; i.progress_known = false;
    car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED && !o.drive_allowed);
    i.progress_known = true;
    car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE && o.drive_allowed && o.speed_target_mps == c.v_cruise_mps);
}

static void test_wait_then_cross(void) {
    car_cfg_t c = cfg(); car_sm_t sm; car_out_t o; car_in_t i = base();
    car_sm_init(&sm);
    i.s_m = 0.5f; car_sm_step(&sm, &c, &i, &o); /* CRUISE */
    i.s_m = 2.1f; i.now_ms = 100; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_APPROACH && o.send_request && o.speed_target_mps == c.v_approach_mps);
    i.now_ms = 200; car_sm_step(&sm, &c, &i, &o);
    CHECK(!o.send_request); /* retry period not elapsed */
    i.s_m = 2.9f; i.now_ms = 700; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_WAIT_AT_LINE && !o.drive_allowed && o.send_request);
    /* lease with too little remaining time: no entry */
    i.lease_valid = true; i.lease_remaining_ms = 4999; i.now_ms = 800; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_WAIT_AT_LINE && !o.drive_allowed);
    /* enough time but stale coordinator: no entry */
    i.lease_remaining_ms = 5000; i.coord_fresh = false; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_WAIT_AT_LINE);
    /* enough time and fresh */
    i.coord_fresh = true; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CROSSING && o.drive_allowed && o.speed_target_mps == c.v_cross_mps);
    i.s_m = 4.1f; i.lease_remaining_ms = 2000; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_EXITED && o.send_release && o.drive_allowed);
    car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_EXITED && o.send_release);
    i.release_acked = true; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE && !o.send_release);
    i.s_m = 4.5f; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE); /* zone is not requested again */
    i.s_m = 6.0f; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED && !o.drive_allowed);
}

static void test_lease_before_line_no_stop(void) {
    car_cfg_t c = cfg(); car_sm_t sm; car_out_t o; car_in_t i = base();
    car_sm_init(&sm);
    i.s_m = 2.5f; car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_APPROACH);
    i.lease_valid = true; i.lease_remaining_ms = 8000; i.s_m = 2.6f;
    car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CROSSING);
}

static void test_run_enable_loss(void) {
    car_cfg_t c = cfg(); car_sm_t sm; car_out_t o; car_in_t i = base();
    car_sm_init(&sm);
    i.s_m = 2.5f; car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_APPROACH);
    i.run_enable = false; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED && !o.drive_allowed);
    /* crossing, then loss: stopped in zone, then evacuation lease resumes */
    car_sm_init(&sm); i = base(); i.s_m = 2.9f; i.lease_valid = true; i.lease_remaining_ms = 8000;
    car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CROSSING);
    i.run_enable = false; i.s_m = 3.5f; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED_IN_ZONE && !o.drive_allowed && o.in_zone_stopped);
    i.lease_valid = false; i.run_enable = true; i.now_ms = 1000; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED_IN_ZONE && !o.drive_allowed);
    i.lease_valid = true; i.lease_remaining_ms = 3000; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CROSSING && o.drive_allowed);
    /* lease expiry while crossing */
    i.lease_remaining_ms = 0; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED_IN_ZONE && !o.drive_allowed);
}

static void test_fault_and_stop(void) {
    car_cfg_t c = cfg(); car_sm_t sm; car_out_t o; car_in_t i = base();
    car_sm_init(&sm);
    i.s_m = 1.0f; car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE);
    i.fault = true; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED && !o.drive_allowed);
    i.fault = false; i.stop_cmd = true; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED && !o.drive_allowed);
    i.stop_cmd = false; i.armed = false; car_sm_step(&sm, &c, &i, &o);
    CHECK(!o.drive_allowed);
    i.armed = true; i.progress_known = false; car_sm_step(&sm, &c, &i, &o);
    CHECK(!o.drive_allowed);
}

static void test_progress_lost_in_zone(void) {
    car_cfg_t c = cfg(); car_sm_t sm; car_out_t o; car_in_t i = base();
    car_sm_init(&sm);
    i.s_m = 2.9f; i.lease_valid = true; i.lease_remaining_ms = 8000;
    car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CROSSING);
    i.progress_known = false; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED_IN_ZONE && !o.drive_allowed);
}

/* After a completed pass the car starts a new pass: it must stop at the line again. */
static void test_second_pass_requests_again(void) {
    car_cfg_t c = cfg(); car_sm_t sm; car_out_t o; car_in_t i = base();
    car_sm_init(&sm);
    i.s_m = 2.9f; i.lease_valid = true; i.lease_remaining_ms = 8000;
    car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CROSSING);
    i.s_m = 4.1f; i.release_acked = true; car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE && sm.passed_zone);
    i.s_m = 6.0f; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_STOPPED);
    /* restarted at the start mark, no lease */
    i = base(); i.s_m = 0.0f; i.now_ms = 10000; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE && !sm.passed_zone);
    i.s_m = 2.1f; i.now_ms = 10100; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_APPROACH && o.send_request);
    i.s_m = 2.95f; i.now_ms = 10200; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_WAIT_AT_LINE && !o.drive_allowed);
    /* progress moved back to the start while cruising after the zone, with no stop in between
     * (the car was carried back and its position estimate followed) */
    car_sm_init(&sm); i = base(); i.s_m = 2.9f; i.lease_valid = true; i.lease_remaining_ms = 8000;
    car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    i.s_m = 4.1f; i.release_acked = true; car_sm_step(&sm, &c, &i, &o); car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE && sm.passed_zone);
    i = base(); i.s_m = 5.0f; i.now_ms = 20000; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE && sm.passed_zone);
    i.s_m = 0.5f; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_CRUISE && !sm.passed_zone);
    i.s_m = 2.1f; i.now_ms = 20100; car_sm_step(&sm, &c, &i, &o);
    CHECK(sm.state == CAR_APPROACH && o.send_request);
}

static void test_run_wd(void) {
    run_wd_t w; run_wd_init(&w);
    CHECK(!run_wd_valid(&w, 0));
    CHECK(run_wd_feed(&w, 1000000, 500, 40, 10));
    CHECK(run_wd_valid(&w, 1000000 + 449999));
    CHECK(!run_wd_valid(&w, 1000000 + 450000));
    /* an older (more aged) delivery does not shorten or extend beyond the newest */
    CHECK(run_wd_feed(&w, 1100000, 500, 200, 10));
    CHECK(run_wd_valid(&w, 1100000 + 289999 ) );
    CHECK(run_wd_valid(&w, 1450000 - 1));
    CHECK(!run_wd_valid(&w, 1450000));
    /* too old on arrival: expired */
    CHECK(!run_wd_feed(&w, 2000000, 500, 495, 10));
    CHECK(!run_wd_valid(&w, 2000000));
    /* never later than receipt + T_ctl */
    run_wd_init(&w); run_wd_feed(&w, 0, 500, 0, 0);
    CHECK(!run_wd_valid(&w, 500000));
    run_wd_expire(&w); CHECK(!run_wd_valid(&w, 1));
}

static void test_pi(void) {
    speed_pi_t p; speed_pi_init(&p, 1.0f, 2.0f, 1.0f, 1.0f);
    /* first-order plant: v' = (k*duty - v)/tau */
    float v = 0, dt = 0.01f, u = 0;
    for (int n = 0; n < 600; n++) { u = speed_pi_step(&p, 0.3f, v, dt); v += dt * (0.6f * u - v) / 0.5f; }
    CHECK(fabsf(v - 0.3f) < 0.02f);
    CHECK(fabsf(u) <= 1.0f);
    /* anti-windup: long saturation then target drops */
    speed_pi_init(&p, 1.0f, 5.0f, 0.0f, 1.0f);
    for (int n = 0; n < 1000; n++) speed_pi_step(&p, 10.0f, 0.0f, 0.01f);
    CHECK(p.i_term <= 1.0f);
    float o = speed_pi_step(&p, 0.0f, 0.5f, 0.01f);
    CHECK(o < 1.0f);
    speed_pi_reset(&p); CHECK(p.i_term == 0.0f);
    CHECK(speed_pi_step(&p, 0.0f, 0.0f, 0.01f) == 0.0f);
}

int main(void) {
    test_default_off(); test_wait_then_cross(); test_lease_before_line_no_stop();
    test_run_enable_loss(); test_fault_and_stop(); test_progress_lost_in_zone();
    test_second_pass_requests_again(); test_run_wd(); test_pi();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail ? 1 : 0;
}
