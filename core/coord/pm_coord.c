/* pm_coord: zone coordinator kernel. See pm_coord.h for the contract and
 * IF-COORDINATION 4.10 for the state machine this follows. */
#include "pm_coord.h"

#include <string.h>

#define WAIT_OK 0xFFu /* predicate holds */

/* ------------------------------------------------------------------ outbox */

static void push(pm_coord_t *c, const pm_coord_out_t *o) {
    if (c->out_n >= PM_COORD_OUTBOX) { c->out_dropped++; return; }
    if (c->out_n == PM_COORD_OUTBOX - 1) { /* keep the last slot to report the overflow */
        c->out_dropped++;
        pm_coord_out_t f;
        memset(&f, 0, sizeof f);
        f.kind = PM_CO_EVENT;
        f.dst = PM_NODE_BROADCAST;
        f.t_ms = o->t_ms;
        f.u.event.code = PM_EV_OUTBOX_FULL;
        f.u.event.value = c->out_dropped;
        o = &f;
        c->out[(c->out_head + c->out_n) % PM_COORD_OUTBOX] = *o;
        c->out_n++;
        return;
    }
    c->out[(c->out_head + c->out_n) % PM_COORD_OUTBOX] = *o;
    c->out_n++;
}

static void out_init(pm_coord_out_t *o, uint8_t kind, uint8_t type, uint8_t dst, uint32_t now,
                     uint32_t lifetime) {
    memset(o, 0, sizeof *o);
    o->kind = kind;
    o->type = type;
    o->dst = dst;
    o->t_ms = now;
    o->lifetime_ms = (uint16_t)(lifetime > 0xFFFFu ? 0xFFFFu : lifetime);
}

static void ev(pm_coord_t *c, uint32_t now, uint8_t code, uint8_t mobile, uint8_t a, uint8_t b,
               uint32_t lease, uint32_t value) {
    pm_coord_out_t o;
    out_init(&o, PM_CO_EVENT, 0, PM_NODE_BROADCAST, now, 0);
    o.u.event.code = code;
    o.u.event.mobile = mobile;
    o.u.event.a = a;
    o.u.event.b = b;
    o.u.event.lease_id = lease;
    o.u.event.value = value;
    push(c, &o);
}

static void alert(pm_coord_t *c, uint32_t now, uint8_t code, uint8_t mobile) {
    pm_coord_out_t o;
    out_init(&o, PM_CO_ALERT, 0, PM_NODE_BROADCAST, now, 2000);
    o.u.alert.code = code;
    o.u.alert.mobile = mobile;
    push(c, &o);
}

static uint8_t queue_pos(const pm_coord_t *c, uint8_t id) {
    for (uint8_t i = 0; i < c->queue_n; i++)
        if (c->queue_id[i] == id) return (uint8_t)(i + 1);
    return 0;
}

static void send_wait(pm_coord_t *c, uint32_t now, uint8_t dst, uint32_t req_id, uint8_t reason) {
    pm_coord_out_t o;
    out_init(&o, PM_CO_WAIT, PM_T_ZONE_GRANT_WAIT, dst, now, c->t.t_req_ms);
    o.u.wait.req_id = req_id;
    o.u.wait.reason = reason;
    o.u.wait.queue_pos = queue_pos(c, dst);
    uint32_t r = c->t.t_retry_ms;
    o.u.wait.retry_after_ms = (uint16_t)(r > 0xFFFFu ? 0xFFFFu : r);
    push(c, &o);
}

static void send_grant(pm_coord_t *c, uint32_t now, uint8_t dst, const pm_zone_grant *g) {
    pm_coord_out_t o;
    out_init(&o, PM_CO_GRANT, PM_T_ZONE_GRANT_WAIT, dst, now, c->t.t_req_ms);
    o.u.grant = *g;
    push(c, &o);
}

/* Broadcast, not unicast: the mesh layer consumes unicast ACKs addressed to a node as
 * replies to its own commands, and this ACK names a lease, not a frame. */
static void send_ack_release(pm_coord_t *c, uint32_t now, uint8_t src, uint32_t lease, uint8_t st) {
    pm_coord_out_t o;
    out_init(&o, PM_CO_ACK, PM_T_ACK, PM_NODE_BROADCAST, now, 1000);
    o.u.ack.acked_origin = src;
    o.u.ack.epoch = (uint8_t)PM_LEASE_EPOCH(lease);
    o.u.ack.acked_id = PM_LEASE_CTR(lease);
    o.u.ack.acked_type = PM_T_ZONE_RELEASE;
    o.u.ack.status = st;
    push(c, &o);
}

static void send_clearance(pm_coord_t *c, uint32_t now, uint32_t lease, uint8_t basis) {
    pm_coord_out_t o;
    out_init(&o, PM_CO_CLEARANCE, PM_T_ZONE_CLEARANCE, PM_NODE_BROADCAST, now, 2000);
    o.u.clearance.lease_id = lease;
    o.u.clearance.basis = basis;
    o.u.clearance.time_ms = now;
    push(c, &o);
}

/* --------------------------------------------------------------- estimates */

static int mob_idx(const pm_coord_t *c, uint8_t id) {
    if (id == 0) return -1;
    for (int i = 0; i < c->g.n_mobiles; i++)
        if (c->g.mobile[i].id == id) return i;
    return -1;
}

static pm_occ_t occ_now(const pm_coord_t *c, int i, uint32_t now) {
    const pm_coord_mob_t *m = &c->mob[i];
    if (!m->have || !pm_time_ge(now, m->acq_ms)) return m->have ? PM_OCC_UNKNOWN : PM_OCC_UNKNOWN;
    return pm_zone_occupancy(&c->g, &c->t, &c->g.mobile[i], &m->e, now - m->acq_ms);
}

/* K fresh VALID estimates outside, spanning >= t_persist, the latest still outside now. */
static bool confirmed_outside(const pm_coord_t *c, int i, uint32_t now) {
    const pm_coord_mob_t *m = &c->mob[i];
    return m->have && m->streak >= c->t.k_confirm && m->e.state == PM_STATE_VALID &&
           occ_now(c, i, now) == PM_OCC_OUTSIDE;
}

static void ingest(pm_coord_t *c, uint32_t now, int i, const pm_est_t *e) {
    pm_coord_mob_t *m = &c->mob[i];
    uint32_t acq = now - e->age_ms;
    if (m->have && !pm_time_ge(acq, m->acq_ms + 1u)) return; /* not newer: never reduces age */
    uint32_t prev = m->acq_ms;
    bool had = m->have;
    m->e = *e;
    m->acq_ms = acq;
    m->have = true;
    bool qualifies = e->state == PM_STATE_VALID &&
                     pm_zone_occupancy(&c->g, &c->t, &c->g.mobile[i], e, e->age_ms) == PM_OCC_OUTSIDE;
    uint32_t spacing = (c->t.t_persist_ms + c->t.k_confirm - 2u) / (c->t.k_confirm - 1u);
    if (!qualifies) {
        m->streak = 0;
    } else if (m->streak == 0 || !had || acq - prev > c->t.t_occ_ms) {
        m->streak = 1; /* a gap longer than t_occ restarts the confirmation */
        m->streak_ms = acq;
    } else if (acq - m->streak_ms >= spacing) {
        if (m->streak < 255) m->streak++;
        m->streak_ms = acq; /* closer samples (duplicates) are not counted twice */
    }
}

static void ingest_pose(pm_coord_t *c, uint32_t now, int i, const pm_pose_sum *p, const pm_rx_t *rx) {
    pm_est_t e;
    pm_est_from_pose_sum(&e, p, rx, &c->g.mobile[i], c->g.reg_version);
    ingest(c, now, i, &e);
}

static void update_intrusion(pm_coord_t *c, uint32_t now) {
    bool any = false;
    for (int i = 0; i < c->g.n_mobiles; i++) {
        pm_coord_mob_t *m = &c->mob[i];
        uint8_t id = c->g.mobile[i].id;
        if (!m->intruding && id != c->rec.holder && occ_now(c, i, now) == PM_OCC_INSIDE) {
            m->intruding = true;
            alert(c, now, PM_ALERT_INTRUSION, id);
        } else if (m->intruding && confirmed_outside(c, i, now)) {
            m->intruding = false;
            ev(c, now, PM_EV_INTRUSION_CLEAR, id, 0, 0, 0, 0);
        }
        any = any || m->intruding;
    }
    c->intrusion = any;
}

/* ------------------------------------------------------------------- queue */

static void queue_remove(pm_coord_t *c, uint8_t id) {
    for (uint8_t i = 0; i < c->queue_n; i++) {
        if (c->queue_id[i] != id) continue;
        for (uint8_t j = i; j + 1 < c->queue_n; j++) {
            c->queue_id[j] = c->queue_id[j + 1];
            c->queue_seen_ms[j] = c->queue_seen_ms[j + 1];
        }
        c->queue_n--;
        return;
    }
}

static void queue_touch(pm_coord_t *c, uint32_t now, uint8_t id) {
    for (uint8_t i = 0; i < c->queue_n; i++)
        if (c->queue_id[i] == id) { c->queue_seen_ms[i] = now; return; }
    if (c->queue_n < PM_STATUS_MAX_QUEUE) {
        c->queue_id[c->queue_n] = id;
        c->queue_seen_ms[c->queue_n] = now;
        c->queue_n++;
    }
}

static void queue_prune(pm_coord_t *c, uint32_t now) {
    for (uint8_t i = 0; i < c->queue_n;) {
        if (now - c->queue_seen_ms[i] > c->t.t_queue_ms) queue_remove(c, c->queue_id[i]);
        else i++;
    }
}

/* ------------------------------------------------------------- transitions */

static void end_outstanding(pm_coord_t *c, uint32_t now) {
    for (int i = 0; i < PM_COORD_TREQ_SLOTS; i++) {
        if (c->treq[i].used && !c->treq[i].ended) {
            c->treq[i].ended = true;
            c->treq[i].ended_ms = now;
        }
    }
}

static void set_state(pm_coord_t *c, uint32_t now, uint8_t to, uint8_t why) {
    if (c->state == PM_ZS_GRANTED && to != PM_ZS_GRANTED) end_outstanding(c, now);
    ev(c, now, PM_EV_STATE, c->rec.holder, c->state, to, c->rec.cur, why);
    c->state = to;
    if (to == PM_ZS_CLEARING) c->clearing_ms = now;
}

static void set_record(pm_coord_t *c, uint8_t holder, uint32_t prev, uint32_t cur) {
    if (c->rec.holder == holder && c->rec.prev == prev && c->rec.cur == cur) return;
    c->rec.holder = holder;
    c->rec.prev = prev;
    c->rec.cur = cur;
    c->rec_dirty = true;
}

static void to_free(pm_coord_t *c, uint32_t now, uint8_t basis, uint8_t why) {
    uint32_t lease = c->rec.cur;
    set_state(c, now, PM_ZS_FREE, why);
    send_clearance(c, now, lease, basis);
    set_record(c, 0, PM_LEASE_NONE, PM_LEASE_NONE);
    c->release_seen = false;
}

static void advance(pm_coord_t *c, uint32_t now) {
    update_intrusion(c, now);
    int h = mob_idx(c, c->rec.holder);
    switch (c->state) {
    case PM_ZS_BOOT_GRACE:
        if (now - c->start_ms >= c->t.t_grace_ms) {
            bool all = true;
            for (int i = 0; i < c->g.n_mobiles; i++) all = all && confirmed_outside(c, i, now);
            if (all) to_free(c, now, PM_CLR_RESTART_POSITION, PM_WHY_GRACE_CONFIRMED);
            else set_state(c, now, PM_ZS_UNCERTAIN, PM_WHY_GRACE_UNCONFIRMED);
        }
        break;
    case PM_ZS_GRANTED:
        if (pm_time_ge(now, c->lease_end_ms)) { /* S8: expiry never frees the zone */
            set_state(c, now, PM_ZS_UNCERTAIN, PM_WHY_EXPIRED);
            alert(c, now, PM_ALERT_STUCK_IN_ZONE, c->rec.holder);
        }
        break;
    case PM_ZS_CLEARING:
        if (h >= 0 && confirmed_outside(c, h, now)) {
            to_free(c, now, PM_CLR_RELEASE_POSITION, PM_WHY_CONFIRMED);
        } else if (h < 0 || occ_now(c, h, now) == PM_OCC_UNKNOWN) {
            set_state(c, now, PM_ZS_UNCERTAIN, PM_WHY_HOLDER_LOST);
            alert(c, now, PM_ALERT_HOLDER_LOST, c->rec.holder);
        } else if (now - c->clearing_ms >= c->t.t_clear_ms) {
            set_state(c, now, PM_ZS_UNCERTAIN, PM_WHY_CLEAR_TIMEOUT);
            alert(c, now, PM_ALERT_STUCK_IN_ZONE, c->rec.holder);
        }
        break;
    case PM_ZS_UNCERTAIN:
        if (c->release_seen && h >= 0 && confirmed_outside(c, h, now))
            to_free(c, now, PM_CLR_RELEASE_POSITION, PM_WHY_CONFIRMED);
        break;
    default:
        break;
    }
    update_intrusion(c, now); /* the holder may have changed */
    queue_prune(c, now);
}

/* ------------------------------------------------------------- predicates */

static uint8_t others_outside(const pm_coord_t *c, int i, uint32_t now) {
    for (int n = 0; n < c->g.n_mobiles; n++) {
        if (n == i) continue;
        pm_occ_t o = occ_now(c, n, now);
        if (o == PM_OCC_INSIDE) return PM_WAIT_INTRUSION;
        if (o != PM_OCC_OUTSIDE) return PM_WAIT_OCCUPANCY_UNCERTAIN; /* stale, LOST, ambiguous */
    }
    return WAIT_OK;
}

/* S2a, for a new holder in FREE. Returns WAIT_OK or a WAIT reason. */
static uint8_t safety_predicate(const pm_coord_t *c, int i, uint32_t now) {
    if (c->state != PM_ZS_FREE || !c->inputs_healthy || c->estop) return PM_WAIT_OCCUPANCY_UNCERTAIN;
    if (occ_now(c, i, now) == PM_OCC_UNKNOWN || c->mob[i].e.state != PM_STATE_VALID)
        return PM_WAIT_REQUESTER_POSE_INVALID;
    if (c->intrusion) return PM_WAIT_INTRUSION;
    return others_outside(c, i, now);
}

/* S2b, renewal and evacuation for the current or last holder. */
static uint8_t holder_predicate(const pm_coord_t *c, int i, uint32_t presented, uint32_t now) {
    if (c->state == PM_ZS_BOOT_GRACE) return PM_WAIT_BOOT_GRACE;
    if (!c->inputs_healthy || c->estop) return PM_WAIT_OCCUPANCY_UNCERTAIN;
    if (c->rec.holder != c->g.mobile[i].id || presented == PM_LEASE_NONE ||
        (presented != c->rec.prev && presented != c->rec.cur))
        return PM_WAIT_OCCUPANCY_UNCERTAIN; /* a NONE slot never matches */
    if (occ_now(c, i, now) == PM_OCC_UNKNOWN) return PM_WAIT_REQUESTER_POSE_INVALID;
    return others_outside(c, i, now);
}

/* ------------------------------------------------------------------ grants */

static int treq_alloc(const pm_coord_t *c, uint32_t now) {
    for (int i = 0; i < PM_COORD_TREQ_SLOTS; i++)
        if (!c->treq[i].used) return i;
    for (int i = 0; i < PM_COORD_TREQ_SLOTS; i++)
        if (c->treq[i].ended && now - c->treq[i].ended_ms >= c->t.t_req_ms) return i;
    return -1;
}

static void make_grant(const pm_coord_t *c, pm_zone_grant *g, uint32_t req_id, uint32_t lease) {
    memset(g, 0, sizeof *g);
    g->req_id = req_id;
    g->lease_id = lease;
    g->lease_ms = c->t.lease_ms;
    g->enter_by_ms = (uint16_t)c->t.t_enter_ms;
    g->must_exit_by_ms = c->t.lease_ms;
}

/* New lease (FREE -> GRANTED, or evacuation UNCERTAIN -> GRANTED). Returns false
 * when no lease ID or T_req slot is available; nothing changes then. */
static bool grant_new_lease(pm_coord_t *c, uint32_t now, int i, uint32_t req_id, uint32_t presented,
                            bool remember, uint8_t why) {
    int slot = remember ? treq_alloc(c, now) : -1;
    if ((remember && slot < 0) || c->lease_ctr == 0xFFFFu) return false;
    uint8_t id = c->g.mobile[i].id;
    uint32_t lease = PM_LEASE_MAKE(c->epoch, ++c->lease_ctr);
    pm_zone_grant g;
    make_grant(c, &g, req_id, lease);
    set_record(c, id, presented, lease); /* persisted before the GRANT leaves (pop gate) */
    c->lease_end_ms = now + c->t.lease_ms + c->t.drift_ms;
    c->release_seen = false;
    set_state(c, now, PM_ZS_GRANTED, why);
    if (slot >= 0) {
        pm_coord_treq_t *s = &c->treq[slot];
        memset(s, 0, sizeof *s);
        s->used = true;
        s->src = id;
        s->req_id = req_id;
        s->grant = g;
    }
    queue_remove(c, id);
    ev(c, now, why == PM_WHY_EVACUATION ? PM_EV_GRANT_EVAC : PM_EV_GRANT_NEW, id, 0, 0, lease, presented);
    send_grant(c, now, id, &g);
    return true;
}

static void grant_renew(pm_coord_t *c, uint32_t now, int i, uint32_t req_id, uint32_t presented) {
    uint8_t id = c->g.mobile[i].id;
    set_record(c, id, presented, c->rec.cur);
    c->lease_end_ms = now + c->t.lease_ms + c->t.drift_ms;
    pm_zone_grant g;
    make_grant(c, &g, req_id, c->rec.cur);
    ev(c, now, PM_EV_GRANT_RENEW, id, 0, 0, c->rec.cur, presented);
    send_grant(c, now, id, &g);
}

static void answer_free(pm_coord_t *c, uint32_t now, int i, uint32_t req_id) {
    uint8_t id = c->g.mobile[i].id;
    uint8_t r = safety_predicate(c, i, now);
    if (r == WAIT_OK && c->queue_n > 0 && c->queue_id[0] != id) r = PM_WAIT_QUEUE; /* FIFO */
    if (r == WAIT_OK && grant_new_lease(c, now, i, req_id, PM_LEASE_NONE, true, PM_WHY_GRANT)) return;
    if (r == WAIT_OK) r = PM_WAIT_QUEUE; /* no lease ID or T_req slot free */
    if (r == PM_WAIT_REQUESTER_POSE_INVALID) queue_remove(c, id);
    else queue_touch(c, now, id);
    send_wait(c, now, id, req_id, r);
}

/* ------------------------------------------------------------------- API */

void pm_coord_init(pm_coord_t *c, const pm_zone_timing_t *t, const pm_zone_geom_t *g,
                   uint16_t epoch, const pm_holder_rec_t *persisted, uint32_t now_ms) {
    memset(c, 0, sizeof *c);
    c->t = *t;
    c->g = *g;
    if (c->g.n_mobiles > PM_ZONE_MAX_MOBILES) c->g.n_mobiles = PM_ZONE_MAX_MOBILES;
    c->epoch = epoch;
    c->start_ms = now_ms;
    c->state = PM_ZS_BOOT_GRACE;
    if (persisted && persisted->holder != 0) c->rec = *persisted;
    c->inputs_healthy = true;
    c->run_enable = true;
    c->next_hb_ms = now_ms;
    ev(c, now_ms, PM_EV_STATE, c->rec.holder, PM_ZS_BOOT_GRACE, PM_ZS_BOOT_GRACE, c->rec.cur, 0);
}

void pm_coord_on_estimate(pm_coord_t *c, uint32_t now_ms, uint8_t mobile, const pm_est_t *e) {
    int i = mob_idx(c, mobile);
    if (i >= 0) ingest(c, now_ms, i, e);
    advance(c, now_ms);
}

void pm_coord_on_request(pm_coord_t *c, uint32_t now_ms, const pm_rx_t *rx,
                         const pm_zone_request *m) {
    int i = mob_idx(c, rx->src);
    if (i < 0 || m->vehicle != rx->src || m->zone != c->g.zone_id) {
        advance(c, now_ms);
        ev(c, now_ms, PM_EV_DROP_INVALID, rx->src, PM_T_ZONE_REQUEST, 0, 0, m->req_id);
        return;
    }
    ingest_pose(c, now_ms, i, &m->pose, rx);
    advance(c, now_ms);
    uint32_t age = pm_rx_age_ms(rx), lim = c->t.t_req_ms;
    if (m->req_expiry_ms != 0 && m->req_expiry_ms < lim) lim = m->req_expiry_ms;
    if (age > lim) { /* S7 */
        ev(c, now_ms, PM_EV_DROP_STALE, rx->src, PM_T_ZONE_REQUEST, 0, 0, age);
        return;
    }
    for (int s = 0; s < PM_COORD_TREQ_SLOTS; s++) { /* T_req memory of granted (src, req_id) */
        const pm_coord_treq_t *q = &c->treq[s];
        if (!q->used || q->src != rx->src || q->req_id != m->req_id) continue;
        if (!q->ended && c->state == PM_ZS_GRANTED && c->rec.holder == rx->src &&
            c->rec.cur == q->grant.lease_id) {
            if (c->estop) { /* no GRANT leaves under an emergency stop, not even a re-send */
                send_wait(c, now_ms, rx->src, m->req_id, PM_WAIT_OCCUPANCY_UNCERTAIN);
                return;
            }
            ev(c, now_ms, PM_EV_GRANT_RESEND, rx->src, 0, 0, q->grant.lease_id, m->req_id);
            send_grant(c, now_ms, rx->src, &q->grant); /* unchanged: same lease_id and lease_ms */
        } else {
            ev(c, now_ms, PM_EV_DROP_DUP, rx->src, 0, 0, q->grant.lease_id, m->req_id);
        }
        return;
    }
    uint8_t id = rx->src;
    bool holder = id == c->rec.holder;
    switch (c->state) {
    case PM_ZS_BOOT_GRACE:
        queue_touch(c, now_ms, id);
        send_wait(c, now_ms, id, m->req_id, PM_WAIT_BOOT_GRACE);
        return;
    case PM_ZS_FREE:
        answer_free(c, now_ms, i, m->req_id);
        return;
    case PM_ZS_GRANTED: /* a holder's new REQUEST is not a release and gets no second lease */
        if (!holder) queue_touch(c, now_ms, id);
        send_wait(c, now_ms, id, m->req_id,
                  holder ? PM_WAIT_OCCUPANCY_UNCERTAIN : PM_WAIT_GRANTED_OTHER);
        return;
    case PM_ZS_UNCERTAIN:
        if (holder && m->held_lease == PM_LEASE_NONE) { /* release declaration, UNCERTAIN only */
            c->release_seen = true;
            ev(c, now_ms, PM_EV_RELEASE_DECL, id, 0, 0, c->rec.cur, 0);
            advance(c, now_ms);
            if (c->state == PM_ZS_FREE) answer_free(c, now_ms, i, m->req_id);
            else send_wait(c, now_ms, id, m->req_id, PM_WAIT_OCCUPANCY_UNCERTAIN);
            return;
        }
        if (holder) {
            uint8_t r = holder_predicate(c, i, m->held_lease, now_ms);
            if (r == WAIT_OK && grant_new_lease(c, now_ms, i, m->req_id, m->held_lease, true,
                                                PM_WHY_EVACUATION))
                return;
            send_wait(c, now_ms, id, m->req_id, r == WAIT_OK ? PM_WAIT_QUEUE : r);
            return;
        }
        queue_touch(c, now_ms, id);
        send_wait(c, now_ms, id, m->req_id, PM_WAIT_OCCUPANCY_UNCERTAIN);
        return;
    default: /* CLEARING */
        if (!holder) queue_touch(c, now_ms, id);
        send_wait(c, now_ms, id, m->req_id, PM_WAIT_OCCUPANCY_UNCERTAIN);
        return;
    }
}

void pm_coord_on_renew(pm_coord_t *c, uint32_t now_ms, const pm_rx_t *rx, const pm_zone_renew *m) {
    int i = mob_idx(c, rx->src);
    if (i < 0) {
        advance(c, now_ms);
        ev(c, now_ms, PM_EV_DROP_INVALID, rx->src, PM_T_ZONE_RENEW, 0, 0, m->req_id);
        return;
    }
    ingest_pose(c, now_ms, i, &m->pose, rx);
    advance(c, now_ms);
    uint32_t age = pm_rx_age_ms(rx);
    if (age > c->t.t_req_ms) {
        ev(c, now_ms, PM_EV_DROP_STALE, rx->src, PM_T_ZONE_RENEW, 0, 0, age);
        return;
    }
    uint8_t id = rx->src;
    bool holder = id == c->rec.holder;
    uint8_t r;
    switch (c->state) {
    case PM_ZS_GRANTED: /* evaluated afresh every time, duplicates included */
        r = holder ? holder_predicate(c, i, m->held_lease, now_ms) : PM_WAIT_GRANTED_OTHER;
        if (r == WAIT_OK) grant_renew(c, now_ms, i, m->req_id, m->held_lease);
        else send_wait(c, now_ms, id, m->req_id, r);
        return;
    case PM_ZS_UNCERTAIN:
        r = holder ? holder_predicate(c, i, m->held_lease, now_ms) : PM_WAIT_OCCUPANCY_UNCERTAIN;
        if (r == WAIT_OK &&
            grant_new_lease(c, now_ms, i, m->req_id, m->held_lease, false, PM_WHY_EVACUATION))
            return;
        send_wait(c, now_ms, id, m->req_id, r == WAIT_OK ? PM_WAIT_QUEUE : r);
        return;
    case PM_ZS_BOOT_GRACE:
        send_wait(c, now_ms, id, m->req_id, PM_WAIT_BOOT_GRACE);
        return;
    default: /* FREE, CLEARING: the presented lease has ended */
        send_wait(c, now_ms, id, m->req_id, PM_WAIT_OCCUPANCY_UNCERTAIN);
        return;
    }
}

void pm_coord_on_release(pm_coord_t *c, uint32_t now_ms, const pm_rx_t *rx,
                         const pm_zone_release *m) {
    int i = mob_idx(c, rx->src);
    if (i >= 0) ingest_pose(c, now_ms, i, &m->pose, rx);
    advance(c, now_ms);
    uint8_t id = rx->src;
    uint32_t l = m->lease_id;
    bool holder = i >= 0 && id == c->rec.holder && l != PM_LEASE_NONE;
    bool stale = pm_rx_age_ms(rx) > c->t.t_req_ms;
    bool act = false;
    if (holder && !stale) {
        switch (c->state) {
        case PM_ZS_GRANTED: /* only the current lease ends the grant */
            if (l == c->rec.cur) {
                act = true;
                c->release_seen = true;
                set_state(c, now_ms, PM_ZS_CLEARING, PM_WHY_RELEASE);
            }
            break;
        case PM_ZS_UNCERTAIN:
        case PM_ZS_BOOT_GRACE: /* no lease of this record is valid once these states can free */
            if (l == c->rec.prev || l == c->rec.cur) {
                act = true;
                c->release_seen = true;
            }
            break;
        case PM_ZS_CLEARING:
            act = l == c->rec.cur; /* retransmission of the release that started CLEARING */
            break;
        default:
            break;
        }
    }
    send_ack_release(c, now_ms, id, l, act ? PM_ACK_OK : PM_ACK_IGNORED);
    if (act) {
        ev(c, now_ms, PM_EV_RELEASE_ACCEPT, id, 0, 0, l, 0);
        advance(c, now_ms);
    } else {
        ev(c, now_ms, PM_EV_RELEASE_IGNORED, id, c->state, 0, l, c->rec.cur);
    }
}

void pm_coord_operator_clear(pm_coord_t *c, uint32_t now_ms) {
    advance(c, now_ms);
    if (c->state != PM_ZS_UNCERTAIN) {
        ev(c, now_ms, PM_EV_OPERATOR_CLEAR, c->rec.holder, 0, c->state, c->rec.cur, 0);
        return;
    }
    ev(c, now_ms, PM_EV_OPERATOR_CLEAR, c->rec.holder, 1, c->state, c->rec.cur, 0);
    to_free(c, now_ms, PM_CLR_OPERATOR, PM_WHY_OPERATOR);
    update_intrusion(c, now_ms);
}

void pm_coord_set_inputs_healthy(pm_coord_t *c, bool healthy) { c->inputs_healthy = healthy; }
void pm_coord_set_run_enable(pm_coord_t *c, bool on) { c->run_enable = on; }

static void send_status(pm_coord_t *c, uint32_t now) {
    pm_coord_out_t o;
    out_init(&o, PM_CO_STATUS, PM_T_ZONE_STATUS, PM_NODE_BROADCAST, now, c->t.t_ctl_ms);
    pm_zone_status *s = &o.u.status;
    s->epoch = c->epoch;
    s->hb_seq = ++c->hb_seq;
    s->zone_state = c->state;
    s->holder = c->rec.holder;
    s->lease_id = c->rec.cur;
    s->lease_remaining_ms =
        (c->state == PM_ZS_GRANTED && !pm_time_ge(now, c->lease_end_ms)) ? c->lease_end_ms - now : 0;
    s->run_enable = (c->run_enable && c->inputs_healthy && !c->estop) ? 1 : 0;
    s->queue_n = c->queue_n;
    for (uint8_t i = 0; i < c->queue_n; i++) s->queue[i] = c->queue_id[i];
    s->health_n = c->g.n_mobiles;
    for (int i = 0; i < c->g.n_mobiles && i < PM_STATUS_MAX_HEALTH; i++) {
        s->health[i].node = c->g.mobile[i].id;
        s->health[i].health = occ_now(c, i, now) == PM_OCC_UNKNOWN ? PM_HEALTH_LOST : c->mob[i].e.state;
    }
    push(c, &o);
}

void pm_coord_set_estop(pm_coord_t *c, uint32_t now_ms, bool on) {
    bool was = c->estop;
    c->estop = on;
    if (on && !was) { /* withdraw run_enable now rather than at the next heartbeat */
        advance(c, now_ms);
        send_status(c, now_ms);
        c->next_hb_ms = now_ms + c->t.hb_ms;
    }
}

void pm_coord_tick(pm_coord_t *c, uint32_t now_ms) {
    advance(c, now_ms);
    if (pm_time_ge(now_ms, c->next_hb_ms)) {
        send_status(c, now_ms);
        c->next_hb_ms = now_ms + c->t.hb_ms;
    }
}

bool pm_coord_persist_pending(const pm_coord_t *c, pm_holder_rec_t *rec) {
    if (!c->rec_dirty) return false;
    if (rec) *rec = c->rec;
    return true;
}

void pm_coord_persist_done(pm_coord_t *c) { c->rec_dirty = false; }

bool pm_coord_pop(pm_coord_t *c, pm_coord_out_t *out) {
    if (c->rec_dirty || c->out_n == 0) return false; /* nothing leaves before the record is stored */
    *out = c->out[c->out_head];
    c->out_head = (uint8_t)((c->out_head + 1) % PM_COORD_OUTBOX);
    c->out_n--;
    return true;
}

/* ---------------------------------------------------------------- names */

const char *pm_zone_state_name(uint8_t s) {
    static const char *const n[] = {"BOOT_GRACE", "FREE", "GRANTED", "CLEARING", "UNCERTAIN"};
    return s < 5 ? n[s] : "?";
}

const char *pm_wait_reason_name(uint8_t r) {
    static const char *const n[] = {"GRANTED_OTHER", "OCCUPANCY_UNCERTAIN", "REQUESTER_POSE_INVALID",
                                    "BOOT_GRACE", "INTRUSION", "QUEUE"};
    return r < 6 ? n[r] : "?";
}

const char *pm_coord_why_name(uint8_t w) {
    static const char *const n[] = {"boot", "grace_confirmed", "grace_unconfirmed", "grant",
                                    "release", "expired", "confirmed_outside", "holder_lost",
                                    "clear_timeout", "operator", "evacuation"};
    return w < 11 ? n[w] : "?";
}

const char *pm_coord_event_name(uint8_t e) {
    static const char *const n[] = {"?", "STATE", "GRANT_NEW", "GRANT_RENEW", "GRANT_EVAC",
                                    "GRANT_RESEND", "DROP_DUP", "DROP_STALE", "DROP_INVALID",
                                    "RELEASE_ACCEPT", "RELEASE_IGNORED", "RELEASE_DECL",
                                    "OPERATOR_CLEAR", "INTRUSION_CLEAR", "OUTBOX_FULL"};
    return e < 15 ? n[e] : "?";
}
