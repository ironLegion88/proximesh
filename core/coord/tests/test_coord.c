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

/* ------------------------------------------------- coordinator harness */

#define MAXO 512
typedef struct {
    pm_coord_t c;
    uint32_t now, boot_ms, step;
    uint16_t nvs_epoch;
    pm_holder_rec_t nvs;
    pm_coord_out_t o[MAXO];
    int n;
    uint8_t last_holder;
    bool cleared;
} H;

static void h_clear(H *h) { h->n = 0; }

/* Persist then pop, checking the persist-before-send gate and the S3/S4/S8 monitors. */
static void h_drain(H *h) {
    pm_holder_rec_t r;
    pm_coord_out_t o;
    if (pm_coord_persist_pending(&h->c, &r)) {
        CHECK(!pm_coord_pop(&h->c, &o), "output left before the holder record was stored");
        h->nvs = r;
        pm_coord_persist_done(&h->c);
    }
    int frees = 0, clears = 0;
    while (pm_coord_pop(&h->c, &o)) {
        if (o.kind == PM_CO_GRANT)
            CHECK(h->now - h->boot_ms >= T.t_grace_ms, "S4: grant within T_grace");
        if (o.kind == PM_CO_CLEARANCE) { clears++; h->cleared = true; }
        if (o.kind == PM_CO_EVENT && o.u.event.code == PM_EV_STATE && o.u.event.b == PM_ZS_FREE) {
            frees++;
            CHECK(o.u.event.a != PM_ZS_GRANTED, "S8: GRANTED went straight to FREE");
        }
        if (o.kind == PM_CO_EVENT &&
            (o.u.event.code == PM_EV_GRANT_NEW || o.u.event.code == PM_EV_GRANT_EVAC)) {
            CHECK(h->last_holder == 0 || o.u.event.mobile == h->last_holder || h->cleared,
                  "S3: grant to another holder without CLEARANCE");
            h->last_holder = o.u.event.mobile;
            h->cleared = false;
        }
        if (h->n < MAXO) h->o[h->n++] = o;
    }
    CHECK(frees == clears, "every transition to FREE emits CLEARANCE (%d vs %d)", frees, clears);
}

static void h_boot(H *h, uint32_t now) {
    h->nvs_epoch++;
    h->now = now;
    h->boot_ms = now;
    pm_coord_init(&h->c, &T, &G, h->nvs_epoch, &h->nvs, now);
    h_clear(h);
    h_drain(h);
}

/* Run for ms in 50 ms steps, feeding estimates every 150 ms (NULL = none). */
static void h_run(H *h, uint32_t ms, const pm_est_t *car, const pm_est_t *ugv) {
    h_clear(h);
    for (uint32_t t = 0; t < ms; t += 50) {
        h->now += 50;
        if (++h->step % 3 == 0) {
            if (car) pm_coord_on_estimate(&h->c, h->now, CAR, car);
            if (ugv) pm_coord_on_estimate(&h->c, h->now, UGV, ugv);
        }
        pm_coord_tick(&h->c, h->now);
        h_drain(h);
    }
}

static const pm_coord_out_t *h_last(const H *h, uint8_t kind) {
    for (int i = h->n - 1; i >= 0; i--)
        if (h->o[i].kind == kind) return &h->o[i];
    return NULL;
}
static const pm_coord_out_t *h_event(const H *h, uint8_t code) {
    for (int i = h->n - 1; i >= 0; i--)
        if (h->o[i].kind == PM_CO_EVENT && h->o[i].u.event.code == code) return &h->o[i];
    return NULL;
}
static const pm_coord_out_t *h_alert(const H *h, uint8_t code) {
    for (int i = h->n - 1; i >= 0; i--)
        if (h->o[i].kind == PM_CO_ALERT && h->o[i].u.alert.code == code) return &h->o[i];
    return NULL;
}

static void h_request_age(H *h, uint8_t src, uint32_t req, uint32_t held, pm_pose_sum p, uint16_t age,
                          uint8_t hop) {
    pm_zone_request m;
    memset(&m, 0, sizeof m);
    m.req_id = req;
    m.vehicle = src;
    m.zone = ZONE;
    m.held_lease = held;
    m.pose = p;
    m.req_expiry_ms = 2000;
    pm_rx_t rx = {src, hop, age};
    h_clear(h);
    pm_coord_on_request(&h->c, h->now, &rx, &m);
    h_drain(h);
}
static void h_request(H *h, uint8_t src, uint32_t req, uint32_t held, pm_pose_sum p) {
    h_request_age(h, src, req, held, p, 0, 0);
}
static void h_renew(H *h, uint8_t src, uint32_t req, uint32_t held, pm_pose_sum p) {
    pm_zone_renew m;
    memset(&m, 0, sizeof m);
    m.req_id = req;
    m.held_lease = held;
    m.pose = p;
    pm_rx_t rx = rx_from(src);
    h_clear(h);
    pm_coord_on_renew(&h->c, h->now, &rx, &m);
    h_drain(h);
}
static void h_release(H *h, uint8_t src, uint32_t lease, pm_pose_sum p) {
    pm_zone_release m;
    memset(&m, 0, sizeof m);
    m.lease_id = lease;
    m.reason = PM_REL_EXITED;
    m.pose = p;
    pm_rx_t rx = rx_from(src);
    h_clear(h);
    pm_coord_on_release(&h->c, h->now, &rx, &m);
    h_drain(h);
}
static void h_opclear(H *h) {
    h_clear(h);
    pm_coord_operator_clear(&h->c, h->now);
    h_drain(h);
}

static bool h_transition(const H *h, uint8_t from, uint8_t to) {
    for (int i = 0; i < h->n; i++)
        if (h->o[i].kind == PM_CO_EVENT && h->o[i].u.event.code == PM_EV_STATE &&
            h->o[i].u.event.a == from && h->o[i].u.event.b == to)
            return true;
    return false;
}
static uint8_t ack_status(const H *h) {
    const pm_coord_out_t *a = h_last(h, PM_CO_ACK);
    return a ? a->u.ack.status : 0xEE;
}
static uint8_t clr_basis(const H *h) {
    const pm_coord_out_t *c = h_last(h, PM_CO_CLEARANCE);
    return c ? c->u.clearance.basis : 0xEE;
}
static uint8_t ev_a(const H *h, uint8_t code) {
    const pm_coord_out_t *e = h_event(h, code);
    return e ? e->u.event.a : 0xEE;
}
static uint8_t wait_reason(const H *h) {
    const pm_coord_out_t *w = h_last(h, PM_CO_WAIT);
    return w ? w->u.wait.reason : 0xEE;
}

static const pm_est_t *CAR_OUT, *UGV_OUT;
static pm_est_t car_out_e, ugv_out_e, car_in_e, ugv_in_e, car_beyond_e;

/* Boot, both mobiles confirmed outside, through BOOT_GRACE to FREE. */
static void h_to_free(H *h) {
    memset(h, 0, sizeof *h);
    h->nvs_epoch = 2;
    h_boot(h, 1000);
    h_run(h, T.t_grace_ms + 100, CAR_OUT, UGV_OUT);
    CHECK(h->c.state == PM_ZS_FREE, "reached FREE (state %s)", pm_zone_state_name(h->c.state));
}

/* FREE, then the car holds a fresh lease. Returns the lease. */
static uint32_t h_car_granted(H *h, uint32_t req) {
    h_to_free(h);
    h_request(h, CAR, req, NONE, pose_car(0));
    const pm_coord_out_t *g = h_last(h, PM_CO_GRANT);
    CHECK(g != NULL && h->c.state == PM_ZS_GRANTED, "car granted");
    return g ? g->u.grant.lease_id : 0;
}

/* ---------------------------------------------------- coordinator tests */

static void test_boot_grace_to_free(void) {
    H h;
    memset(&h, 0, sizeof h);
    h.nvs_epoch = 2;
    h_boot(&h, 1000);
    CHECK(h.c.state == PM_ZS_BOOT_GRACE && h.c.epoch == 3, "boot in BOOT_GRACE, epoch 3");
    h_run(&h, 1000, CAR_OUT, UGV_OUT);
    h_request(&h, CAR, 0x100, NONE, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_BOOT_GRACE && !h_last(&h, PM_CO_GRANT), "S4: WAIT BOOT_GRACE");
    h_renew(&h, CAR, 0x101, 0x30001, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_BOOT_GRACE, "RENEW in BOOT_GRACE waits");
    h_run(&h, 1000 + T.t_grace_ms - h.now - 100, CAR_OUT, UGV_OUT);
    CHECK(h.c.state == PM_ZS_BOOT_GRACE, "still BOOT_GRACE before T_grace");
    h_run(&h, 200, CAR_OUT, UGV_OUT);
    const pm_coord_out_t *c = h_last(&h, PM_CO_CLEARANCE);
    CHECK(h.c.state == PM_ZS_FREE && c && c->u.clearance.basis == PM_CLR_RESTART_POSITION &&
              c->u.clearance.lease_id == NONE,
          "BOOT_GRACE -> FREE with restart clearance");
}

static void test_boot_grace_unconfirmed_operator(void) {
    H h;
    memset(&h, 0, sizeof h);
    h.nvs_epoch = 2;
    h_boot(&h, 1000);
    h_opclear(&h);
    CHECK(h.c.state == PM_ZS_BOOT_GRACE && h_event(&h, PM_EV_OPERATOR_CLEAR) &&
              ev_a(&h, PM_EV_OPERATOR_CLEAR) == 0,
          "OPERATOR_CLEAR ignored in BOOT_GRACE");
    h_run(&h, T.t_grace_ms + 100, CAR_OUT, NULL); /* UGV never reports */
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "UGV unconfirmed: BOOT_GRACE -> UNCERTAIN");
    h_request(&h, CAR, 0x110, NONE, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "no grant in UNCERTAIN");
    h_opclear(&h);
    const pm_coord_out_t *c = h_last(&h, PM_CO_CLEARANCE);
    CHECK(h.c.state == PM_ZS_FREE && c && c->u.clearance.basis == PM_CLR_OPERATOR, "OPERATOR clearance");
    h_request(&h, CAR, 0x111, NONE, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "FREE but UGV unknown: no grant");
}

static void test_grant_release_cycle(void) {
    H h;
    h_to_free(&h);
    /* Persist-before-send gate, without the harness. */
    pm_zone_request m;
    memset(&m, 0, sizeof m);
    m.req_id = 0x200;
    m.vehicle = CAR;
    m.zone = ZONE;
    m.pose = pose_car(0);
    pm_rx_t rx = rx_from(CAR);
    pm_coord_on_request(&h.c, h.now, &rx, &m);
    pm_holder_rec_t rec;
    pm_coord_out_t o;
    CHECK(pm_coord_persist_pending(&h.c, &rec) && rec.holder == CAR && rec.prev == NONE &&
              PM_LEASE_EPOCH(rec.cur) == 3,
          "record (car, NONE, L1) pending");
    CHECK(!pm_coord_pop(&h.c, &o), "GRANT held back until the record is stored");
    h_clear(&h);
    h_drain(&h);
    const pm_coord_out_t *g = h_last(&h, PM_CO_GRANT);
    CHECK(g && g->dst == CAR && g->u.grant.req_id == 0x200 && g->u.grant.lease_id == rec.cur &&
              g->u.grant.lease_ms == T.lease_ms && g->u.grant.enter_by_ms == T.t_enter_ms,
          "GRANT fields");
    CHECK(h.nvs.holder == CAR && h.nvs.cur == rec.cur, "record stored");
    uint32_t l1 = rec.cur;
    h_run(&h, 300, CAR_OUT, UGV_OUT);
    const pm_coord_out_t *s = h_last(&h, PM_CO_STATUS);
    CHECK(s && s->u.status.zone_state == PM_ZS_GRANTED && s->u.status.holder == CAR &&
              s->u.status.lease_id == l1 && s->u.status.run_enable == 1 &&
              s->u.status.lease_remaining_ms > 7000,
          "heartbeat names the holder and lease");
    h_run(&h, 1000, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_GRANTED && !h.c.intrusion, "holder inside is not an intrusion");
    h_release(&h, CAR, l1, pose_car(3300));
    const pm_coord_out_t *a = h_last(&h, PM_CO_ACK);
    CHECK(a && a->u.ack.status == PM_ACK_OK && a->u.ack.acked_type == PM_T_ZONE_RELEASE &&
              a->u.ack.acked_id == PM_LEASE_CTR(l1) && a->u.ack.epoch == 3 && a->dst == CAR,
          "RELEASE ACK names the lease");
    CHECK(h.c.state == PM_ZS_CLEARING, "GRANTED -> CLEARING");
    h_run(&h, 150, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_CLEARING, "one estimate is not a confirmation");
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    const pm_coord_out_t *c = h_last(&h, PM_CO_CLEARANCE);
    CHECK(h.c.state == PM_ZS_FREE && c && c->u.clearance.basis == PM_CLR_RELEASE_POSITION &&
              c->u.clearance.lease_id == l1 && h.nvs.holder == 0,
          "CLEARING -> FREE: clearance names the lease, record erased");
}

static void test_wait_reasons(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x300);
    h_request(&h, UGV, 0x900, NONE, pose_ugv(0));
    const pm_coord_out_t *w = h_last(&h, PM_CO_WAIT);
    CHECK(w && w->u.wait.reason == PM_WAIT_GRANTED_OTHER && w->u.wait.queue_pos == 1 &&
              w->u.wait.req_id == 0x900,
          "GRANTED_OTHER, queued");
    h_release(&h, CAR, l1, pose_car(5000));
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE, "freed");
    h_request(&h, CAR, 0x301, NONE, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_QUEUE, "FIFO: car behind the queued UGV");
    h_request(&h, UGV, 0x901, NONE, pose_ugv(0));
    CHECK(h_last(&h, PM_CO_GRANT) != NULL, "queue head granted");

    h_to_free(&h);
    h_run(&h, 600, NULL, UGV_OUT); /* car estimate goes stale */
    h_request(&h, CAR, 0x302, NONE, pose_lost());
    CHECK(wait_reason(&h) == PM_WAIT_REQUESTER_POSE_INVALID, "REQUESTER_POSE_INVALID");
    h_to_free(&h);
    h_run(&h, 600, CAR_OUT, NULL); /* UGV stale */
    h_request(&h, CAR, 0x303, NONE, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "other mobile unknown");
    h_to_free(&h);
    h_run(&h, 300, CAR_OUT, &ugv_in_e);
    CHECK(h.c.intrusion && h_alert(&h, PM_ALERT_INTRUSION) &&
              h_alert(&h, PM_ALERT_INTRUSION)->u.alert.mobile == UGV,
          "INTRUSION alert");
    h_request(&h, CAR, 0x304, NONE, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_INTRUSION, "INTRUSION inhibits grants");
    h_run(&h, 600, CAR_OUT, UGV_OUT);
    CHECK(!h.c.intrusion && h_event(&h, PM_EV_INTRUSION_CLEAR), "INTRUSION clears on confirmation");
    h_request(&h, CAR, 0x305, NONE, pose_car(0));
    CHECK(h_last(&h, PM_CO_GRANT) != NULL, "grant after intrusion cleared");
}

/* X-09: a duplicate REQUEST repeats the original GRANT only while its lease is outstanding. */
static void test_duplicate_request(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x400);
    pm_zone_grant g1 = h_last(&h, PM_CO_GRANT)->u.grant;
    uint16_t ctr = h.c.lease_ctr;
    h_run(&h, 500, CAR_OUT, UGV_OUT);
    h_request(&h, CAR, 0x400, NONE, pose_car(0));
    const pm_coord_out_t *g = h_last(&h, PM_CO_GRANT);
    CHECK(g && g->u.grant.req_id == g1.req_id && g->u.grant.lease_id == g1.lease_id &&
              g->u.grant.lease_ms == g1.lease_ms && g->u.grant.enter_by_ms == g1.enter_by_ms &&
              g->u.grant.must_exit_by_ms == g1.must_exit_by_ms && h_event(&h, PM_EV_GRANT_RESEND),
          "duplicate gets the original GRANT unchanged");
    CHECK(h.c.lease_ctr == ctr && h.nvs.cur == l1, "no new lease for a duplicate");
    h_renew(&h, CAR, 0x401, l1, pose_car(2500));
    CHECK(h_last(&h, PM_CO_GRANT) && h_last(&h, PM_CO_GRANT)->u.grant.lease_id == l1, "renewal keeps lease_id");
    h_request(&h, CAR, 0x400, NONE, pose_car(2500));
    g = h_last(&h, PM_CO_GRANT);
    CHECK(g && g->u.grant.lease_id == l1 && g->u.grant.lease_ms == g1.lease_ms,
          "re-send after renewal is still the original GRANT");
    h_release(&h, CAR, l1, pose_car(5000));
    h_request(&h, CAR, 0x400, NONE, pose_car(5000));
    CHECK(!h_last(&h, PM_CO_GRANT) && !h_last(&h, PM_CO_WAIT) && h_event(&h, PM_EV_DROP_DUP),
          "duplicate after RELEASE dropped");
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE, "freed");
    h_request(&h, CAR, 0x400, NONE, pose_car(5000));
    CHECK(!h_last(&h, PM_CO_GRANT) && h.c.state == PM_ZS_FREE, "duplicate after CLEARANCE never revives");
    h_request(&h, UGV, 0x910, NONE, pose_ugv(0));
    CHECK(h_last(&h, PM_CO_GRANT) && h.c.rec.holder == UGV, "UGV granted after clearance");
    h_request(&h, CAR, 0x400, NONE, pose_car(5000));
    CHECK(!h_last(&h, PM_CO_GRANT) && h.c.rec.holder == UGV, "late duplicate REQUEST after grant to UGV");
    h_renew(&h, CAR, 0x401, l1, pose_car(5000));
    CHECK(wait_reason(&h) == PM_WAIT_GRANTED_OTHER && h.c.rec.holder == UGV,
          "late duplicate RENEW after grant to UGV");
    h_request_age(&h, CAR, 0x400, NONE, pose_car(5000), 1995, 0);
    CHECK(h_event(&h, PM_EV_DROP_STALE) && !h_last(&h, PM_CO_GRANT), "aged duplicate dropped as stale");
}

/* X-01: a stale RELEASE or held_lease = NONE request after the same holder's re-grant. */
static void test_stale_release_after_regrant(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x500);
    h_run(&h, 500, &car_in_e, UGV_OUT);
    h_release(&h, CAR, l1, pose_car(5000));
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE, "first lease cleared");
    h_request(&h, CAR, 0x501, NONE, pose_car(0));
    const pm_coord_out_t *g = h_last(&h, PM_CO_GRANT);
    uint32_t l2 = g ? g->u.grant.lease_id : 0;
    CHECK(l2 && l2 != l1 && h.nvs.holder == CAR && h.nvs.cur == l2, "same holder re-granted");
    h_run(&h, 150, CAR_OUT, UGV_OUT);
    h_release(&h, CAR, l1, pose_car(0)); /* stale or duplicated RELEASE(L1) */
    const pm_coord_out_t *a = h_last(&h, PM_CO_ACK);
    CHECK(a && a->u.ack.status == PM_ACK_IGNORED && a->u.ack.acked_id == PM_LEASE_CTR(l1),
          "stale RELEASE ACKed as IGNORED");
    CHECK(h.c.state == PM_ZS_GRANTED && h.c.rec.cur == l2 && h_event(&h, PM_EV_RELEASE_IGNORED),
          "stale RELEASE does not end the current lease");
    h_request(&h, CAR, 0x4FF, NONE, pose_car(0)); /* stale held_lease = NONE request */
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN && h.c.state == PM_ZS_GRANTED &&
              h.c.rec.cur == l2,
          "NONE is not a release in GRANTED");
    h_request(&h, CAR, 0x502, l2, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN && h.c.rec.cur == l2,
          "holder's new REQUEST while GRANTED gets WAIT");
    h_release(&h, UGV, l2, pose_ugv(0));
    CHECK(ack_status(&h) == PM_ACK_IGNORED && h.c.state == PM_ZS_GRANTED,
          "RELEASE from a non-holder ignored");
    h_release(&h, CAR, NONE, pose_car(0));
    CHECK(ack_status(&h) == PM_ACK_IGNORED && h.c.state == PM_ZS_GRANTED,
          "RELEASE(NONE) ignored");
    h_request(&h, UGV, 0x920, NONE, pose_ugv(0));
    CHECK(wait_reason(&h) == PM_WAIT_GRANTED_OTHER, "UGV still waits: S1");
    h_release(&h, CAR, l2, pose_car(0));
    CHECK(ack_status(&h) == PM_ACK_OK && h.c.state == PM_ZS_FREE && clr_basis(&h) == PM_CLR_RELEASE_POSITION,
          "the current lease releases; the car is already confirmed outside");
}

/* S8: lease expiry never frees the zone. */
static void test_expiry(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x600);
    h_run(&h, T.lease_ms + T.drift_ms - 100, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_GRANTED, "lease outstanding until D + drift");
    h_run(&h, 200, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN && h_alert(&h, PM_ALERT_STUCK_IN_ZONE) &&
              !h_last(&h, PM_CO_CLEARANCE),
          "expiry -> UNCERTAIN, no clearance");
    h_run(&h, 2000, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "position alone does not free the zone");
    h_release(&h, CAR, l1, pose_car(5000));
    CHECK(ack_status(&h) == PM_ACK_OK && h.c.state == PM_ZS_FREE &&
              clr_basis(&h) == PM_CLR_RELEASE_POSITION,
          "UNCERTAIN -> FREE by RELEASE + K positions");
}

static void test_evacuation(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x700);
    h_run(&h, T.lease_ms + T.drift_ms + 100, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "stuck holder");
    h_renew(&h, CAR, 0x701, l1, pose_car(2500));
    const pm_coord_out_t *g = h_last(&h, PM_CO_GRANT);
    uint32_t l2 = g ? g->u.grant.lease_id : 0;
    CHECK(g && l2 != l1 && g->u.grant.req_id == 0x701 && h_event(&h, PM_EV_GRANT_EVAC) &&
              h.c.state == PM_ZS_GRANTED,
          "evacuation lease has a new lease_id");
    CHECK(h.nvs.holder == CAR && h.nvs.prev == l1 && h.nvs.cur == l2, "record (car, L1, L2)");
    h_renew(&h, CAR, 0x702, l1, pose_car(2500)); /* evacuation GRANT was lost */
    g = h_last(&h, PM_CO_GRANT);
    CHECK(g && g->u.grant.lease_id == l2 && h.nvs.prev == l1 && h.nvs.cur == l2,
          "prev slot renews the current lease");
    h_release(&h, CAR, l1, pose_car(2500));
    CHECK(ack_status(&h) == PM_ACK_IGNORED && h.c.state == PM_ZS_GRANTED,
          "in GRANTED only cur releases");
    h_renew(&h, CAR, 0x703, l2, pose_car(2500));
    CHECK(h_last(&h, PM_CO_GRANT) && h.nvs.prev == l2 && h.nvs.cur == l2, "renewal presenting cur");
    h_renew(&h, CAR, 0x704, l1, pose_car(2500));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "a lease outside the record never matches");
    h_renew(&h, CAR, 0x705, NONE, pose_car(2500));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "NONE never matches");
    /* Evacuation by REQUEST is remembered like any granted request. */
    h_run(&h, T.lease_ms + T.drift_ms + 100, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "stuck again");
    h_request(&h, CAR, 0x706, l2, pose_car(2500));
    g = h_last(&h, PM_CO_GRANT);
    uint32_t l3 = g ? g->u.grant.lease_id : 0;
    CHECK(l3 && l3 != l2 && h.nvs.prev == l2 && h.nvs.cur == l3, "evacuation by REQUEST");
    h_request(&h, CAR, 0x706, l2, pose_car(2500));
    CHECK(h_last(&h, PM_CO_GRANT) && h_last(&h, PM_CO_GRANT)->u.grant.lease_id == l3,
          "duplicate evacuation REQUEST re-sent unchanged");
    h_release(&h, CAR, l3, pose_car(3300));
    CHECK(h.c.state == PM_ZS_CLEARING, "evacuated holder releases");
}

static void test_holder_predicate(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x800);
    h_run(&h, T.lease_ms + T.drift_ms + 100, &car_in_e, UGV_OUT);
    h_run(&h, 300, &car_in_e, &ugv_in_e);
    CHECK(h.c.intrusion, "UGV intrudes");
    h_renew(&h, CAR, 0x801, l1, pose_car(2500));
    CHECK(wait_reason(&h) == PM_WAIT_INTRUSION, "no evacuation while another mobile is inside");
    h_run(&h, 600, &car_in_e, UGV_OUT);
    CHECK(!h.c.intrusion, "intrusion cleared");
    h_run(&h, 600, NULL, UGV_OUT);
    h_renew(&h, CAR, 0x802, l1, pose_lost());
    CHECK(wait_reason(&h) == PM_WAIT_REQUESTER_POSE_INVALID, "holder must be locatable");
    h_run(&h, 600, &car_in_e, NULL);
    h_renew(&h, CAR, 0x803, l1, pose_car(2500));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "stale other mobile counts as inside");
    h_renew(&h, UGV, 0x804, l1, pose_ugv(0));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN && h.c.state == PM_ZS_UNCERTAIN,
          "non-holder cannot evacuate");
    pm_coord_set_inputs_healthy(&h.c, false);
    h_run(&h, 300, &car_in_e, UGV_OUT);
    h_renew(&h, CAR, 0x805, l1, pose_car(2500));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "unhealthy inputs: no grant");
    CHECK(h_last(&h, PM_CO_STATUS) == NULL || 1, "status checked below");
    h_run(&h, 300, &car_in_e, UGV_OUT);
    CHECK(h_last(&h, PM_CO_STATUS) && h_last(&h, PM_CO_STATUS)->u.status.run_enable == 0,
          "unhealthy inputs: run_enable 0");
    pm_coord_set_inputs_healthy(&h.c, true);
    h_renew(&h, CAR, 0x806, l1, pose_car(2500));
    CHECK(h_last(&h, PM_CO_GRANT) != NULL, "evacuation once healthy");
}

/* Crash after storing the record but before the GRANT left; lost evacuation GRANT and a second restart. */
static void test_restarts(void) {
    H h;
    h_to_free(&h);
    pm_zone_request m;
    memset(&m, 0, sizeof m);
    m.req_id = 0xA00;
    m.vehicle = CAR;
    m.zone = ZONE;
    m.pose = pose_car(0);
    pm_rx_t rx = rx_from(CAR);
    pm_coord_on_request(&h.c, h.now, &rx, &m);
    pm_holder_rec_t rec;
    CHECK(pm_coord_persist_pending(&h.c, &rec), "record pending");
    h.nvs = rec; /* stored, then the coordinator dies: the GRANT never leaves */
    uint32_t l1 = rec.cur;
    h_boot(&h, h.now + 500);
    CHECK(h.c.state == PM_ZS_BOOT_GRACE && h.c.rec.holder == CAR && h.c.rec.cur == l1,
          "record survives the restart");
    h_request(&h, CAR, 0xA00, NONE, pose_car(0));
    CHECK(wait_reason(&h) == PM_WAIT_BOOT_GRACE, "old request in BOOT_GRACE");
    h_run(&h, T.t_grace_ms + 100, CAR_OUT, UGV_OUT);
    const pm_coord_out_t *c = h_last(&h, PM_CO_CLEARANCE);
    CHECK(h.c.state == PM_ZS_FREE && c && c->u.clearance.basis == PM_CLR_RESTART_POSITION &&
              c->u.clearance.lease_id == l1 && h.nvs.holder == 0,
          "restart clearance names the recorded lease");

    /* Holder stuck inside, evacuation record stored, crash before the GRANT. */
    l1 = h_car_granted(&h, 0xA10);
    h_run(&h, T.lease_ms + T.drift_ms + 100, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "stuck");
    memset(&m, 0, sizeof m);
    m.req_id = 0xA11;
    m.vehicle = CAR;
    m.zone = ZONE;
    m.held_lease = l1;
    m.pose = pose_car(2500);
    pm_coord_on_request(&h.c, h.now, &rx, &m);
    CHECK(pm_coord_persist_pending(&h.c, &rec) && rec.prev == l1 && rec.cur != l1, "evacuation record");
    h.nvs = rec;
    uint32_t l2 = rec.cur;
    h_boot(&h, h.now + 300); /* first restart; GRANT(L2) lost */
    h_run(&h, T.t_grace_ms + 100, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "holder inside: BOOT_GRACE -> UNCERTAIN");
    memset(&m, 0, sizeof m);
    m.req_id = 0xA12;
    m.vehicle = CAR;
    m.zone = ZONE;
    m.held_lease = l1; /* the car never saw L2 */
    m.pose = pose_car(2500);
    pm_coord_on_request(&h.c, h.now, &rx, &m);
    CHECK(pm_coord_persist_pending(&h.c, &rec) && rec.prev == l1 && rec.cur != l2 &&
              PM_LEASE_EPOCH(rec.cur) == h.c.epoch,
          "prev slot matches after restart");
    h.nvs = rec;
    uint32_t l3 = rec.cur;
    h_boot(&h, h.now + 300); /* second restart; GRANT(L3) lost too */
    h_run(&h, T.t_grace_ms + 100, &car_in_e, UGV_OUT);
    h_request(&h, CAR, 0xA13, l1, pose_car(2500));
    const pm_coord_out_t *g = h_last(&h, PM_CO_GRANT);
    CHECK(g && g->u.grant.lease_id != l3 && h.nvs.prev == l1 && h_event(&h, PM_EV_GRANT_EVAC),
          "evacuation after a second restart");
    h_request(&h, CAR, 0xA14, l2, pose_car(2500));
    CHECK(!h_last(&h, PM_CO_GRANT), "a lease outside the record never matches");

    /* RELEASE during BOOT_GRACE counts once the zone is UNCERTAIN. */
    l1 = h_car_granted(&h, 0xA20);
    h_boot(&h, h.now + 100);
    h_release(&h, CAR, l1, pose_car(5000));
    CHECK(ack_status(&h) == PM_ACK_OK && h.c.state == PM_ZS_BOOT_GRACE,
          "RELEASE of a recorded lease in BOOT_GRACE");
    h_run(&h, T.t_grace_ms + 100, &car_beyond_e, NULL);
    CHECK(h_transition(&h, PM_ZS_BOOT_GRACE, PM_ZS_UNCERTAIN) &&
              h_transition(&h, PM_ZS_UNCERTAIN, PM_ZS_FREE) && clr_basis(&h) == PM_CLR_RELEASE_POSITION,
          "UGV unknown: UNCERTAIN, then release + K positions frees it");
}

/* A controller reboot inside the zone: only a logged OPERATOR_CLEAR frees it. */
static void test_controller_reboot_inside(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0xB00);
    h_run(&h, 1000, &car_in_e, UGV_OUT);
    h_request(&h, CAR, 0xB01, NONE, pose_car(2500)); /* rebooted: no lease */
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN && h.c.state == PM_ZS_GRANTED, "GRANTED holds");
    h_run(&h, T.lease_ms + T.drift_ms, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "expired -> UNCERTAIN");
    h_request(&h, CAR, 0xB02, NONE, pose_car(2500));
    CHECK(h_event(&h, PM_EV_RELEASE_DECL) && wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN &&
              h.c.state == PM_ZS_UNCERTAIN,
          "NONE declared, but the car is inside");
    h_renew(&h, CAR, 0xB03, NONE, pose_car(2500));
    CHECK(!h_last(&h, PM_CO_GRANT), "no evacuation without a recorded lease");
    h_run(&h, 3000, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "stays UNCERTAIN");
    h_request(&h, UGV, 0xB10, NONE, pose_ugv(0));
    CHECK(wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "UGV waits");
    h_opclear(&h);
    const pm_coord_out_t *c = h_last(&h, PM_CO_CLEARANCE);
    CHECK(h.c.state == PM_ZS_FREE && c && c->u.clearance.basis == PM_CLR_OPERATOR &&
              c->u.clearance.lease_id == l1 && h_alert(&h, PM_ALERT_INTRUSION),
          "OPERATOR_CLEAR frees; the car inside is now an intruder");
    h_request(&h, UGV, 0xB11, NONE, pose_ugv(0));
    CHECK(wait_reason(&h) == PM_WAIT_INTRUSION, "no grant while the car is inside");
    h_run(&h, 600, CAR_OUT, UGV_OUT); /* operator moved the car out */
    h_request(&h, UGV, 0xB12, NONE, pose_ugv(0));
    CHECK(h_last(&h, PM_CO_GRANT) != NULL, "UGV granted after the car is confirmed outside");
}

static void test_clearing_paths(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0xC00);
    h_run(&h, 300, &car_in_e, UGV_OUT);
    h_release(&h, CAR, l1, pose_car(3300));
    h_run(&h, 600, NULL, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN && h_alert(&h, PM_ALERT_HOLDER_LOST), "holder lost -> UNCERTAIN");
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE, "release seen + K positions -> FREE");

    l1 = h_car_granted(&h, 0xC01);
    h_run(&h, 300, &car_in_e, UGV_OUT);
    h_release(&h, CAR, l1, pose_car(2500));
    h_run(&h, T.t_clear_ms - 100, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_CLEARING, "clearing window");
    h_run(&h, 200, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN && h_alert(&h, PM_ALERT_STUCK_IN_ZONE), "still inside -> UNCERTAIN");
    h_release(&h, CAR, l1, pose_car(2500));
    CHECK(ack_status(&h) == PM_ACK_OK, "retransmitted RELEASE ACKed");
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE, "freed after leaving");
    h_opclear(&h);
    CHECK(h.c.state == PM_ZS_FREE && ev_a(&h, PM_EV_OPERATOR_CLEAR) == 0,
          "OPERATOR_CLEAR ignored in FREE");
}

static void test_heartbeat_and_inputs(void) {
    H h;
    memset(&h, 0, sizeof h);
    h.nvs_epoch = 9;
    h_boot(&h, 0);
    h_run(&h, 1050, CAR_OUT, UGV_OUT);
    int n = 0;
    uint16_t seq = 0;
    bool mono = true;
    for (int i = 0; i < h.n; i++) {
        if (h.o[i].kind != PM_CO_STATUS) continue;
        mono = mono && h.o[i].u.status.hb_seq > seq;
        seq = h.o[i].u.status.hb_seq;
        n++;
    }
    CHECK(n == 7 && mono, "heartbeat every H with increasing hb_seq (%d)", n);
    const pm_coord_out_t *s = h_last(&h, PM_CO_STATUS);
    CHECK(s && s->u.status.epoch == 10 && s->u.status.zone_state == PM_ZS_BOOT_GRACE &&
              s->u.status.health_n == 2 && s->u.status.health[0].node == CAR &&
              s->u.status.health[0].health == PM_HEALTH_VALID && s->lifetime_ms == T.t_ctl_ms &&
              s->dst == PM_NODE_BROADCAST,
          "status fields");
    pm_coord_set_run_enable(&h.c, false);
    h_run(&h, 200, CAR_OUT, NULL);
    s = h_last(&h, PM_CO_STATUS);
    CHECK(s && s->u.status.run_enable == 0, "operator stop: run_enable 0");
    h_run(&h, 600, CAR_OUT, NULL);
    s = h_last(&h, PM_CO_STATUS);
    CHECK(s && s->u.status.health[1].health == PM_HEALTH_LOST, "stale UGV reported LOST");
}

static void test_invalid_and_stale(void) {
    H h;
    h_to_free(&h);
    pm_zone_request m;
    memset(&m, 0, sizeof m);
    m.req_id = 0xD00;
    m.vehicle = CAR;
    m.zone = ZONE + 1;
    m.pose = pose_car(0);
    pm_rx_t rx = rx_from(CAR);
    h_clear(&h);
    pm_coord_on_request(&h.c, h.now, &rx, &m);
    h_drain(&h);
    CHECK(h_event(&h, PM_EV_DROP_INVALID) && !h_last(&h, PM_CO_WAIT), "wrong zone dropped");
    m.zone = ZONE;
    m.vehicle = UGV;
    h_clear(&h);
    pm_coord_on_request(&h.c, h.now, &rx, &m);
    h_drain(&h);
    CHECK(h_event(&h, PM_EV_DROP_INVALID), "vehicle field must match the origin");
    h_request(&h, 9, 0xD01, NONE, pose_car(0));
    CHECK(h_event(&h, PM_EV_DROP_INVALID) && h.c.state == PM_ZS_FREE, "unregistered mobile dropped");
    h_release(&h, 9, 0x30001, pose_car(0));
    CHECK(ack_status(&h) == PM_ACK_IGNORED, "unregistered RELEASE ACKed IGNORED");
    h_request_age(&h, CAR, 0xD02, NONE, pose_car(0), 1991, 0); /* 1991 + 10 > 2000 */
    CHECK(h_event(&h, PM_EV_DROP_STALE) && !h_last(&h, PM_CO_GRANT), "u counts toward staleness");
    h_request_age(&h, CAR, 0xD03, NONE, pose_car(0), 1990, 0); /* exactly T_req */
    CHECK(h_last(&h, PM_CO_GRANT) != NULL, "a request at T_req is still valid");
}

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setup();
    car_out_e = car_at(0);
    ugv_out_e = ugv_at(0, 0);
    car_in_e = car_at(2500);
    ugv_in_e = ugv_at(2500, 0);
    car_beyond_e = car_at(5000);
    CAR_OUT = &car_out_e;
    UGV_OUT = &ugv_out_e;
    test_geometry();
    test_config_check();
    test_boot_grace_to_free();
    test_boot_grace_unconfirmed_operator();
    test_grant_release_cycle();
    test_wait_reasons();
    test_duplicate_request();
    test_stale_release_after_regrant();
    test_expiry();
    test_evacuation();
    test_holder_predicate();
    test_restarts();
    test_controller_reboot_inside();
    test_clearing_paths();
    test_heartbeat_and_inputs();
    test_invalid_and_stale();
    printf("%d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
