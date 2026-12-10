/* car_coord: message filtering, run_enable age arithmetic, position freshness and the entry rule. */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "car_coord.h"
#include "run_wd.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

#define CAR 6u
#define COORD 7u
#define OTHER 9u

static car_coord_t k;
static car_coord_act_t a;

static void setup(void) {
    pm_zone_timing_t t;
    pm_zone_timing_default(&t);
    car_coord_cfg_t cfg = {CAR, COORD, 1, 1};
    car_coord_init(&k, &t, &cfg, 1000, 0);
}

static pm_header hdr(uint8_t type, uint8_t origin, uint8_t dst, uint8_t hops, uint16_t age) {
    pm_header h;
    memset(&h, 0, sizeof h);
    h.net_id = 1; h.type = type; h.origin = origin; h.dst = dst; h.hop_count = hops; h.age_ms = age;
    h.lifetime_ms = 2000;
    return h;
}

static void status(uint32_t now, uint8_t origin, uint16_t epoch, uint16_t hb, uint8_t run, uint8_t holder,
                   uint32_t lease, uint8_t hops, uint16_t age, uint32_t qd) {
    pm_zone_status s;
    memset(&s, 0, sizeof s);
    s.epoch = epoch; s.hb_seq = hb; s.run_enable = run; s.holder = holder; s.lease_id = lease;
    s.zone_state = holder ? PM_ZS_GRANTED : PM_ZS_FREE;
    uint8_t p[PM_MAX_PAYLOAD];
    int n = pm_zone_status_encode(&s, p, sizeof p);
    pm_header h = hdr(PM_T_ZONE_STATUS, origin, PM_NODE_BROADCAST, hops, age);
    car_coord_on_frame(&k, now, &h, qd, p, (size_t)n, &a);
}

static void pose(uint32_t now, uint8_t target, uint8_t frame_id, uint8_t mode, uint8_t state, int32_t s_mm,
                 uint32_t age_us) {
    pm_position_est m;
    memset(&m, 0, sizeof m);
    m.count = 1;
    m.rec[0].target = target; m.rec[0].frame_id = frame_id; m.rec[0].mode = mode; m.rec[0].state = state;
    m.rec[0].x_mm = s_mm; m.rec[0].cov_xx = 900; m.rec[0].age_us = age_us;
    uint8_t p[PM_MAX_PAYLOAD];
    int n = pm_position_est_encode(&m, p, sizeof p);
    pm_header h = hdr(PM_T_POSITION_EST, OTHER, PM_NODE_BROADCAST, 0, 10);
    car_coord_on_frame(&k, now, &h, 0, p, (size_t)n, &a);
}

static void command(uint32_t now, uint8_t origin, uint8_t epoch, uint16_t id, uint8_t target, uint8_t opcode,
                    uint8_t reason) {
    pm_command c;
    memset(&c, 0, sizeof c);
    c.command_id = id; c.target = target; c.opcode = opcode; c.args_len = 1; c.args[0] = reason;
    uint8_t p[PM_MAX_PAYLOAD];
    int n = pm_command_encode(&c, p, sizeof p);
    pm_header h = hdr(PM_T_COMMAND, origin, PM_NODE_BROADCAST, 2, 30);
    h.origin_epoch = epoch;
    car_coord_on_frame(&k, now, &h, 0, p, (size_t)n, &a);
}

/* COMMAND STOP from the e-stop node: once per command, for every node or for the car. */
static void test_estop(void) {
    setup();
    status(100, COORD, 3, 1, 1, 0, 0, 0, 0, 0);
    CHECK(a.feed_run && a.estop == PM_STOP_NONE);
    command(200, 21, 5, 0x100, PM_CMD_TARGET_ALL, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON);
    CHECK(a.estop == PM_STOP_NEW && a.stop.origin == 21 && a.stop.command_id == 0x100 &&
          a.stop.reason == PM_STOP_EMERGENCY_BUTTON && a.stop.hop_count == 2 && !a.feed_run && !a.stop_run);
    CHECK(k.n_foreign == 0); /* any origin may send it */
    command(350, 21, 5, 0x100, PM_CMD_TARGET_ALL, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON);
    CHECK(a.estop == PM_STOP_REPEAT);
    command(500, 21, 5, 0x100, PM_CMD_TARGET_ALL, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON);
    CHECK(a.estop == PM_STOP_REPEAT);
    command(600, 21, 5, 0x101, CAR, PM_OP_STOP, PM_STOP_OPERATOR);
    CHECK(a.estop == PM_STOP_NEW && a.stop.reason == PM_STOP_OPERATOR && a.stop.target == CAR);
    command(700, 21, 5, 0x102, COORD, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON);
    CHECK(a.estop == PM_STOP_NONE); /* for the coordinator only */
    command(700, 21, 5, 0x103, PM_NODE_COORDINATOR, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON);
    CHECK(a.estop == PM_STOP_NONE);
    command(700, 21, 5, 0x104, OTHER, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON);
    CHECK(a.estop == PM_STOP_NONE);
    command(700, 21, 5, 0x105, PM_CMD_TARGET_ALL, 2, 0);
    CHECK(a.estop == PM_STOP_NONE); /* another opcode */
    command(800, 21, 6, 0x100, PM_CMD_TARGET_ALL, PM_OP_STOP, PM_STOP_EMERGENCY_BUTTON);
    CHECK(a.estop == PM_STOP_NEW); /* the node restarted: new epoch, new command */
    CHECK(k.stop.n_new == 3 && k.stop.n_repeat == 2 && k.stop.n_other == 4);
    /* the zone link is untouched */
    status(900, COORD, 3, 2, 1, 0, 0, 0, 0, 0);
    CHECK(a.feed_run && a.estop == PM_STOP_NONE);
}

static void test_run_enable(void) {
    setup();
    /* from another node: never feeds */
    status(100, OTHER, 3, 1, 1, 0, 0, 0, 5, 0);
    CHECK(!a.feed_run && !a.stop_run && k.n_foreign == 1);
    /* from the coordinator, two relays: wire age = header age + queue delay, u = 10 ms x (2 + 1) */
    status(100, COORD, 3, 1, 1, 0, 0, 2, 40, 3);
    CHECK(a.feed_run && !a.stop_run && a.wire_age_ms == 43 && a.u_ms == 30);
    run_wd_t w;
    run_wd_init(&w);
    CHECK(run_wd_feed(&w, 100000, 500, a.wire_age_ms, a.u_ms));
    CHECK(run_wd_valid(&w, 100000 + 426999) && !run_wd_valid(&w, 100000 + 427000));
    /* repeated or older heartbeats never feed */
    status(110, COORD, 3, 1, 1, 0, 0, 0, 0, 0);
    CHECK(!a.feed_run && !a.stop_run);
    status(250, COORD, 3, 3, 1, 0, 0, 0, 0, 0);
    CHECK(a.feed_run && a.u_ms == 10);
    status(260, COORD, 3, 2, 1, 0, 0, 0, 0, 0);
    CHECK(!a.feed_run && !a.stop_run);
    /* a newer heartbeat without run_enable withdraws it */
    status(400, COORD, 3, 4, 0, 0, 0, 0, 0, 0);
    CHECK(!a.feed_run && a.stop_run);
    /* a coordinator restart (new epoch) is newer even with a lower hb_seq */
    status(500, COORD, 4, 1, 1, 0, 0, 0, 0, 0);
    CHECK(a.feed_run);
    /* an age that saturates the header field is passed on; the watchdog refuses it */
    status(600, COORD, 4, 2, 1, 0, 0, 0, 0xFFFF, 50);
    CHECK(a.feed_run && a.wire_age_ms == 0xFFFF);
    CHECK(!run_wd_feed(&w, 600000, 500, a.wire_age_ms, a.u_ms));
}

static void test_position(void) {
    setup();
    pose(1000, 5, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2500, 0); /* another target */
    CHECK(!a.pos && !k.have_pos && k.n_pos_drop == 0);
    pose(1000, CAR, 2, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2500, 0); /* other registration */
    CHECK(!a.pos && !k.have_pos);
    pose(1000, CAR, 1, PM_MODE_MULTILAT_2D, PM_STATE_VALID, 2500, 0); /* not a route position */
    CHECK(!a.pos && !k.have_pos);
    pose(1000, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2500, 600000); /* older than t_occ */
    CHECK(!a.pos && !k.have_pos && k.n_pos_drop == 3);
    /* accepted: age = 20 ms record + 10 ms header + 10 ms u = 40 ms */
    pose(1000, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2500, 20000);
    CHECK(a.pos && fabsf(a.pos_s_m - 2.5f) < 1e-6f && a.pos_age_ms == 40);
    CHECK(k.pos_acq_ms == 960 && k.cl.have_pose && k.cl.pose.x_mm == 2500);
    CHECK(car_coord_pos_fresh(&k, 1459) && !car_coord_pos_fresh(&k, 1460));
    /* a reordered older record is ignored */
    pose(1010, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2400, 100000);
    CHECK(!a.pos && k.pos_s_mm == 2500);
    /* LOST is recorded (not usable, not fresh) */
    pose(1100, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_LOST, 0, 0);
    CHECK(!a.pos && !car_coord_pos_fresh(&k, 1100) && k.cl.pose.state == PM_STATE_LOST);
    /* DEGRADED moves nav but does not allow entry */
    pose(1200, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_DEGRADED, 2600, 0);
    CHECK(a.pos && !car_coord_pos_fresh(&k, 1200));
}

static void grant(uint32_t now, uint8_t origin, uint32_t req_id, uint32_t lease) {
    pm_zone_grant g = {req_id, lease, 8000, 3000, 8000};
    uint8_t p[PM_MAX_PAYLOAD];
    int n = pm_zone_grant_encode(&g, p, sizeof p);
    pm_header h = hdr(PM_T_ZONE_GRANT_WAIT, origin, CAR, 0, 5);
    car_coord_on_frame(&k, now, &h, 0, p, (size_t)n, &a);
}

static void test_entry_and_release(void) {
    car_coord_status_t st;
    pm_client_out_t o;
    const uint32_t lease = PM_LEASE_MAKE(3, 1);
    setup();
    status(100, COORD, 3, 1, 1, 0, 0, 0, 5, 0);
    pose(100, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2900, 0);
    car_coord_status(&k, 100, &st);
    CHECK(st.coord_fresh && st.pos_fresh && !st.lease_valid && st.lease_remaining_ms == 0 && st.release_acked);
    pm_client_request(&k.cl, 100);
    CHECK(pm_client_pop(&k.cl, &o) && o.type == PM_T_ZONE_REQUEST && o.dst == PM_NODE_COORDINATOR);
    CHECK(o.u.request.vehicle == CAR && o.u.request.zone == 1 && o.u.request.pose.mode == PM_MODE_ROUTE_1D &&
          o.u.request.pose.state == PM_STATE_VALID && o.u.request.pose.x_mm == 2900);
    uint32_t req = o.u.request.req_id;
    grant(110, OTHER, req, lease); /* not from the coordinator */
    CHECK(pm_client_phase(&k.cl) == PM_CL_REQUESTING);
    grant(110, COORD, req, lease);
    CHECK(pm_client_phase(&k.cl) == PM_CL_HELD);
    /* X-01: the GRANT alone is not enough, the heartbeat must name this car with this lease */
    status(120, COORD, 3, 2, 1, 0, 0, 0, 5, 0);
    car_coord_status(&k, 120, &st);
    CHECK(!st.lease_valid && !st.release_acked);
    status(150, COORD, 3, 3, 1, CAR, PM_LEASE_MAKE(3, 2), 0, 5, 0); /* another lease of this car */
    car_coord_status(&k, 150, &st);
    CHECK(!st.lease_valid);
    status(160, COORD, 3, 4, 1, CAR, lease, 0, 5, 0);
    car_coord_status(&k, 160, &st);
    CHECK(st.lease_valid && st.lease_remaining_ms == 8000 - 60);
    /* fail closed on the position: stale, then LOST */
    status(590, COORD, 3, 5, 1, CAR, lease, 0, 5, 0);
    car_coord_status(&k, 600, &st);
    CHECK(!st.pos_fresh && !st.lease_valid && st.lease_remaining_ms == 0);
    pose(600, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2950, 0);
    car_coord_status(&k, 600, &st);
    CHECK(st.lease_valid);
    pose(610, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_LOST, 0, 0);
    car_coord_status(&k, 610, &st);
    CHECK(!st.lease_valid);
    pose(620, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2950, 0);
    car_coord_status(&k, 620, &st);
    CHECK(st.lease_valid);
    /* once entered, the position no longer gates the lease */
    pm_client_entered(&k.cl, 620);
    car_coord_status(&k, 1500, &st);
    CHECK(pm_client_phase(&k.cl) == PM_CL_INSIDE && st.lease_valid && !st.pos_fresh && !st.release_acked);
    pm_client_exited(&k.cl, 1500);
    car_coord_status(&k, 1500, &st);
    CHECK(pm_client_phase(&k.cl) == PM_CL_RELEASING && !st.lease_valid && !st.release_acked);
    CHECK(pm_client_pop(&k.cl, &o) && o.type == PM_T_ZONE_RELEASE && o.u.release.lease_id == lease);
    /* the RELEASE ACK is broadcast; one for another vehicle is ignored */
    pm_ack ack = {OTHER, 3, 1, PM_T_ZONE_RELEASE, PM_ACK_OK};
    uint8_t p[PM_MAX_PAYLOAD];
    int n = pm_ack_encode(&ack, p, sizeof p);
    pm_header h = hdr(PM_T_ACK, COORD, PM_NODE_BROADCAST, 0, 5);
    car_coord_on_frame(&k, 1520, &h, 0, p, (size_t)n, &a);
    CHECK(pm_client_phase(&k.cl) == PM_CL_RELEASING);
    ack.acked_origin = CAR;
    n = pm_ack_encode(&ack, p, sizeof p);
    car_coord_on_frame(&k, 1530, &h, 0, p, (size_t)n, &a);
    car_coord_status(&k, 1530, &st);
    CHECK(pm_client_phase(&k.cl) == PM_CL_IDLE && st.release_acked);
}

/* The car as its own estimator (BU03 on the car): received records about it are dropped, its own
 * estimates count for the entry rule, and the record it publishes reads back as sent. */
static void test_self_position(void) {
    pm_zone_timing_t t;
    pm_zone_timing_default(&t);
    car_coord_cfg_t cfg = {CAR, COORD, 1, 1, true};
    car_coord_init(&k, &t, &cfg, 1000, 0);
    pose(1000, CAR, 1, PM_MODE_ROUTE_1D, PM_STATE_VALID, 2500, 0);
    CHECK(!a.pos && !k.have_pos && k.n_pos_drop == 1);
    car_coord_own_pose(&k, PM_STATE_VALID, 2900, 1000);
    CHECK(k.have_pos && k.pos_s_mm == 2900 && k.cl.have_pose && k.cl.pose.x_mm == 2900 &&
          k.cl.pose.mode == PM_MODE_ROUTE_1D && k.cl.pose_acq_ms == 1000);
    CHECK(car_coord_pos_fresh(&k, 1000 + t.t_occ_ms - 1) && !car_coord_pos_fresh(&k, 1000 + t.t_occ_ms));
    car_coord_own_pose(&k, PM_STATE_VALID, 2800, 1000); /* not newer */
    CHECK(k.pos_s_mm == 2900 && k.n_pos_drop == 2);
    car_coord_own_pose(&k, PM_STATE_DEGRADED, 2950, 1050);
    CHECK(k.pos_s_mm == 2950 && !car_coord_pos_fresh(&k, 1050));
    car_coord_own_pose(&k, PM_STATE_LOST, 3100, 1100);
    CHECK(!car_coord_pos_fresh(&k, 1100) && k.pos_s_mm == 0 && k.cl.pose.state == PM_STATE_LOST);

    pm_pose_rec r;
    car_coord_pose_rec(&cfg, PM_STATE_VALID, 3456, 120, 4000, 7, &r);
    CHECK(r.target == CAR && r.estimator_id == CAR && r.frame_id == 1 && r.mode == PM_MODE_ROUTE_1D &&
          r.state == PM_STATE_VALID && r.n_refs == 1 && r.ref_bitmap == 1 && r.x_mm == 3456 && r.y_mm == 0 &&
          r.cov_xx == 14400 && r.est_seq == 7 && r.age_us == 4000);
    pm_position_est m, d;
    memset(&m, 0, sizeof m);
    m.count = 1;
    m.rec[0] = r;
    uint8_t p[PM_MAX_PAYLOAD];
    int n = pm_position_est_encode(&m, p, sizeof p);
    CHECK(n > 0 && pm_position_est_decode(p, (size_t)n, &d) == PM_OK && d.rec[0].x_mm == 3456);
    pm_rx_t rx = {CAR, 0, 10};
    pm_est_t e;
    pm_est_from_pose_rec(&e, &d.rec[0], &rx);
    CHECK(e.sigma_mm == 120 && e.x_mm == 3456 && e.reg_version == 1 && e.age_ms == 4u + 1u + pm_rx_age_ms(&rx));
    car_coord_pose_rec(&cfg, PM_STATE_LOST, 3456, 120, 0, 8, &r);
    CHECK(r.state == PM_STATE_LOST && r.x_mm == 0 && r.cov_xx == 0 && r.n_refs == 0 && r.target == CAR);
    car_coord_pose_rec(&cfg, PM_STATE_DEGRADED, -20, 70000, 0, 9, &r);
    CHECK(r.x_mm == -20 && r.cov_xx == 0xFFFFFFFFu);
}

int main(void) {
    test_run_enable();
    test_position();
    test_self_position();
    test_entry_and_release();
    test_estop();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail ? 1 : 0;
}
