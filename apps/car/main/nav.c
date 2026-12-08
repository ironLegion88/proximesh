#include "nav.h"
#include <math.h>
#include "car_config.h"
#include "encoder.h"
#include "freertos/FreeRTOS.h"
#include "esp_timer.h"
#include "cal.h"
#include "loc.h"

#define M_PER_COUNT_CFG (3.14159265f * CAR_WHEEL_DIAMETER_M / CAR_ENC_COUNTS_PER_WHEEL_REV)

static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static nav_state_t s_n;
static loc_route_t s_route;
static loc_route1d_t s_est;
static int64_t s_prev_l, s_prev_r;
static int s_zero_periods;
static bool s_started;
static nav_ref_t s_ref;
static float s_m_per_count = M_PER_COUNT_CFG;

void nav_init(void) {
    loc_pt_t pts[2] = {{0.0f, 0.0f}, {CAR_ROUTE_LEN_M, 0.0f}};
    loc_route_init(&s_route, pts, 2);
    s_ref.anchor = (loc_pt3_t){CAR_ROUTE_ANCHOR_X, CAR_ROUTE_ANCHOR_Y, CAR_ROUTE_ANCHOR_Z};
    s_ref.bias_m = 0.0f;
    s_ref.odo_scale = 1.0f;
    loc_route1d_cfg_t cfg;
    loc_route1d_cfg_default(&cfg);
    loc_route1d_init(&s_est, &s_route, &s_ref.anchor, CAR_ROUTE_TAG_Z, &cfg);
    s_prev_l = encoder_count(ENC_L);
    s_prev_r = encoder_count(ENC_R);
    s_n.last_move_us = 0;
}

void nav_set_ref(const nav_ref_t *r) {
    portENTER_CRITICAL(&s_lock);
    s_ref = *r;
    s_m_per_count = M_PER_COUNT_CFG * r->odo_scale;
    loc_route1d_cfg_t cfg = s_est.cfg;
    float s = s_est.s_m, sig = sqrtf(s_est.var_s > 0.0f ? s_est.var_s : 0.0025f);
    loc_route1d_init(&s_est, &s_route, &s_ref.anchor, CAR_ROUTE_TAG_Z, &cfg);
    if (s_started) loc_route1d_set_start(&s_est, s, sig, (uint32_t)(esp_timer_get_time() / 1000));
    portEXIT_CRITICAL(&s_lock);
}

void nav_get_ref(nav_ref_t *r) {
    portENTER_CRITICAL(&s_lock);
    *r = s_ref;
    portEXIT_CRITICAL(&s_lock);
}

const loc_route_t *nav_route(void) { return &s_route; }

void nav_set_start(float s0) {
    portENTER_CRITICAL(&s_lock);
    s_n.s_odo_m = s0; s_n.s_m = s0; s_n.progress_known = true; s_started = true;
    loc_route1d_set_start(&s_est, s0, 0.05f, (uint32_t)(esp_timer_get_time() / 1000));
    portEXIT_CRITICAL(&s_lock);
}

void nav_clear_start(void) {
    portENTER_CRITICAL(&s_lock);
    s_n.progress_known = false; s_started = false;
    s_n.fusion = LOC_LOST; s_n.est_ms = 0;
    portEXIT_CRITICAL(&s_lock);
}

void nav_update(int64_t now_us, float dt_s) {
    int64_t l = encoder_count(ENC_L), r = encoder_count(ENC_R);
    int64_t dl = l - s_prev_l, dr = r - s_prev_r;
    s_prev_l = l; s_prev_r = r;
    float vl = (float)dl * s_m_per_count / dt_s, vr = (float)dr * s_m_per_count / dt_s;
    uint32_t now_ms = (uint32_t)(now_us / 1000);

    portENTER_CRITICAL(&s_lock);
    s_n.v_l += CAR_SPEED_FILTER_ALPHA * (vl - s_n.v_l);
    s_n.v_r += CAR_SPEED_FILTER_ALPHA * (vr - s_n.v_r);
    if (dl != 0 || dr != 0) { s_n.last_move_us = now_us; s_zero_periods = 0; }
    else if (s_zero_periods < 100) s_zero_periods++;
    s_n.stationary = s_zero_periods >= 3;
    if (s_started) {
        float ds = 0.5f * (float)(dl + dr) * s_m_per_count;
        s_n.s_odo_m += ds;
        loc_route1d_odometry(&s_est, ds, now_ms);
        loc_route1d_est_t e;
        loc_route1d_estimate(&s_est, now_ms, &e);
        s_n.fusion = (int)e.validity;
        s_n.sigma_s_m = e.sigma_s_m;
        s_n.s_est_m = e.s_m;
        s_n.est_ms = now_ms ? now_ms : 1u;
        /* ranges refine s only while the estimator vouches for it; otherwise encoders alone */
        s_n.s_m = (e.validity == LOC_VALID) ? e.s_m : s_n.s_odo_m;
    }
    portEXIT_CRITICAL(&s_lock);
}

void nav_get(nav_state_t *out) {
    portENTER_CRITICAL(&s_lock);
    *out = s_n;
    portEXIT_CRITICAL(&s_lock);
}

void nav_on_range_mm(uint32_t range_mm) {
    float r = (float)range_mm / 1000.0f, s_odo;
    bool started;
    portENTER_CRITICAL(&s_lock);
    started = s_started;
    s_odo = s_n.s_odo_m;
    if (s_started) loc_route1d_range(&s_est, r - s_ref.bias_m, (uint32_t)(esp_timer_get_time() / 1000));
    portEXIT_CRITICAL(&s_lock);
    if (started) cal_on_range(s_odo, r); /* raw range: the fit estimates the bias itself */
}

void nav_on_position(float s_m, uint32_t age_ms) {
    uint32_t now_ms = (uint32_t)(esp_timer_get_time() / 1000);
    portENTER_CRITICAL(&s_lock);
    /* the car kept moving while the estimate travelled */
    float s = s_m + 0.5f * (s_n.v_l + s_n.v_r) * (float)age_ms * 1e-3f;
    if (!s_started) {
        s_n.s_odo_m = s; s_n.s_m = s; s_n.progress_known = true; s_started = true;
        loc_route1d_set_start(&s_est, s, 0.05f, now_ms);
    } else {
        s_n.s_odo_m += CAR_POS_GAIN * (s - s_n.s_odo_m);
    }
    portEXIT_CRITICAL(&s_lock);
}
