/* Host tests for core/coord: inflated occupancy (CRD-05), coordinator
 * transitions and the named scenarios of IF-COORDINATION 4.10 and CRD-03,
 * client lease handling (4.11) and an end-to-end X-01 interleaving. */
#include <stdio.h>
#include <string.h>

#include "pm_client.h"
#include "pm_coord.h"
#include "pm_stop.h"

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
              a->u.ack.acked_id == PM_LEASE_CTR(l1) && a->u.ack.epoch == 3 && a->dst == PM_NODE_BROADCAST,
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

/* ------------------------------------------------------------ client tests */

#define CMAX 32
typedef struct {
    pm_client_t c;
    uint32_t now;
    pm_client_out_t o[CMAX];
    int n;
} CH;

static void ch_init(CH *h, uint8_t vehicle, uint32_t nonce) {
    memset(h, 0, sizeof *h);
    pm_client_cfg_t cfg = {vehicle, ZONE, 1, 2, 0, 4000};
    h->now = 100;
    pm_client_init(&h->c, &T, &cfg, nonce, h->now);
    pm_pose_sum p = pose_car(0);
    pm_client_set_pose(&h->c, &p, h->now);
}
static void ch_drain(CH *h) {
    h->n = 0;
    pm_client_out_t o;
    while (pm_client_pop(&h->c, &o))
        if (h->n < CMAX) h->o[h->n++] = o;
}
static void ch_tick(CH *h, uint32_t dt) {
    h->now += dt;
    pm_client_tick(&h->c, h->now);
}
static void ch_status(CH *h, uint16_t epoch, uint16_t seq, uint8_t st, uint8_t holder, uint32_t lease,
                      uint8_t run, uint16_t age, uint8_t hop) {
    pm_zone_status s;
    memset(&s, 0, sizeof s);
    s.epoch = epoch;
    s.hb_seq = seq;
    s.zone_state = st;
    s.holder = holder;
    s.lease_id = lease;
    s.run_enable = run;
    pm_rx_t rx = {50, hop, age};
    pm_client_on_status(&h->c, h->now, &rx, &s);
}
static void ch_grant(CH *h, uint32_t req, uint32_t lease) {
    pm_zone_grant g = {req, lease, T.lease_ms, (uint16_t)T.t_enter_ms, T.lease_ms};
    pm_rx_t rx = {50, 0, 0};
    pm_client_on_grant(&h->c, h->now, &rx, &g);
}
static const pm_client_out_t *ch_last(const CH *h, uint8_t type) {
    for (int i = h->n - 1; i >= 0; i--)
        if (h->o[i].type == type) return &h->o[i];
    return NULL;
}

static void test_client_cycle(void) {
    CH h;
    ch_init(&h, CAR, 0x1000);
    uint32_t L = PM_LEASE_MAKE(3, 1);
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    pm_client_request(&h.c, h.now);
    ch_drain(&h);
    const pm_client_out_t *r = ch_last(&h, PM_T_ZONE_REQUEST);
    uint32_t t0 = h.now;
    CHECK(r && r->u.request.req_id == 0x1000 && r->u.request.held_lease == NONE &&
              r->u.request.vehicle == CAR && r->u.request.zone == ZONE &&
              r->dst == PM_NODE_COORDINATOR && pm_client_phase(&h.c) == PM_CL_REQUESTING,
          "REQUEST sent");
    int sends = 0;
    for (int i = 0; i < 10; i++) { /* 1 s: N_r retransmissions with the same req_id */
        ch_tick(&h, 100);
        ch_drain(&h);
        r = ch_last(&h, PM_T_ZONE_REQUEST);
        if (r) {
            if (r->u.request.req_id == 0x1000) sends++;
            else break;
        }
    }
    CHECK(sends == T.n_r, "N_r retransmissions reuse req_id (%d)", sends);
    CHECK(r && r->u.request.req_id == 0x1001, "new attempt after t_retry uses a new req_id");
    uint32_t t1 = h.now;
    ch_tick(&h, 250);
    ch_grant(&h, 0x1000, L);
    CHECK(pm_client_phase(&h.c) == PM_CL_REQUESTING, "GRANT for a superseded req_id ignored");
    ch_grant(&h, 0x1001, L);
    CHECK(pm_client_phase(&h.c) == PM_CL_HELD && pm_client_lease_remaining_ms(&h.c, h.now) ==
                                                     T.lease_ms - 250,
          "lease timed from the first send of the req_id");
    CHECK(t1 > t0, "sanity");
    CHECK(!pm_client_may_enter(&h.c, h.now), "no entry until the heartbeat names this vehicle");
    ch_status(&h, 3, 2, PM_ZS_GRANTED, UGV, L, 1, 0, 0);
    CHECK(!pm_client_may_enter(&h.c, h.now), "heartbeat names another holder");
    ch_status(&h, 3, 3, PM_ZS_GRANTED, CAR, L + 1, 1, 0, 0);
    CHECK(!pm_client_may_enter(&h.c, h.now), "heartbeat names another lease");
    ch_status(&h, 3, 4, PM_ZS_GRANTED, CAR, L, 1, 0, 0);
    CHECK(pm_client_may_enter(&h.c, h.now), "entry rule satisfied");
    ch_status(&h, 3, 3, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    CHECK(pm_client_may_enter(&h.c, h.now), "older heartbeat ignored");
    pm_client_entered(&h.c, h.now);
    CHECK(pm_client_phase(&h.c) == PM_CL_INSIDE && pm_client_may_move_in_zone(&h.c, h.now), "inside");
    ch_tick(&h, 100);
    pm_client_exited(&h.c, h.now);
    ch_drain(&h);
    const pm_client_out_t *rel = ch_last(&h, PM_T_ZONE_RELEASE);
    CHECK(rel && rel->u.release.lease_id == L && rel->u.release.reason == PM_REL_EXITED &&
              pm_client_phase(&h.c) == PM_CL_RELEASING && !pm_client_lease_valid(&h.c, h.now),
          "RELEASE on exit");
    ch_tick(&h, 100);
    ch_drain(&h);
    CHECK(ch_last(&h, PM_T_ZONE_RELEASE) != NULL, "RELEASE retransmitted until ACK");
    pm_ack a = {UGV, 3, PM_LEASE_CTR(L), PM_T_ZONE_RELEASE, PM_ACK_OK};
    pm_rx_t rx = {50, 0, 0};
    pm_client_on_ack(&h.c, h.now, &rx, &a);
    CHECK(pm_client_phase(&h.c) == PM_CL_RELEASING, "ACK for another vehicle ignored");
    a.acked_origin = CAR;
    a.acked_id = PM_LEASE_CTR(L) + 1;
    pm_client_on_ack(&h.c, h.now, &rx, &a);
    CHECK(pm_client_phase(&h.c) == PM_CL_RELEASING, "ACK for another lease ignored");
    a.acked_id = PM_LEASE_CTR(L);
    pm_client_on_ack(&h.c, h.now, &rx, &a);
    CHECK(pm_client_phase(&h.c) == PM_CL_IDLE, "ACK ends the release");
    ch_tick(&h, 20);
    ch_drain(&h);
    CHECK(h.n == 0, "no request without a new pm_client_request()");
}

static void test_client_grant_rejections(void) {
    CH h;
    ch_init(&h, CAR, 0x2000);
    pm_client_request(&h.c, h.now);
    ch_grant(&h, 0x2000, PM_LEASE_MAKE(3, 1));
    CHECK(pm_client_phase(&h.c) == PM_CL_REQUESTING, "no GRANT before any heartbeat");
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    ch_grant(&h, 0x2000, PM_LEASE_MAKE(2, 1));
    CHECK(pm_client_phase(&h.c) == PM_CL_REQUESTING, "GRANT from a lower epoch ignored");
    ch_grant(&h, 0x2001, PM_LEASE_MAKE(3, 1));
    CHECK(pm_client_phase(&h.c) == PM_CL_REQUESTING, "GRANT for another req_id ignored");
    ch_grant(&h, 0x2000, PM_LEASE_MAKE(3, 1));
    CHECK(pm_client_phase(&h.c) == PM_CL_HELD, "valid GRANT accepted");
    pm_client_abort(&h.c, h.now);
    CHECK(pm_client_phase(&h.c) == PM_CL_RELEASING, "abort releases");
    pm_ack a = {CAR, 3, 1, PM_T_ZONE_RELEASE, PM_ACK_OK};
    pm_rx_t rx = {50, 0, 0};
    pm_client_on_ack(&h.c, h.now, &rx, &a);
    pm_client_request(&h.c, h.now);
    ch_drain(&h);
    uint32_t req = ch_last(&h, PM_T_ZONE_REQUEST)->u.request.req_id;
    ch_grant(&h, req, PM_LEASE_MAKE(3, 1));
    CHECK(pm_client_phase(&h.c) == PM_CL_REQUESTING, "never accept a released lease");
    ch_status(&h, 4, 1, PM_ZS_BOOT_GRACE, 0, NONE, 1, 0, 0);
    ch_grant(&h, req, PM_LEASE_MAKE(3, 2));
    CHECK(pm_client_phase(&h.c) == PM_CL_REQUESTING, "old-epoch lease after a coordinator restart");
}

/* X-08: run_enable expiry = receipt + T_ctl - (age + 10 ms x (hop_count + 1)). */
static void test_client_run_enable(void) {
    CH h;
    ch_init(&h, CAR, 0x3000);
    CHECK(!pm_client_run_enabled(&h.c, h.now), "no heartbeat: no motion");
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 100, 1);
    uint32_t rx = h.now;
    CHECK(pm_client_run_enabled(&h.c, rx + 379) && !pm_client_run_enabled(&h.c, rx + 380),
          "expiry receipt + 500 - (100 + 20)");
    ch_status(&h, 3, 2, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    CHECK(pm_client_run_enabled(&h.c, rx + 489) && !pm_client_run_enabled(&h.c, rx + 490),
          "direct frame still carries u = 10 ms");
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    CHECK(!pm_client_run_enabled(&h.c, rx + 490), "a reordered older heartbeat never extends it");
    ch_status(&h, 3, 3, PM_ZS_FREE, 0, NONE, 0, 0, 0);
    CHECK(!pm_client_run_enabled(&h.c, h.now), "run_enable 0 stops at once");
    ch_status(&h, 3, 4, PM_ZS_FREE, 0, NONE, 1, 480, 1);
    CHECK(!pm_client_run_enabled(&h.c, h.now), "heartbeat older than T_ctl gives no permission");
    ch_status(&h, 4, 1, PM_ZS_BOOT_GRACE, 0, NONE, 1, 0, 0);
    CHECK(pm_client_run_enabled(&h.c, h.now) && h.c.epoch == 4, "new epoch accepted with a lower hb_seq");
    ch_status(&h, 3, 9, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    CHECK(h.c.epoch == 4, "lower epoch ignored");
}

/* S9 and the entry rule's time conditions. */
static void test_client_entry_rule(void) {
    CH h;
    ch_init(&h, CAR, 0x4000);
    uint32_t L = PM_LEASE_MAKE(3, 7);
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    pm_client_request(&h.c, h.now);
    ch_grant(&h, 0x4000, L);
    ch_status(&h, 3, 2, PM_ZS_GRANTED, CAR, L, 1, 40, 0);
    uint32_t rx = h.now;
    CHECK(pm_client_may_enter(&h.c, rx), "fresh");
    pm_client_set_pose(&h.c, &h.c.pose, rx); /* no effect on permission */
    CHECK(pm_client_may_enter(&h.c, rx + 449) && !pm_client_may_enter(&h.c, rx + 450),
          "run_enable gone at receipt + 500 - 50");
    CHECK(pm_client_coordinator_fresh(&h.c, rx + 549) && !pm_client_coordinator_fresh(&h.c, rx + 550),
          "S9: coordinator lost at receipt + T_cl - (age + u)");
    /* Enter-by and remaining time. */
    h.now = rx + 2900;
    ch_status(&h, 3, 3, PM_ZS_GRANTED, CAR, L, 1, 0, 0);
    CHECK(pm_client_may_enter(&h.c, h.now), "before enter-by");
    h.now = h.c.enter_by_ms;
    ch_status(&h, 3, 4, PM_ZS_GRANTED, CAR, L, 1, 0, 0);
    CHECK(!pm_client_may_enter(&h.c, h.now), "enter-by reached");
    pm_client_tick(&h.c, h.now);
    ch_drain(&h);
    const pm_client_out_t *rel = ch_last(&h, PM_T_ZONE_RELEASE);
    CHECK(rel && rel->u.release.reason == PM_REL_ABORTED_BEFORE_ENTRY && rel->u.release.lease_id == L,
          "unusable lease released before entry");
    /* A GRANT arriving late leaves too little lease: never usable. */
    ch_init(&h, CAR, 0x4100);
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    pm_client_request(&h.c, h.now);
    h.now += 3100;
    ch_grant(&h, 0x4100, L + 1);
    ch_status(&h, 3, 2, PM_ZS_GRANTED, CAR, L + 1, 1, 0, 0);
    CHECK(!pm_client_may_enter(&h.c, h.now), "remaining < t_cross_max + margin");
}

static void test_client_clearance_revokes(void) {
    CH h;
    ch_init(&h, CAR, 0x5000);
    uint32_t L = PM_LEASE_MAKE(3, 2);
    pm_rx_t rx = {50, 0, 0};
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    pm_client_request(&h.c, h.now);
    ch_grant(&h, 0x5000, L);
    pm_zone_clearance c = {L + 1, PM_CLR_OPERATOR, 0};
    pm_client_on_clearance(&h.c, h.now, &rx, &c);
    CHECK(pm_client_phase(&h.c) == PM_CL_HELD, "CLEARANCE for another lease ignored");
    c.lease_id = L;
    pm_client_on_clearance(&h.c, h.now, &rx, &c);
    CHECK(pm_client_phase(&h.c) == PM_CL_IDLE && !pm_client_lease_valid(&h.c, h.now),
          "CLEARANCE naming the held lease revokes it");
    /* Inside: revocation stops the vehicle with no evacuation path. */
    ch_init(&h, CAR, 0x5100);
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    pm_client_request(&h.c, h.now);
    ch_grant(&h, 0x5100, L + 1);
    ch_status(&h, 3, 2, PM_ZS_GRANTED, CAR, L + 1, 1, 0, 0);
    pm_client_entered(&h.c, h.now);
    c.lease_id = L + 1;
    pm_client_on_clearance(&h.c, h.now, &rx, &c);
    ch_drain(&h);
    ch_tick(&h, 600);
    ch_drain(&h);
    CHECK(pm_client_phase(&h.c) == PM_CL_STOPPED_IN_ZONE && !pm_client_may_move_in_zone(&h.c, h.now) &&
              h.n == 0,
          "revoked inside: stopped, operator needed");
}

static void test_client_expiry_and_evacuation(void) {
    CH h;
    ch_init(&h, CAR, 0x6000);
    uint32_t L = PM_LEASE_MAKE(3, 3), L2 = PM_LEASE_MAKE(3, 4);
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    pm_client_request(&h.c, h.now);
    uint32_t t0 = h.now;
    ch_grant(&h, 0x6000, L);
    ch_status(&h, 3, 2, PM_ZS_GRANTED, CAR, L, 1, 0, 0);
    pm_client_entered(&h.c, h.now);
    ch_drain(&h);
    /* Renewal at D/2. */
    while (h.now < t0 + T.lease_ms / 2 - 20) ch_tick(&h, 20);
    ch_drain(&h);
    CHECK(ch_last(&h, PM_T_ZONE_RENEW) == NULL, "no renewal before D/2");
    ch_tick(&h, 20);
    ch_drain(&h);
    const pm_client_out_t *rn = ch_last(&h, PM_T_ZONE_RENEW);
    CHECK(rn && rn->u.renew.held_lease == L, "RENEW at D/2 presents the held lease");
    uint32_t renew_first = h.now;
    ch_tick(&h, 30);
    ch_grant(&h, rn->u.renew.req_id, L);
    CHECK(h.c.lease_end_ms == renew_first + T.lease_ms, "renewed lease timed from the RENEW's first send");
    /* Let it expire inside (renewals answered with WAIT). */
    while (pm_client_lease_valid(&h.c, h.now)) {
        ch_tick(&h, 20);
        ch_drain(&h);
        const pm_client_out_t *x = ch_last(&h, PM_T_ZONE_RENEW);
        if (x) {
            pm_zone_wait w = {x->u.renew.req_id, PM_WAIT_INTRUSION, 0, 500};
            pm_rx_t rx = {50, 0, 0};
            pm_client_on_wait(&h.c, h.now, &rx, &w);
        }
    }
    CHECK(pm_client_phase(&h.c) == PM_CL_STOPPED_IN_ZONE && !pm_client_may_move_in_zone(&h.c, h.now),
          "lease expiry inside stops the vehicle");
    uint32_t evac_first = h.now + 1;
    ch_tick(&h, 1);
    ch_drain(&h);
    rn = ch_last(&h, PM_T_ZONE_RENEW);
    CHECK(rn && rn->u.renew.held_lease == L, "evacuation request presents the expired lease");
    ch_status(&h, 3, 3, PM_ZS_GRANTED, CAR, L2, 1, 0, 0);
    ch_tick(&h, 40);
    ch_grant(&h, rn->u.renew.req_id, L2);
    CHECK(pm_client_phase(&h.c) == PM_CL_INSIDE && h.c.lease_id == L2 &&
              h.c.lease_end_ms == evac_first + T.lease_ms && pm_client_may_move_in_zone(&h.c, h.now),
          "evacuation lease resumes motion");
}

static void test_client_orphan_and_wait(void) {
    CH h;
    ch_init(&h, CAR, 0x7000);
    uint32_t L = PM_LEASE_MAKE(3, 5);
    ch_status(&h, 3, 1, PM_ZS_FREE, 0, NONE, 1, 0, 0);
    pm_client_request(&h.c, h.now);
    ch_drain(&h);
    pm_zone_wait w = {0x7000, PM_WAIT_GRANTED_OTHER, 1, 800};
    pm_rx_t rx = {50, 0, 0};
    pm_client_on_wait(&h.c, h.now, &rx, &w);
    CHECK(pm_client_phase(&h.c) == PM_CL_WAITING, "WAIT -> WAITING");
    ch_tick(&h, 700);
    ch_drain(&h);
    CHECK(h.n == 0, "no request before retry_after");
    ch_tick(&h, 100);
    ch_drain(&h);
    const pm_client_out_t *r = ch_last(&h, PM_T_ZONE_REQUEST);
    CHECK(r && r->u.request.req_id == 0x7001, "retry with a new req_id");
    w.req_id = 0x7001;
    w.reason = PM_WAIT_OCCUPANCY_UNCERTAIN;
    pm_client_on_wait(&h.c, h.now, &rx, &w);
    /* The heartbeat says this vehicle holds a lease it never received (lost GRANT). */
    ch_status(&h, 3, 2, PM_ZS_GRANTED, CAR, L, 1, 0, 0);
    ch_tick(&h, 20);
    ch_drain(&h);
    const pm_client_out_t *rel = ch_last(&h, PM_T_ZONE_RELEASE);
    CHECK(rel && rel->u.release.lease_id == L && rel->u.release.reason == PM_REL_ABORTED_BEFORE_ENTRY,
          "orphaned lease released");
    pm_ack a = {CAR, 3, PM_LEASE_CTR(L), PM_T_ZONE_RELEASE, PM_ACK_OK};
    pm_client_on_ack(&h.c, h.now, &rx, &a);
    ch_tick(&h, 20);
    ch_drain(&h);
    CHECK(ch_last(&h, PM_T_ZONE_RELEASE) == NULL && ch_last(&h, PM_T_ZONE_REQUEST) != NULL,
          "released lease is not released twice; request resumes");
}

/* ------------------------------------------------------ end to end (X-01) */

/* The car holds L1, exits and releases; the release is duplicated in the mesh.
 * After the car is re-granted L2, the duplicate arrives: the coordinator must
 * keep L2, and the UGV must not be granted while the car may still enter. */
static void test_e2e_stale_release(void) {
    H h;
    CH car;
    h_to_free(&h);
    ch_init(&car, CAR, 0x8000);
    car.now = h.now;
    pm_rx_t from_c = {50, 0, 0};
    for (int i = 0; i < h.n; i++)
        if (h.o[i].kind == PM_CO_STATUS) pm_client_on_status(&car.c, car.now, &from_c, &h.o[i].u.status);
    pm_client_request(&car.c, car.now);
    ch_drain(&car);
    pm_zone_request req = ch_last(&car, PM_T_ZONE_REQUEST)->u.request;
    pm_rx_t from_car = rx_from(CAR);
    h_clear(&h);
    pm_coord_on_request(&h.c, h.now, &from_car, &req);
    h_drain(&h);
    pm_zone_grant g = h_last(&h, PM_CO_GRANT)->u.grant;
    pm_client_on_grant(&car.c, car.now, &from_c, &g);
    h_run(&h, 200, CAR_OUT, UGV_OUT);
    car.now = h.now;
    pm_client_on_status(&car.c, car.now, &from_c, &h_last(&h, PM_CO_STATUS)->u.status);
    CHECK(pm_client_may_enter(&car.c, car.now), "car may enter with L1");
    pm_client_entered(&car.c, car.now);
    h_run(&h, 1500, &car_in_e, UGV_OUT);
    car.now = h.now;
    pm_client_on_status(&car.c, car.now, &from_c, &h_last(&h, PM_CO_STATUS)->u.status);
    pm_client_exited(&car.c, car.now);
    ch_drain(&car);
    pm_zone_release rel = ch_last(&car, PM_T_ZONE_RELEASE)->u.release; /* copy kept by the mesh */
    h_clear(&h);
    pm_coord_on_release(&h.c, h.now, &from_car, &rel);
    h_drain(&h);
    pm_client_on_ack(&car.c, car.now, &from_c, &h_last(&h, PM_CO_ACK)->u.ack);
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE && pm_client_phase(&car.c) == PM_CL_IDLE, "L1 released and cleared");
    /* Next lap: re-granted L2. */
    car.now = h.now;
    pm_client_on_status(&car.c, car.now, &from_c, &h_last(&h, PM_CO_STATUS)->u.status);
    pm_client_request(&car.c, car.now);
    ch_drain(&car);
    req = ch_last(&car, PM_T_ZONE_REQUEST)->u.request;
    h_clear(&h);
    pm_coord_on_request(&h.c, h.now, &from_car, &req);
    h_drain(&h);
    g = h_last(&h, PM_CO_GRANT)->u.grant;
    pm_client_on_grant(&car.c, car.now, &from_c, &g);
    CHECK(pm_client_phase(&car.c) == PM_CL_HELD && g.lease_id != rel.lease_id, "car holds L2");
    /* The duplicated RELEASE(L1) arrives now, within its lifetime. */
    from_car.age_ms = 1500;
    h_clear(&h);
    pm_coord_on_release(&h.c, h.now, &from_car, &rel);
    h_drain(&h);
    from_car.age_ms = 0;
    CHECK(h.c.state == PM_ZS_GRANTED && h.c.rec.cur == g.lease_id, "coordinator keeps L2");
    h_run(&h, 600, CAR_OUT, UGV_OUT);
    car.now = h.now;
    pm_client_on_status(&car.c, car.now, &from_c, &h_last(&h, PM_CO_STATUS)->u.status);
    h_request(&h, UGV, 0x9900, NONE, pose_ugv(0));
    CHECK(!h_last(&h, PM_CO_GRANT) && wait_reason(&h) == PM_WAIT_GRANTED_OTHER, "UGV not granted");
    CHECK(pm_client_may_enter(&car.c, car.now), "car still enters under L2 alone (S1 holds)");
}

/* ------------------------------------------------- emergency stop tests */

static int count_kind(const H *h, uint8_t kind) {
    int n = 0;
    for (int i = 0; i < h->n; i++) n += h->o[i].kind == kind;
    return n;
}
/* Every ZONE_STATUS in the last outputs carries run_enable = want (and there is at least one). */
static bool all_status_run(const H *h, uint8_t want) {
    int n = 0;
    for (int i = 0; i < h->n; i++) {
        if (h->o[i].kind != PM_CO_STATUS) continue;
        n++;
        if (h->o[i].u.status.run_enable != want) return false;
    }
    return n > 0;
}
static void h_estop(H *h, bool on) {
    h_clear(h);
    pm_coord_set_estop(&h->c, h->now, on);
    h_drain(h);
}

static void test_estop_free(void) {
    H h;
    h_to_free(&h);
    uint16_t hb = h.c.hb_seq;
    h_estop(&h, true);
    const pm_coord_out_t *s = h_last(&h, PM_CO_STATUS);
    CHECK(s && s->u.status.run_enable == 0 && s->u.status.hb_seq == hb + 1 && count_kind(&h, PM_CO_STATUS) == 1,
          "latch sends one heartbeat with run_enable 0 at once");
    CHECK(h.c.state == PM_ZS_FREE && !h_event(&h, PM_EV_STATE), "the stop changes no zone state");
    h_estop(&h, true);
    CHECK(h.n == 0, "latching again sends nothing more");
    h_run(&h, 1000, CAR_OUT, UGV_OUT);
    CHECK(all_status_run(&h, 0) && count_kind(&h, PM_CO_STATUS) >= 6, "every heartbeat carries run_enable 0");
    h_request(&h, CAR, 0x2000, NONE, pose_car(0));
    CHECK(!h_last(&h, PM_CO_GRANT) && wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN && h.c.state == PM_ZS_FREE &&
              h.c.rec.holder == 0 && h.nvs.holder == 0 && !pm_coord_persist_pending(&h.c, NULL),
          "REQUEST in FREE gets WAIT, no lease and no record");
    h_request(&h, UGV, 0x2001, NONE, pose_ugv(0));
    CHECK(!h_last(&h, PM_CO_GRANT) && wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "UGV gets WAIT too");
    h_renew(&h, CAR, 0x2002, 0x30001, pose_car(0));
    CHECK(!h_last(&h, PM_CO_GRANT) && h_last(&h, PM_CO_WAIT), "RENEW gets WAIT");
    h_estop(&h, false);
    CHECK(h.n == 0, "clearing queues nothing by itself");
    h_run(&h, 200, CAR_OUT, UGV_OUT);
    CHECK(all_status_run(&h, 1), "run_enable back after the clear");
    h_request(&h, CAR, 0x2003, NONE, pose_car(0));
    CHECK(h_last(&h, PM_CO_GRANT) && h.c.state == PM_ZS_GRANTED, "grants resume after the clear");
    /* The operator run_enable flag is independent of the stop. */
    pm_coord_set_run_enable(&h.c, false);
    h_estop(&h, true);
    h_estop(&h, false);
    h_run(&h, 200, CAR_OUT, UGV_OUT);
    CHECK(all_status_run(&h, 0), "clearing the stop keeps an operator run_enable = 0");
}

static void test_estop_holder(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x2100);
    h_run(&h, 1000, &car_in_e, UGV_OUT);
    h_estop(&h, true);
    CHECK(h.c.state == PM_ZS_GRANTED && h.c.rec.cur == l1 && h.nvs.cur == l1 &&
              h_last(&h, PM_CO_STATUS)->u.status.run_enable == 0,
          "a stop inside the zone keeps the lease and the record");
    uint32_t end = h.c.lease_end_ms;
    h_renew(&h, CAR, 0x2101, l1, pose_car(2500));
    CHECK(!h_last(&h, PM_CO_GRANT) && wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN && h.c.lease_end_ms == end,
          "renewal refused, lease not extended");
    h_request(&h, CAR, 0x2100, NONE, pose_car(2500));
    CHECK(!h_last(&h, PM_CO_GRANT) && !h_event(&h, PM_EV_GRANT_RESEND) &&
              wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN,
          "duplicate REQUEST of the outstanding lease gets WAIT, not the GRANT");
    h_request(&h, UGV, 0x2102, NONE, pose_ugv(0));
    CHECK(!h_last(&h, PM_CO_GRANT) && h_last(&h, PM_CO_WAIT), "other mobile waits");
    /* S8: the stop runs into lease expiry; the zone goes UNCERTAIN, never FREE. */
    h_run(&h, T.lease_ms + T.drift_ms, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN && h_alert(&h, PM_ALERT_STUCK_IN_ZONE) && !h_last(&h, PM_CO_CLEARANCE) &&
              all_status_run(&h, 0),
          "expiry under the stop: UNCERTAIN, no clearance, run_enable still 0");
    h_renew(&h, CAR, 0x2103, l1, pose_car(2500));
    CHECK(!h_last(&h, PM_CO_GRANT) && wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "no evacuation by RENEW");
    h_request(&h, CAR, 0x2104, l1, pose_car(2500));
    CHECK(!h_last(&h, PM_CO_GRANT) && wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN && h.c.rec.cur == l1,
          "no evacuation by REQUEST, record unchanged");
    h_estop(&h, false);
    h_renew(&h, CAR, 0x2105, l1, pose_car(2500));
    const pm_coord_out_t *g = h_last(&h, PM_CO_GRANT);
    CHECK(g && g->u.grant.lease_id != l1 && h_event(&h, PM_EV_GRANT_EVAC) && h.nvs.prev == l1,
          "after the clear the holder evacuates (S2b)");
}

static void test_estop_release_and_clear(void) {
    H h;
    uint32_t l1 = h_car_granted(&h, 0x2200);
    h_run(&h, 1000, &car_in_e, UGV_OUT);
    h_estop(&h, true);
    h_release(&h, CAR, l1 + 1, pose_car(3300));
    CHECK(ack_status(&h) == PM_ACK_IGNORED && h.c.state == PM_ZS_GRANTED, "X-01: only the current lease releases");
    h_release(&h, CAR, l1, pose_car(3300));
    CHECK(ack_status(&h) == PM_ACK_OK && h.c.state == PM_ZS_CLEARING, "RELEASE of the current lease still acts");
    h_run(&h, 600, &car_beyond_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE && clr_basis(&h) == PM_CLR_RELEASE_POSITION && h.nvs.holder == 0 &&
              all_status_run(&h, 0),
          "confirmed clearance frees the zone; run_enable stays 0");
    h_request(&h, UGV, 0x2201, NONE, pose_ugv(0));
    CHECK(!h_last(&h, PM_CO_GRANT), "still no grant in FREE");
    /* OPERATOR_CLEAR in UNCERTAIN is unaffected by the stop at the kernel. */
    l1 = h_car_granted(&h, 0x2210);
    h_estop(&h, true);
    h_run(&h, T.lease_ms + T.drift_ms + 100, &car_in_e, UGV_OUT);
    CHECK(h.c.state == PM_ZS_UNCERTAIN, "stuck under the stop");
    h_run(&h, 200, CAR_OUT, UGV_OUT);
    h_opclear(&h);
    CHECK(h.c.state == PM_ZS_FREE && clr_basis(&h) == PM_CLR_OPERATOR && h.c.estop, "operator clear frees, stop stays");
    h_request(&h, CAR, 0x2211, NONE, pose_car(0));
    CHECK(!h_last(&h, PM_CO_GRANT), "no grant until the stop is cleared");
}

static void test_estop_boot(void) {
    H h;
    memset(&h, 0, sizeof h);
    h.nvs_epoch = 4;
    h_boot(&h, 1000);
    h_estop(&h, true); /* restored by the caller right after init */
    CHECK(all_status_run(&h, 0), "restored stop: first heartbeat already carries run_enable 0");
    h_run(&h, T.t_grace_ms + 200, CAR_OUT, UGV_OUT);
    CHECK(h.c.state == PM_ZS_FREE && all_status_run(&h, 0), "BOOT_GRACE -> FREE, run_enable 0 throughout");
    h_request(&h, CAR, 0x2300, NONE, pose_car(0));
    CHECK(!h_last(&h, PM_CO_GRANT) && wait_reason(&h) == PM_WAIT_OCCUPANCY_UNCERTAIN, "no grant after grace");
}

/* ------------------------------------------------- COMMAND STOP receiver */

static pm_header stop_hdr(uint8_t origin, uint8_t epoch) {
    pm_header h;
    memset(&h, 0, sizeof h);
    h.type = PM_T_COMMAND;
    h.origin = origin;
    h.origin_epoch = epoch;
    h.dst = PM_NODE_BROADCAST;
    h.hop_count = 2;
    h.hop_limit = 6;
    h.age_ms = 9;
    h.lifetime_ms = 2000;
    return h;
}
static int stop_rx(pm_stop_rx_t *s, uint32_t now, uint8_t origin, uint8_t epoch, uint16_t id, uint8_t target,
                   uint8_t opcode, int reason, pm_stop_t *out) {
    pm_command c;
    uint8_t p[PM_MAX_PAYLOAD];
    memset(&c, 0, sizeof c);
    c.command_id = id;
    c.target = target;
    c.opcode = opcode;
    if (reason >= 0) {
        c.args_len = 1;
        c.args[0] = (uint8_t)reason;
    }
    int n = pm_command_encode(&c, p, sizeof p);
    pm_header h = stop_hdr(origin, epoch);
    h.payload_len = (uint8_t)n;
    return pm_stop_rx_frame(s, now, &h, p, (size_t)n, out);
}

static void test_stop_receiver(void) {
    pm_stop_rx_t s;
    pm_stop_t st;
    pm_stop_rx_init(&s, 7, PM_NODE_COORDINATOR);
    CHECK(stop_rx(&s, 100, 21, 3, 0x500, 255, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON, &st) == PM_STOP_NEW &&
              st.origin == 21 && st.epoch == 3 && st.command_id == 0x500 && st.target == 255 &&
              st.reason == PM_STOP_EMERGENCY_BUTTON && st.hop_count == 2 && st.age_ms == 9,
          "broadcast STOP accepted with its fields");
    CHECK(stop_rx(&s, 250, 21, 3, 0x500, 255, PM_OP_STOP, 1, &st) == PM_STOP_REPEAT, "second copy is a repeat");
    CHECK(stop_rx(&s, 400, 21, 3, 0x500, 255, PM_OP_STOP, 1, &st) == PM_STOP_REPEAT, "third copy is a repeat");
    CHECK(stop_rx(&s, 9000, 21, 3, 0x500, 255, PM_OP_STOP, 1, &st) == PM_STOP_REPEAT,
          "a late copy after a resume still counts once");
    CHECK(stop_rx(&s, 500, 21, 3, 0x501, 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW, "next press is new");
    CHECK(stop_rx(&s, 500, 21, 4, 0x500, 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW, "same id, new epoch is new");
    CHECK(stop_rx(&s, 500, 22, 3, 0x500, 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW, "same id, other origin is new");
    CHECK(stop_rx(&s, 600, 21, 3, 0x600, 7, PM_OP_STOP, 2, &st) == PM_STOP_NEW && st.reason == PM_STOP_OPERATOR,
          "addressed to the node ID");
    CHECK(stop_rx(&s, 600, 21, 3, 0x601, PM_NODE_COORDINATOR, PM_OP_STOP, 1, &st) == PM_STOP_NEW,
          "addressed to the second ID");
    CHECK(stop_rx(&s, 600, 21, 3, 0x602, 6, PM_OP_STOP, 1, &st) == PM_STOP_NONE, "addressed to another node");
    CHECK(stop_rx(&s, 600, 21, 3, 0x603, 255, 2, 1, &st) == PM_STOP_NONE, "another opcode");
    CHECK(stop_rx(&s, 600, 21, 3, 0x604, 255, PM_OP_STOP, -1, &st) == PM_STOP_NEW && st.reason == 0,
          "STOP without a reason still stops");
    CHECK(stop_rx(&s, 600, 21, 3, 0x605, 255, PM_OP_STOP, 99, &st) == PM_STOP_NEW && st.reason == 99,
          "unknown reason still stops");
    pm_stop_rx_t car;
    pm_stop_rx_init(&car, 6, 0);
    CHECK(stop_rx(&car, 600, 21, 3, 0x606, 0, PM_OP_STOP, 1, &st) == PM_STOP_NONE, "alt_id 0 matches nothing");
    CHECK(stop_rx(&car, 600, 21, 3, 0x607, PM_NODE_COORDINATOR, PM_OP_STOP, 1, &st) == PM_STOP_NONE,
          "the car ignores a STOP for the coordinator");
    CHECK(stop_rx(&car, 600, 21, 3, 0x608, 6, PM_OP_STOP, 1, &st) == PM_STOP_NEW, "the car takes its own");
    /* Malformed or other types. */
    uint8_t bad[] = {0x01, 0x00, 0xFF, PM_OP_STOP, 0x02, 0x01}; /* args_len 2, one byte */
    pm_header h = stop_hdr(21, 3);
    CHECK(pm_stop_rx_frame(&s, 700, &h, bad, sizeof bad, &st) == PM_STOP_NONE, "malformed COMMAND ignored");
    h.type = PM_T_ZONE_STATUS;
    uint8_t ok[] = {0x09, 0x09, 0xFF, PM_OP_STOP, 0x01, 0x01};
    CHECK(pm_stop_rx_frame(&s, 700, &h, ok, sizeof ok, &st) == PM_STOP_NONE, "another message type ignored");
    CHECK(s.n_other == 3, "ignored COMMANDs counted (%u)", (unsigned)s.n_other);
    /* Memory: forgotten after PM_STOP_MEMORY_MS; when full the oldest goes. */
    pm_stop_rx_init(&s, 7, 0);
    CHECK(stop_rx(&s, 1000, 30, 1, 1, 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW, "first");
    CHECK(stop_rx(&s, 1000 + PM_STOP_MEMORY_MS - 1, 30, 1, 1, 255, PM_OP_STOP, 1, &st) == PM_STOP_REPEAT,
          "remembered just under the memory time");
    CHECK(stop_rx(&s, 1000 + PM_STOP_MEMORY_MS, 30, 1, 1, 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW,
          "forgotten after the memory time");
    pm_stop_rx_init(&s, 7, 0);
    uint32_t t0 = 0xFFFFFF00u; /* across the millisecond wrap */
    for (int i = 0; i < PM_STOP_SEEN; i++)
        CHECK(stop_rx(&s, t0 + 100u * (uint32_t)i, 30, 1, (uint16_t)(10 + i), 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW,
              "fill %d", i);
    CHECK(stop_rx(&s, t0 + 900, 30, 1, 99, 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW, "ninth replaces the oldest");
    CHECK(stop_rx(&s, t0 + 950, 30, 1, 11, 255, PM_OP_STOP, 1, &st) == PM_STOP_REPEAT, "second oldest kept");
    CHECK(stop_rx(&s, t0 + 960, 30, 1, 10, 255, PM_OP_STOP, 1, &st) == PM_STOP_NEW, "oldest was replaced");
    CHECK(!strcmp(pm_stop_reason_name(PM_STOP_EMERGENCY_BUTTON), "EMERGENCY_BUTTON") &&
              !strcmp(pm_stop_reason_name(PM_STOP_OPERATOR), "OPERATOR") && !strcmp(pm_stop_reason_name(0), "?"),
          "reason names");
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
    test_client_cycle();
    test_client_grant_rejections();
    test_client_run_enable();
    test_client_entry_rule();
    test_client_clearance_revokes();
    test_client_expiry_and_evacuation();
    test_client_orphan_and_wait();
    test_e2e_stale_release();
    test_estop_free();
    test_estop_holder();
    test_estop_release_and_clear();
    test_estop_boot();
    test_stop_receiver();
    printf("%d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
