/* Calibration in place of the lane reference. See cal.h. */
#include "cal.h"

#include <inttypes.h>
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "car_config.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "loc.h"
#include "nav.h"
#include "nvs.h"

#define CAL_NVS_NAMESPACE "proximesh" /* shared with pm_espnow, car_link_mesh and uwb */
#define CAL_VERSION 1u
#define CAL_MAX_OBS 400
#define CAL_MIN_STEP_M 0.02f /* log a range only after this much travel: no pile-up while standing */
#define CAL_MARK_MIN_M 0.5f
#define CAL_SCALE_MIN 0.7f
#define CAL_SCALE_MAX 1.3f

static portMUX_TYPE s_mx = portMUX_INITIALIZER_UNLOCKED;
static loc_rcal_obs_t s_obs[CAL_MAX_OBS];
static uint16_t s_n;
static bool s_rec;
static float s_last_s;
static uint32_t s_full;
static float s_mark = 1.0f;  /* odometry rescale from `cal mark`, relative to the scale in use */
static bool s_have_fit;
static loc_rcal_result_t s_fit;
static float s_fit_scale;    /* odometry scale that goes with s_fit (absolute) */
static bool s_stored;        /* the applied reference came from NVS */

static int32_t mm(float m) { return (int32_t)lroundf(m * 1000.0f); }

void cal_on_range(float s_odo_m, float range_m) {
    portENTER_CRITICAL(&s_mx);
    if (s_rec && (s_n == 0 || fabsf(s_odo_m - s_last_s) >= CAL_MIN_STEP_M)) {
        if (s_n < CAL_MAX_OBS) {
            s_obs[s_n].s_m = s_odo_m;
            s_obs[s_n].range_m = range_m;
            s_n++;
            s_last_s = s_odo_m;
        } else {
            s_full++;
        }
    }
    portEXIT_CRITICAL(&s_mx);
}

static bool load(nav_ref_t *r) {
    nvs_handle_t h;
    if (nvs_open(CAL_NVS_NAMESPACE, NVS_READONLY, &h) != ESP_OK) return false;
    uint8_t v = 0;
    int32_t x, y, z, b, k;
    bool ok = nvs_get_u8(h, "cal_v", &v) == ESP_OK && v == CAL_VERSION && nvs_get_i32(h, "cal_x", &x) == ESP_OK &&
              nvs_get_i32(h, "cal_y", &y) == ESP_OK && nvs_get_i32(h, "cal_z", &z) == ESP_OK &&
              nvs_get_i32(h, "cal_b", &b) == ESP_OK && nvs_get_i32(h, "cal_k", &k) == ESP_OK;
    nvs_close(h);
    if (!ok) return false;
    r->anchor = (loc_pt3_t){x / 1000.0f, y / 1000.0f, z / 1000.0f};
    r->bias_m = b / 1000.0f;
    r->odo_scale = k / 1e6f;
    return r->odo_scale >= CAL_SCALE_MIN && r->odo_scale <= CAL_SCALE_MAX;
}

static int store(const nav_ref_t *r) {
    nvs_handle_t h;
    if (nvs_open(CAL_NVS_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) return -1;
    esp_err_t e = nvs_set_i32(h, "cal_x", mm(r->anchor.x));
    if (e == ESP_OK) e = nvs_set_i32(h, "cal_y", mm(r->anchor.y));
    if (e == ESP_OK) e = nvs_set_i32(h, "cal_z", mm(r->anchor.z));
    if (e == ESP_OK) e = nvs_set_i32(h, "cal_b", mm(r->bias_m));
    if (e == ESP_OK) e = nvs_set_i32(h, "cal_k", (int32_t)lroundf(r->odo_scale * 1e6f));
    if (e == ESP_OK) e = nvs_set_u8(h, "cal_v", CAL_VERSION); /* last: marks the set complete */
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e == ESP_OK ? 0 : -1;
}

static nav_ref_t defaults(void) {
    nav_ref_t r = {{CAR_ROUTE_ANCHOR_X, CAR_ROUTE_ANCHOR_Y, CAR_ROUTE_ANCHOR_Z}, 0.0f, 1.0f};
    return r;
}

void cal_init(void) {
    nav_ref_t r;
    s_stored = load(&r);
    if (s_stored) nav_set_ref(&r);
}

static void print_ref(void) {
    nav_ref_t r;
    nav_get_ref(&r);
    printf("reference (%s): x=%.3f y=%.3f z=%.3f m bias=%.3f m odo_scale=%.4f\n",
           s_stored ? "calibrated, NVS" : "car_config.h placeholder", (double)r.anchor.x, (double)r.anchor.y,
           (double)r.anchor.z, (double)r.bias_m, (double)r.odo_scale);
}

static void print_fit(void) {
    const loc_rcal_result_t *f = &s_fit;
    printf("fit %s: x=%.3f m (sd %.3f) y=%.3f m ", loc_rcal_status_name(f->status), (double)f->anchor.x,
           (double)f->sd_x_m, (double)f->anchor.y);
    if (f->sd_y_m < 0.0f) printf("(on the lane line, offset not observable) ");
    else printf("(sd %.3f) ", (double)f->sd_y_m);
    printf("bias=%.3f m (sd %.3f) rms=%.3f m\n", (double)f->bias_m, (double)f->sd_b_m, (double)f->rms_m);
    printf("  samples used=%u rejected=%u off-route=%u, odo_scale=%.4f, iterations=%u\n", f->n_used, f->n_rejected,
           f->n_outside, (double)s_fit_scale, f->iterations);
    printf("  geometry: min |dh/ds|=%.2f, VALID possible on %.0f%% of the route\n", (double)f->min_drds,
           (double)(f->valid_frac * 100.0f));
    if (f->status == LOC_RCAL_OK && f->valid_frac < 0.8f)
        printf("  warning: the reference is too far off the lane line for a VALID estimate over most of the route;"
               " move it onto the lane extension, 1 to 2 m past the route end, and log again\n");
}

static int cmd_show(void) {
    print_ref();
    uint16_t n;
    float lo = 1e9f, hi = -1e9f;
    portENTER_CRITICAL(&s_mx);
    n = s_n;
    for (uint16_t i = 0; i < n; i++) {
        if (s_obs[i].s_m < lo) lo = s_obs[i].s_m;
        if (s_obs[i].s_m > hi) hi = s_obs[i].s_m;
    }
    portEXIT_CRITICAL(&s_mx);
    printf("log: %s, %u samples", s_rec ? "RECORDING" : "stopped", n);
    if (n) printf(" over s %.2f..%.2f m", (double)lo, (double)hi);
    if (s_full) printf(", %" PRIu32 " not logged (full)", s_full);
    if (s_mark != 1.0f) printf(", mark rescale %.4f", (double)s_mark);
    printf("\n");
    if (s_have_fit) print_fit();
    return 0;
}

static int cmd_start(void) {
    nav_state_t n;
    nav_get(&n);
    if (!n.progress_known) {
        printf("error: route progress unknown; put the car on the start mark and run `start 0` first\n");
        return 1;
    }
    portENTER_CRITICAL(&s_mx);
    s_n = 0;
    s_full = 0;
    s_rec = true;
    portEXIT_CRITICAL(&s_mx);
    s_mark = 1.0f;
    s_have_fit = false;
    printf("recording from s=%.3f m: push or drive the car slowly (<= 0.2 m/s) along the whole route, then"
           " `cal mark <s>` at a known floor mark (optional) and `cal solve`\n", (double)n.s_odo_m);
    return 0;
}

static int cmd_mark(const char *arg) {
    char *end = NULL;
    float s_true = strtof(arg, &end);
    nav_state_t n;
    nav_get(&n);
    if (!*arg || *end || n.s_odo_m < CAL_MARK_MIN_M) {
        printf("error: cal mark <s_m> at a floor mark at least %.1f m from the start (odometry s=%.3f m)\n",
               (double)CAL_MARK_MIN_M, (double)n.s_odo_m);
        return 1;
    }
    float k = s_true / n.s_odo_m;
    if (k < CAL_SCALE_MIN || k > CAL_SCALE_MAX) {
        printf("error: rescale %.3f is outside %.1f..%.1f; check the mark and the start\n", (double)k,
               (double)CAL_SCALE_MIN, (double)CAL_SCALE_MAX);
        return 1;
    }
    s_mark = k;
    printf("odometry rescale %.4f (odometry %.3f m at the %.3f m mark)\n", (double)k, (double)n.s_odo_m,
           (double)s_true);
    return 0;
}

static int cmd_solve(void) {
    static loc_rcal_obs_t obs[CAL_MAX_OBS]; /* snapshot: the fit runs outside the lock */
    uint16_t n;
    portENTER_CRITICAL(&s_mx);
    s_rec = false;
    n = s_n;
    memcpy(obs, s_obs, n * sizeof obs[0]);
    portEXIT_CRITICAL(&s_mx);
    for (uint16_t i = 0; i < n; i++) obs[i].s_m *= s_mark;
    nav_ref_t r;
    nav_get_ref(&r);
    loc_rcal_cfg_t c;
    loc_rcal_cfg_default(&c, r.anchor.z, CAR_ROUTE_TAG_Z);
    int64_t t0 = esp_timer_get_time();
    loc_route_cal_fit(nav_route(), obs, n, &c, &s_fit);
    s_fit_scale = r.odo_scale * s_mark;
    s_have_fit = true;
    printf("solved %u samples in %lld ms\n", n, (long long)((esp_timer_get_time() - t0) / 1000));
    print_fit();
    if (s_fit.status == LOC_RCAL_OK) printf("`cal save` stores and applies it\n");
    return s_fit.status == LOC_RCAL_OK ? 0 : 1;
}

static int cmd_save(void) {
    if (!s_have_fit || s_fit.status != LOC_RCAL_OK) {
        printf("error: no accepted fit; `cal solve` first\n");
        return 1;
    }
    nav_ref_t r = {s_fit.anchor, s_fit.bias_m, s_fit_scale};
    if (store(&r) != 0) {
        printf("error: NVS write failed; nothing applied\n");
        return 1;
    }
    nav_set_ref(&r);
    s_stored = true;
    s_mark = 1.0f;
    print_ref();
    return 0;
}

static int cmd_clear(void) {
    nvs_handle_t h;
    if (nvs_open(CAL_NVS_NAMESPACE, NVS_READWRITE, &h) == ESP_OK) {
        nvs_erase_key(h, "cal_v"); /* the version key alone marks the set valid */
        nvs_commit(h);
        nvs_close(h);
    }
    nav_ref_t r = defaults();
    nav_set_ref(&r);
    s_stored = false;
    print_ref();
    return 0;
}

int cal_cli(int argc, char **argv) {
    if (argc == 1) return cmd_show();
    if (!strcmp(argv[1], "start")) return cmd_start();
    if (!strcmp(argv[1], "mark") && argc == 3) return cmd_mark(argv[2]);
    if (!strcmp(argv[1], "solve")) return cmd_solve();
    if (!strcmp(argv[1], "save")) return cmd_save();
    if (!strcmp(argv[1], "clear")) return cmd_clear();
    printf("error: cal | cal start | cal mark <s_m> | cal solve | cal save | cal clear\n");
    return 1;
}
