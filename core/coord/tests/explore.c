/* Seeded random-walk explorer for the zone coordination kernels (CRD-03).
 *
 * The real coordinator and client kernels run against a model world: a car on
 * a fixed route (ROUTE_1D) and a UGV (planar) whose paths cross the zone, a
 * localiser that meets integrity assumption A1 (error <= 2 sigma), node clocks
 * with offset and +-100 ppm drift, and a network that loses, duplicates,
 * reorders, delays and replays messages within their lifetimes. Faults: coordinator
 * crashes before persisting, after persisting but before sending, or part way
 * through sending; coordinator down time; vehicle controller reboots; a careful
 * operator (CLEAR only with no vehicle inside, moves stuck vehicles out); and, in
 * some walks, a non-compliant UGV that enters without permission.
 * In some walks an emergency stop is latched at random times and resumed after a
 * random time; the latch survives coordinator crashes (the firmware stores it in NVS).
 * Its random draws use a separate stream, so walks without an e-stop are unchanged.
 *
 * Checked at every step: S1 (at most one locally valid lease), S3 (CLEARANCE
 * between grants to different holders), S4 (no grant within T_grace of start),
 * S5 (a locally valid lease is the coordinator's current lease, or the coordinator
 * is down or in BOOT_GRACE), S6/S9 at every entry (valid lease, enough remaining
 * time, a heartbeat younger than T_cl and run_enable younger than T_ctl in real
 * time), S8 (expiry never frees the zone; every FREE emits CLEARANCE), and, with
 * compliant vehicles, physical exclusion and S2 (every grant made with the other
 * vehicle physically outside). While an e-stop is latched: no GRANT leaves, every
 * ZONE_STATUS carries run_enable = 0, and no compliant vehicle moves later than
 * T_ctl (+ one step) after the latch.
 *
 * Usage: coord_explore [walks] [seconds_per_walk] [seed] [-v]
 */
#include <inttypes.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "pm_client.h"
#include "pm_coord.h"

#define DT 20u
#define NV 2
#define CAR 7
#define UGV 8
#define ZONE 1
#define REG 1
#define NMSG 160
#define NREPLAY 32

static uint64_t rs;
static uint64_t rnd(void) {
    rs ^= rs << 13;
    rs ^= rs >> 7;
    rs ^= rs << 17;
    return rs;
}
static uint32_t rr(uint32_t n) { return n ? (uint32_t)(rnd() % n) : 0; }
static int chance(uint32_t per_mille) { return rr(1000) < per_mille; }

/* E-stop decisions draw from their own stream. */
static uint64_t rs2;
static uint32_t rr2(uint32_t n) {
    rs2 ^= rs2 << 13;
    rs2 ^= rs2 >> 7;
    rs2 ^= rs2 << 17;
    return n ? (uint32_t)(rs2 % n) : 0;
}

static pm_zone_timing_t T;
static pm_zone_geom_t G;

/* ------------------------------------------------------------- world */

typedef struct {
    uint8_t id;
    int32_t p; /* path coordinate, mm */
    int32_t start, req_pt, stop_pt, release_pt, end_pt;
    bool committed, exited_called;
    uint32_t stuck_since;
    pm_client_t cl;
    bool alive;
    uint32_t down_until;
    int64_t off;
    int32_t ppm;
    uint32_t status_created;   /* real creation time of the latest accepted heartbeat */
    uint32_t next_est;
    bool noncompliant;
    uint32_t laps;
} veh_t;

typedef struct {
    pm_coord_t k;
    bool alive;
    uint32_t down_until, boot_real;
    int64_t off;
    int32_t ppm;
    uint16_t nvs_epoch;
    pm_holder_rec_t nvs;
    bool nvs_estop;           /* the latched e-stop, restored at boot */
    uint32_t uncertain_since;
} coord_t;

enum { M_C2V = 1, M_V2C, M_EST };
typedef struct {
    uint8_t kind, dst, src, hop;
    uint32_t sent, hold_until;
    uint16_t lifetime;
    union {
        pm_coord_out_t co;
        pm_client_out_t cl;
        pm_est_t est;
    } u;
} msg_t;

static veh_t V[NV];
static coord_t C;
static msg_t net[NMSG];
static int nnet;
static msg_t replay[NREPLAY];
static int nreplay, replay_i;
static uint32_t now_real;

/* Walk parameters (per mille unless noted). */
static struct {
    uint32_t loss, dup, delay, deliver, coord_crash, call_crash, reboot, replay;
    bool noncompliant;
    uint32_t estop; /* latches per 10000 steps while not latched */
} P;
static uint32_t estop_since, estop_until; /* real times of the latch and the planned resume */

/* Monitors. */
static uint8_t mon_last_holder;
static bool mon_cleared;
static bool violated;
static uint64_t walk_seed;
static int verbose;

/* Coverage. */
static struct {
    uint64_t steps, calls, msgs, delivered, lost, dups, delayed, replays;
    uint64_t ev[16], trans[5][5], alerts[4];
    uint64_t crash_mode[4], reboots, op_clear, op_move, entries, crossings[NV], stopped_in_zone;
    uint64_t x01_stale_release, dup_dropped, resend, release_decl;
    uint64_t estops, estop_resumes, estop_restored, estop_waits;
} K;

#define HSET_BITS 22
static uint64_t *hset;
static uint64_t hset_n;
static uint64_t *tset;
static uint64_t tset_n;

static bool set_add(uint64_t *set, uint64_t *n, unsigned bits, uint64_t key) {
    key = key * 0x9E3779B97F4A7C15ull + 1;
    uint64_t mask = (1ull << bits) - 1, i = (key ^ (key >> 29)) & mask;
    while (set[i]) {
        if (set[i] == key) return false;
        i = (i + 1) & mask;
    }
    if (*n * 10 > mask * 9) return false; /* full: stop counting */
    set[i] = key;
    (*n)++;
    return true;
}

/* -------------------------------------------------------- trace ring */

#define NTRACE 64
static char trace[NTRACE][160];
static int trace_i;
static void tr(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(trace[trace_i], sizeof trace[0], fmt, ap);
    va_end(ap);
    if (verbose) printf("%8u %s\n", now_real, trace[trace_i]);
    trace_i = (trace_i + 1) % NTRACE;
}

static void fail(const char *what) {
    if (violated) return;
    violated = true;
    printf("VIOLATION %s at t=%u ms, walk seed %" PRIu64 "\n", what, now_real, walk_seed);
    printf("  coordinator %s state %s holder %u prev %08x cur %08x\n", C.alive ? "up" : "down",
           pm_zone_state_name(C.k.state), C.k.rec.holder, (unsigned)C.k.rec.prev, (unsigned)C.k.rec.cur);
    for (int v = 0; v < NV; v++)
        printf("  vehicle %u p=%d phase %s lease %08x committed %d\n", V[v].id, V[v].p,
               pm_client_phase_name(V[v].cl.phase), (unsigned)V[v].cl.lease_id, V[v].committed);
    printf("  last events:\n");
    for (int i = 0; i < NTRACE; i++) {
        const char *s = trace[(trace_i + i) % NTRACE];
        if (s[0]) printf("    %s\n", s);
    }
}

/* ------------------------------------------------------------- clocks */

static uint32_t local(int64_t off, int32_t ppm, uint32_t t) {
    return (uint32_t)(off + (int64_t)t + ((int64_t)t * ppm) / 1000000);
}
static uint32_t c_now(void) { return local(C.off, C.ppm, now_real); }
static uint32_t v_now(int v) { return local(V[v].off, V[v].ppm, now_real); }

/* ----------------------------------------------------------- geometry */

static bool phys_inside(int v) {
    if (V[v].id == CAR) return V[v].p + 100 >= G.s_entry_mm && V[v].p - 150 <= G.s_exit_mm;
    return V[v].p + 391 >= G.x_min_mm && V[v].p - 391 <= G.x_max_mm; /* y = 0 */
}

static int vidx(uint8_t id) { return id == CAR ? 0 : id == UGV ? 1 : -1; }

/* ------------------------------------------------------------ network */

static void enqueue(const msg_t *m) {
    if (nnet >= NMSG) { K.lost++; return; }
    msg_t x = *m;
    x.hold_until = x.sent + (chance(P.delay) ? (K.delayed++, rr(x.lifetime)) : rr(40));
    net[nnet++] = x;
}

static void net_send(msg_t *m) {
    K.msgs++;
    m->hop = (uint8_t)rr(3);
    if (chance(P.loss)) { K.lost++; return; }
    enqueue(m);
    if (chance(P.dup)) { K.dups++; enqueue(m); }
    if (m->kind == M_V2C) { /* kept for later replay within its lifetime */
        replay[replay_i] = *m;
        replay_i = (replay_i + 1) % NREPLAY;
        if (nreplay < NREPLAY) nreplay++;
    }
}

/* --------------------------------------------------- coordinator glue */

static void coord_monitor(uint32_t lnow) {
    int frees = 0, clears = 0;
    for (int i = 0; i < C.k.out_n; i++) {
        const pm_coord_out_t *o = &C.k.out[(C.k.out_head + i) % PM_COORD_OUTBOX];
        if (o->kind == PM_CO_GRANT && lnow - C.k.start_ms < T.t_grace_ms) fail("S4 grant within T_grace");
        if (C.k.estop) {
            if (o->kind == PM_CO_GRANT) fail("E-stop: GRANT while latched");
            if (o->kind == PM_CO_STATUS && o->u.status.run_enable) fail("E-stop: run_enable 1 while latched");
            if (o->kind == PM_CO_WAIT) K.estop_waits++;
        }
        if (o->kind == PM_CO_CLEARANCE) { clears++; mon_cleared = true; }
        if (o->kind == PM_CO_ALERT && o->u.alert.code < 4) K.alerts[o->u.alert.code]++;
        if (o->kind != PM_CO_EVENT) continue;
        uint8_t code = o->u.event.code;
        if (code < 16) K.ev[code]++;
        if (code == PM_EV_STATE && o->u.event.a < 5 && o->u.event.b < 5 && o->u.event.a != o->u.event.b)
            K.trans[o->u.event.a][o->u.event.b]++;
        if (code == PM_EV_STATE && o->u.event.b == PM_ZS_FREE) {
            frees++;
            if (o->u.event.a == PM_ZS_GRANTED) fail("S8 GRANTED -> FREE");
        }
        if (code == PM_EV_GRANT_NEW || code == PM_EV_GRANT_EVAC) {
            if (mon_last_holder && o->u.event.mobile != mon_last_holder && !mon_cleared)
                fail("S3 grant to another holder without CLEARANCE");
            mon_last_holder = o->u.event.mobile;
            mon_cleared = false;
        }
        if (code == PM_EV_GRANT_NEW || code == PM_EV_GRANT_EVAC || code == PM_EV_GRANT_RENEW) {
            int v = vidx(o->u.event.mobile);
            if (v >= 0 && !P.noncompliant && phys_inside(1 - v)) fail("S2 grant with the other vehicle inside");
            tr("coord %s %u lease %08x", pm_coord_event_name(code), o->u.event.mobile,
               (unsigned)o->u.event.lease_id);
        } else if (code == PM_EV_STATE) {
            tr("coord %s -> %s (%s)", pm_zone_state_name(o->u.event.a), pm_zone_state_name(o->u.event.b),
               pm_coord_why_name((uint8_t)o->u.event.value));
        } else if (code == PM_EV_RELEASE_IGNORED) {
            tr("coord RELEASE_IGNORED %u lease %08x cur %08x", o->u.event.mobile,
               (unsigned)o->u.event.lease_id, (unsigned)o->u.event.value);
            if (o->u.event.a == PM_ZS_GRANTED && o->u.event.mobile == C.k.rec.holder) K.x01_stale_release++;
        } else if (code == PM_EV_DROP_DUP) {
            K.dup_dropped++;
        } else if (code == PM_EV_GRANT_RESEND) {
            K.resend++;
        } else if (code == PM_EV_RELEASE_DECL) {
            K.release_decl++;
        }
    }
    if (frees != clears) fail("S8 FREE without CLEARANCE");
}

static void coord_crash(int mode) {
    K.crash_mode[mode]++;
    tr("coordinator crash (mode %d)", mode);
    C.alive = false;
    C.down_until = now_real + rr(4000);
}

/* Persist, send, or crash somewhere in between. */
static void coord_after_call(void) {
    K.calls++;
    coord_monitor(c_now());
    int mode = chance(P.call_crash) ? (int)rr(3) : -1;
    pm_holder_rec_t rec;
    if (pm_coord_persist_pending(&C.k, &rec)) {
        if (mode == 0) { coord_crash(0); return; }
        C.nvs = rec;
        pm_coord_persist_done(&C.k);
    }
    if (mode == 1) { coord_crash(1); return; }
    int cut = mode == 2 ? (int)rr((uint32_t)C.k.out_n + 1) : 1 << 30, sent = 0;
    pm_coord_out_t o;
    while (pm_coord_pop(&C.k, &o)) {
        if (sent++ >= cut) continue; /* lost with the crash */
        if (o.kind == PM_CO_EVENT || o.kind == PM_CO_ALERT) continue;
        for (int v = 0; v < NV; v++) {
            if (o.dst != PM_NODE_BROADCAST && o.dst != V[v].id) continue;
            msg_t m;
            memset(&m, 0, sizeof m);
            m.kind = M_C2V;
            m.dst = (uint8_t)v;
            m.sent = now_real;
            m.lifetime = o.lifetime_ms;
            m.u.co = o;
            net_send(&m);
        }
    }
    if (mode == 2) coord_crash(2);
}

static void coord_boot(void) {
    C.nvs_epoch++;
    C.alive = true;
    C.boot_real = now_real;
    C.uncertain_since = 0;
    pm_coord_init(&C.k, &T, &G, C.nvs_epoch, &C.nvs, c_now());
    if (C.nvs_estop) { /* restored before the first heartbeat, as the firmware does */
        pm_coord_set_estop(&C.k, c_now(), true);
        K.estop_restored++;
    }
    tr("coordinator boot epoch %u record %u/%08x/%08x%s", C.nvs_epoch, C.nvs.holder, (unsigned)C.nvs.prev,
       (unsigned)C.nvs.cur, C.nvs_estop ? " e-stop restored" : "");
    coord_after_call();
}

/* ------------------------------------------------------ vehicle glue */

static void veh_send(int v) {
    pm_client_out_t o;
    while (pm_client_pop(&V[v].cl, &o)) {
        msg_t m;
        memset(&m, 0, sizeof m);
        m.kind = M_V2C;
        m.src = (uint8_t)v;
        m.sent = now_real;
        m.lifetime = o.lifetime_ms;
        m.u.cl = o;
        net_send(&m);
    }
}

static void veh_boot(int v) {
    pm_client_cfg_t cfg = {V[v].id, ZONE, 1, 2, 0, 6000};
    pm_client_init(&V[v].cl, &T, &cfg, (uint32_t)rnd() | 1u, v_now(v));
    V[v].alive = true;
    V[v].status_created = 0;
}

static void veh_estimate(int v) {
    uint32_t st = rr(100);
    uint8_t state = st < 85 ? PM_STATE_VALID : st < 93 ? PM_STATE_DEGRADED : PM_STATE_LOST;
    bool car = V[v].id == CAR;
    uint32_t sigma = state == PM_STATE_VALID ? (car ? 100 : 150) : (car ? 250 : 350);
    int32_t ex = (int32_t)rr(4 * sigma + 1) - (int32_t)(2 * sigma); /* A1: |error| <= 2 sigma */
    int32_t ey = car ? 0 : (int32_t)rr(4 * sigma + 1) - (int32_t)(2 * sigma);
    msg_t m;
    memset(&m, 0, sizeof m);
    m.kind = M_EST;
    m.src = (uint8_t)v;
    m.sent = now_real;
    m.lifetime = 500;
    pm_est_t *e = &m.u.est;
    e->mode = car ? PM_MODE_ROUTE_1D : PM_MODE_MULTILAT_2D;
    e->state = state;
    e->x_mm = V[v].p + ex;
    e->y_mm = ey;
    e->sigma_mm = sigma;
    e->reg_version = REG;
    net_send(&m);
    if (V[v].alive) { /* the vehicle knows its own estimate */
        pm_pose_sum p = {e->mode, state, e->x_mm, e->y_mm, 0};
        pm_client_set_pose(&V[v].cl, &p, v_now(v));
    }
}

/* Compliant control: motion only with run_enable; cross the stop point only
 * with pm_client_may_enter(); move in the zone only with may_move_in_zone(). */
static void veh_control(int v) {
    veh_t *x = &V[v];
    if (!x->alive) return;
    uint32_t lt = v_now(v);
    pm_client_t *c = &x->cl;
    bool run = pm_client_run_enabled(c, lt);
    int32_t step = 10; /* 500 mm/s */
    bool moved = false;
    if (!x->committed) {
        if (x->p >= x->req_pt) pm_client_request(c, lt);
        if (x->p < x->stop_pt) {
            if (run) {
                x->p = x->p + step > x->stop_pt ? x->stop_pt : x->p + step;
                moved = true;
            }
        } else {
            bool rogue = x->noncompliant && chance(3);
            if (pm_client_may_enter(c, lt) || rogue) {
                if (!rogue) {
                    K.entries++;
                    if (!pm_client_lease_valid(c, lt)) fail("S6 entry without a valid lease");
                    if (pm_client_lease_remaining_ms(c, lt) < T.t_cross_max_ms + T.entry_margin_ms)
                        fail("S6 entry with too little lease time");
                    if (x->status_created == 0 || now_real - x->status_created >= T.t_cl_ms + 2)
                        fail("S9 entry without a fresh coordinator heartbeat");
                    if (now_real - x->status_created >= T.t_ctl_ms + 2) fail("entry on an expired run_enable");
                }
                tr("vehicle %u %s at p=%d lease %08x", x->id, rogue ? "ENTERS WITHOUT PERMISSION" : "enters",
                   x->p, (unsigned)c->lease_id);
                pm_client_entered(c, lt);
                x->committed = true;
                x->exited_called = false;
                x->stuck_since = now_real;
            }
        }
    } else {
        bool can = x->exited_called ? run
                                    : (pm_client_phase(c) == PM_CL_INSIDE && pm_client_may_move_in_zone(c, lt));
        if (x->noncompliant && !x->exited_called) can = true;
        if (can) {
            x->p += step;
            moved = true;
        }
        if (!x->exited_called && x->p > x->release_pt) {
            pm_client_exited(c, lt);
            x->exited_called = true;
            K.crossings[v]++;
            tr("vehicle %u exits, releases", x->id);
        }
        if (x->p >= x->end_pt) {
            x->p = x->start;
            x->committed = false;
            x->laps++;
        }
    }
    if (moved && !x->noncompliant && C.nvs_estop && now_real - estop_since > T.t_ctl_ms + DT)
        fail("E-stop: vehicle moved more than T_ctl after the latch");
    if (moved || !x->committed || x->exited_called) x->stuck_since = now_real;
    if (pm_client_phase(c) == PM_CL_STOPPED_IN_ZONE) K.stopped_in_zone++;
}

/* --------------------------------------------------------- delivery */

static void deliver(msg_t *m) {
    uint32_t true_age = now_real - m->sent;
    uint32_t u = pm_age_unc_ms(m->hop);
    uint32_t unc = rr(u + 1); /* uncaptured part of the age, at most u */
    uint32_t hdr_age = true_age > unc ? true_age - unc : 0;
    if (hdr_age >= m->lifetime) return; /* receivers drop expired frames */
    K.delivered++;
    pm_rx_t rx;
    rx.hop_count = m->hop;
    rx.age_ms = (uint16_t)(hdr_age > 0xFFFF ? 0xFFFF : hdr_age);
    if (m->kind == M_C2V) {
        int v = m->dst;
        if (!V[v].alive) return;
        pm_client_t *c = &V[v].cl;
        uint32_t lt = v_now(v);
        const pm_coord_out_t *o = &m->u.co;
        rx.src = 50;
        switch (o->kind) {
        case PM_CO_STATUS: {
            uint16_t e = c->epoch, s = c->hb_seq;
            bool had = c->have_status;
            pm_client_on_status(c, lt, &rx, &o->u.status);
            if (!had || c->epoch != e || c->hb_seq != s) V[v].status_created = m->sent;
            break;
        }
        case PM_CO_GRANT: pm_client_on_grant(c, lt, &rx, &o->u.grant); break;
        case PM_CO_WAIT: pm_client_on_wait(c, lt, &rx, &o->u.wait); break;
        case PM_CO_ACK: pm_client_on_ack(c, lt, &rx, &o->u.ack); break;
        case PM_CO_CLEARANCE: pm_client_on_clearance(c, lt, &rx, &o->u.clearance); break;
        default: break;
        }
        veh_send(v);
    } else if (m->kind == M_V2C) {
        if (!C.alive) return;
        rx.src = V[m->src].id;
        const pm_client_out_t *o = &m->u.cl;
        if (o->type == PM_T_ZONE_REQUEST) pm_coord_on_request(&C.k, c_now(), &rx, &o->u.request);
        else if (o->type == PM_T_ZONE_RENEW) pm_coord_on_renew(&C.k, c_now(), &rx, &o->u.renew);
        else pm_coord_on_release(&C.k, c_now(), &rx, &o->u.release);
        coord_after_call();
    } else {
        if (!C.alive) return;
        pm_est_t e = m->u.est;
        e.age_ms = hdr_age + u; /* the receiver's upper bound */
        pm_coord_on_estimate(&C.k, c_now(), V[m->src].id, &e);
        coord_after_call();
    }
}

/* -------------------------------------------------------- invariants */

static void check_state(void) {
    int holders = 0;
    for (int v = 0; v < NV; v++) {
        if (!V[v].alive) continue;
        uint32_t lt = v_now(v);
        if (!pm_client_lease_valid(&V[v].cl, lt)) continue;
        holders++;
        uint32_t L = V[v].cl.lease_id;
        if (!C.alive) continue;
        if (C.k.epoch == PM_LEASE_EPOCH(L)) {
            if (!(C.k.state == PM_ZS_GRANTED && C.k.rec.holder == V[v].id && C.k.rec.cur == L))
                fail("S5 client lease is not the coordinator's current lease");
        } else if (C.k.state != PM_ZS_BOOT_GRACE) {
            fail("S5 lease from another incarnation outlives BOOT_GRACE");
        }
    }
    if (holders > 1) fail("S1 two locally valid leases");
    if (!P.noncompliant && phys_inside(0) && phys_inside(1)) fail("physical exclusion");
}

static uint64_t abstract_state(void) {
    uint64_t h = 0;
    h = h * 2 + C.alive;
    h = h * 8 + (C.alive ? C.k.state : 7);
    h = h * 4 + (C.k.rec.holder == CAR ? 1 : C.k.rec.holder == UGV ? 2 : 0);
    h = h * 2 + (C.k.rec.prev == PM_LEASE_NONE);
    h = h * 2 + (C.k.rec.prev == C.k.rec.cur);
    h = h * 2 + C.k.release_seen;
    h = h * 2 + C.k.intrusion;
    h = h * 2 + C.nvs_estop;
    h = h * 4 + (C.k.queue_n > 3 ? 3 : C.k.queue_n);
    for (int v = 0; v < NV; v++) {
        veh_t *x = &V[v];
        int region = !x->committed ? (x->p < x->req_pt ? 0 : x->p < x->stop_pt ? 1 : 2)
                                   : (phys_inside(v) ? 3 : x->exited_called ? 4 : 5);
        h = h * 2 + x->alive;
        h = h * 8 + x->cl.phase;
        h = h * 8 + (uint64_t)region;
        h = h * 2 + pm_client_lease_valid(&x->cl, v_now(v));
        h = h * 2 + x->cl.want;
    }
    int cnt[8] = {0};
    for (int i = 0; i < nnet; i++) {
        int t = -1;
        if (net[i].kind == M_V2C)
            t = net[i].u.cl.type == PM_T_ZONE_REQUEST ? 0 : net[i].u.cl.type == PM_T_ZONE_RENEW ? 1 : 2;
        else if (net[i].kind == M_C2V)
            t = net[i].u.co.kind == PM_CO_GRANT ? 3 : net[i].u.co.kind == PM_CO_WAIT ? 4
                : net[i].u.co.kind == PM_CO_ACK ? 5 : net[i].u.co.kind == PM_CO_CLEARANCE ? 6 : -1;
        if (t >= 0 && cnt[t] < 2) cnt[t]++;
    }
    for (int t = 0; t < 7; t++) h = h * 3 + (uint64_t)cnt[t];
    return h;
}

/* -------------------------------------------------------------- walk */

static void setup_world(void) {
    pm_zone_timing_default(&T);
    T.t_cross_max_ms = 6000;
    T.lease_ms = 10000;
    T.drift_ms = T.lease_ms / 5000 + 10;
    T.t_grace_ms = 10400;
    memset(&G, 0, sizeof G);
    G.zone_id = ZONE;
    G.reg_version = REG;
    G.s_stop_mm = 0;
    G.s_entry_mm = 1200;
    G.s_exit_mm = 2200;
    G.x_min_mm = 1200;
    G.x_max_mm = 2200;
    G.y_min_mm = -500;
    G.y_max_mm = 500;
    G.k_x100 = 245;
    G.margin_mm = 50;
    G.n_mobiles = 2;
    G.mobile[0] = (pm_mobile_cfg_t){CAR, PM_MOB_ROUTE_1D, 100, 150, 60, 500, 150, 300};
    G.mobile[1] = (pm_mobile_cfg_t){UGV, PM_MOB_PLANAR, 300, 300, 250, 500, 204, 408};
}

static void walk(uint64_t seed, uint32_t seconds) {
    walk_seed = seed;
    rs = seed * 0x9E3779B97F4A7C15ull + 0x632BE59BD9B4E019ull;
    if (!rs) rs = 1;
    for (int i = 0; i < 8; i++) rnd();
    static const uint32_t loss[] = {0, 20, 100, 300}, dup[] = {0, 20, 80}, delay[] = {0, 20, 100};
    P.loss = loss[rr(4)];
    P.dup = dup[rr(3)];
    P.delay = delay[rr(3)];
    P.deliver = 300 + rr(600);
    static const uint32_t crash[] = {0, 1, 4};
    P.coord_crash = crash[rr(3)]; /* per 2000 steps */
    P.call_crash = chance(500) ? 3 : 0;
    P.reboot = chance(500) ? 1 : 0;
    P.replay = chance(500) ? 5 : 0;
    P.noncompliant = chance(150);
    rs2 = seed * 0xD1B54A32D192ED03ull + 0x8CB92BA72F3D8DD7ull;
    if (!rs2) rs2 = 1;
    static const uint32_t estop[] = {0, 0, 2, 6};
    P.estop = estop[rr2(4)];
    memset(V, 0, sizeof V);
    memset(&C, 0, sizeof C);
    nnet = nreplay = replay_i = 0;
    mon_last_holder = 0;
    mon_cleared = false;
    memset(trace, 0, sizeof trace);
    now_real = 0;
    /* Short laps: the same vehicle can be re-granted while its last RELEASE is still alive. */
    V[0] = (veh_t){.id = CAR, .p = -1200 + (int32_t)rr(1000), .start = -1200, .req_pt = -1200,
                   .stop_pt = 0, .release_pt = 2200, .end_pt = 2600};
    V[1] = (veh_t){.id = UGV, .p = -1500 + (int32_t)rr(800), .start = -1500, .req_pt = -1500,
                   .stop_pt = -600, .release_pt = 2200, .end_pt = 2800};
    V[1].noncompliant = P.noncompliant;
    C.off = (int64_t)rr(1u << 30);
    C.ppm = (int32_t)rr(201) - 100;
    C.nvs_epoch = (uint16_t)rr(50);
    coord_boot();
    for (int v = 0; v < NV; v++) {
        V[v].off = (int64_t)rr(1u << 30);
        V[v].ppm = (int32_t)rr(201) - 100;
        V[v].next_est = rr(150);
        veh_boot(v);
    }
    uint64_t prev = 0;
    for (uint32_t steps = seconds * 1000u / DT; steps && !violated; steps--) {
        now_real += DT;
        K.steps++;
        /* Emergency stop: latched at the coordinator (when it is up to hear it), resumed later. */
        if (P.estop && C.alive && !C.nvs_estop && rr2(10000) < P.estop) {
            C.nvs_estop = true;
            estop_since = now_real;
            estop_until = now_real + 300 + rr2(12000);
            K.estops++;
            tr("e-stop latched");
            pm_coord_set_estop(&C.k, c_now(), true);
            coord_after_call();
        } else if (C.nvs_estop && C.alive && now_real >= estop_until) {
            C.nvs_estop = false;
            K.estop_resumes++;
            tr("e-stop resumed");
            pm_coord_set_estop(&C.k, c_now(), false);
            coord_after_call();
        }
        /* Restarts and faults. */
        if (!C.alive && now_real >= C.down_until) coord_boot();
        else if (C.alive && rr(2000) < P.coord_crash) coord_crash(3);
        for (int v = 0; v < NV; v++) {
            if (!V[v].alive && now_real >= V[v].down_until) {
                veh_boot(v);
                tr("vehicle %u controller reboot at p=%d", V[v].id, V[v].p);
            } else if (V[v].alive && rr(3000) < P.reboot) {
                V[v].alive = false;
                V[v].down_until = now_real + rr(2000);
                K.reboots++;
            }
        }
        /* Localiser. */
        for (int v = 0; v < NV; v++)
            if (now_real >= V[v].next_est) {
                veh_estimate(v);
                V[v].next_est = now_real + 100 + rr(100);
            }
        /* Nodes. */
        if (C.alive) {
            pm_coord_tick(&C.k, c_now());
            coord_after_call();
        }
        for (int v = 0; v < NV; v++) {
            veh_control(v);
            if (V[v].alive) {
                pm_client_tick(&V[v].cl, v_now(v));
                veh_send(v);
            }
        }
        /* Network: random order, each ready message delivered with probability P.deliver. */
        if (nreplay && chance(P.replay)) {
            msg_t m = replay[rr((uint32_t)nreplay)];
            if (now_real - m.sent < m.lifetime) {
                K.replays++;
                enqueue(&m);
            }
        }
        for (int i = nnet - 1; i > 0; i--) {
            int j = (int)rr((uint32_t)i + 1);
            msg_t t = net[i];
            net[i] = net[j];
            net[j] = t;
        }
        for (int i = 0; i < nnet && !violated;) {
            if ((int32_t)(now_real - net[i].hold_until) >= 0 && chance(P.deliver)) {
                msg_t m = net[i];
                net[i] = net[--nnet];
                deliver(&m);
                check_state();
            } else if (now_real - net[i].sent >= net[i].lifetime + 100u) {
                net[i] = net[--nnet]; /* expired in the mesh */
            } else {
                i++;
            }
        }
        /* Operator: CLEAR only with nobody physically inside; move stuck vehicles out. */
        if (C.alive && C.k.state == PM_ZS_UNCERTAIN) {
            if (!C.uncertain_since) C.uncertain_since = now_real;
            if (now_real - C.uncertain_since > 6000 && !phys_inside(0) && !phys_inside(1) && chance(20)) {
                K.op_clear++;
                tr("operator CLEAR");
                pm_coord_operator_clear(&C.k, c_now());
                coord_after_call();
            }
        } else {
            C.uncertain_since = 0;
        }
        for (int v = 0; v < NV; v++) {
            veh_t *x = &V[v];
            if (x->committed && !x->exited_called && now_real - x->stuck_since > 5000 && chance(20)) {
                K.op_move++;
                tr("operator moves vehicle %u out from p=%d", x->id, x->p);
                x->p = x->start;
                x->committed = false;
                x->stuck_since = now_real;
                if (x->alive) {
                    pm_client_exited(&x->cl, v_now(v));
                    veh_send(v);
                }
            }
        }
        check_state();
        uint64_t s = abstract_state();
        set_add(hset, &hset_n, HSET_BITS, s);
        set_add(tset, &tset_n, HSET_BITS + 1, s * 1000003ull ^ (prev + 0x51ED27ull));
        prev = s;
    }
}

int main(int argc, char **argv) {
    uint32_t walks = 200, seconds = 90;
    uint64_t seed = 1;
    int pos = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-v")) { verbose = 1; continue; }
        if (pos == 0) walks = (uint32_t)strtoul(argv[i], NULL, 10);
        else if (pos == 1) seconds = (uint32_t)strtoul(argv[i], NULL, 10);
        else if (pos == 2) seed = strtoull(argv[i], NULL, 10);
        pos++;
    }
    setup_world();
    if (pm_zone_config_check(&T, &G) != PM_CFG_OK) {
        printf("model configuration rejected\n");
        return 2;
    }
    hset = calloc(1ull << HSET_BITS, sizeof *hset);
    tset = calloc(1ull << (HSET_BITS + 1), sizeof *tset);
    if (!hset || !tset) return 2;
    uint32_t done = 0;
    for (uint32_t w = 0; w < walks && !violated; w++, done++) walk(seed + w, seconds);
    printf("walks %u x %u s (seeds %" PRIu64 "..%" PRIu64 "), %" PRIu64 " steps of %u ms, %" PRIu64
           " kernel calls\n",
           done, seconds, seed, seed + done - 1, K.steps, DT, K.calls);
    printf("abstract states %" PRIu64 ", abstract transitions %" PRIu64 "\n", hset_n, tset_n);
    printf("messages %" PRIu64 ": delivered %" PRIu64 ", lost %" PRIu64 ", duplicated %" PRIu64
           ", long-delayed %" PRIu64 ", replayed %" PRIu64 "\n",
           K.msgs, K.delivered, K.lost, K.dups, K.delayed, K.replays);
    printf("coordinator crashes: before persist %" PRIu64 ", after persist %" PRIu64 ", mid-send %" PRIu64
           ", idle %" PRIu64 "; controller reboots %" PRIu64 "\n",
           K.crash_mode[0], K.crash_mode[1], K.crash_mode[2], K.crash_mode[3], K.reboots);
    printf("grants: new %" PRIu64 ", renew %" PRIu64 ", evacuation %" PRIu64 ", re-sent %" PRIu64
           "; duplicates dropped %" PRIu64 ", stale dropped %" PRIu64 "\n",
           K.ev[PM_EV_GRANT_NEW], K.ev[PM_EV_GRANT_RENEW], K.ev[PM_EV_GRANT_EVAC], K.resend,
           K.dup_dropped, K.ev[PM_EV_DROP_STALE]);
    printf("releases ignored %" PRIu64 " (stale RELEASE from the current holder after a re-grant: %" PRIu64
           "), NONE declarations %" PRIu64 "\n",
           K.ev[PM_EV_RELEASE_IGNORED], K.x01_stale_release, K.release_decl);
    printf("entries %" PRIu64 ", crossings car %" PRIu64 " UGV %" PRIu64 ", operator clears %" PRIu64
           ", operator move-outs %" PRIu64 ", alerts intrusion %" PRIu64 " holder-lost %" PRIu64
           " stuck %" PRIu64 "\n",
           K.entries, K.crossings[0], K.crossings[1], K.op_clear, K.op_move, K.alerts[PM_ALERT_INTRUSION],
           K.alerts[PM_ALERT_HOLDER_LOST], K.alerts[PM_ALERT_STUCK_IN_ZONE]);
    printf("e-stops %" PRIu64 ", resumes %" PRIu64 ", restored after a coordinator restart %" PRIu64
           ", WAITs while latched %" PRIu64 "\n",
           K.estops, K.estop_resumes, K.estop_restored, K.estop_waits);
    printf("transitions:");
    for (int a = 0; a < 5; a++)
        for (int b = 0; b < 5; b++)
            if (K.trans[a][b])
                printf(" %s->%s %" PRIu64, pm_zone_state_name((uint8_t)a), pm_zone_state_name((uint8_t)b),
                       K.trans[a][b]);
    printf("\n%s\n", violated ? "RESULT: VIOLATION" : "RESULT: no invariant violated");
    free(hset);
    free(tset);
    return violated ? 1 : 0;
}
