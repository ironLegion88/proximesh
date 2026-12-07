/* pm_client: vehicle-side zone client kernel. See pm_client.h. */
#include "pm_client.h"

#include <string.h>

static uint16_t u16_clamp(uint32_t v) { return (uint16_t)(v > 0xFFFFu ? 0xFFFFu : v); }

static void push(pm_client_t *c, const pm_client_out_t *o) {
    if (c->out_n >= PM_CLIENT_OUTBOX) { /* drop the oldest: a newer copy supersedes it */
        c->out_head = (uint8_t)((c->out_head + 1) % PM_CLIENT_OUTBOX);
        c->out_n--;
    }
    c->out[(c->out_head + c->out_n) % PM_CLIENT_OUTBOX] = *o;
    c->out_n++;
}

static pm_pose_sum pose_now(const pm_client_t *c, uint32_t now) {
    pm_pose_sum p;
    memset(&p, 0, sizeof p);
    if (!c->have_pose) {
        p.state = PM_STATE_LOST;
        p.age_ms = 0xFFFFu;
        return p;
    }
    p = c->pose;
    p.age_ms = u16_clamp(now - c->pose_acq_ms);
    return p;
}

static void send_request(pm_client_t *c, uint32_t now) {
    pm_client_out_t o;
    memset(&o, 0, sizeof o);
    o.dst = PM_NODE_COORDINATOR;
    o.lifetime_ms = u16_clamp(c->t.t_req_ms);
    if (c->req_type == PM_T_ZONE_REQUEST) {
        pm_zone_request *r = &o.u.request;
        o.type = PM_T_ZONE_REQUEST;
        r->req_id = c->req_id;
        r->vehicle = c->cfg.vehicle;
        r->zone = c->cfg.zone;
        r->entry_arm = c->cfg.entry_arm;
        r->exit_arm = c->cfg.exit_arm;
        r->eta_ms = c->cfg.eta_ms;
        r->dwell_ms = c->cfg.dwell_ms;
        r->held_lease = c->req_held;
        r->pose = pose_now(c, now);
        r->req_expiry_ms = u16_clamp(c->t.t_req_ms);
    } else {
        o.type = PM_T_ZONE_RENEW;
        o.u.renew.held_lease = c->req_held;
        o.u.renew.req_id = c->req_id;
        o.u.renew.pose = pose_now(c, now);
    }
    c->req_sends++;
    c->req_last_ms = now;
    push(c, &o);
}

/* A new attempt uses a new req_id; the lease it may produce is timed from now. */
static void start_attempt(pm_client_t *c, uint32_t now, uint8_t type, uint32_t held) {
    uint32_t id = c->next_req_id++;
    if (id == 0) id = c->next_req_id++;
    c->req_active = true;
    c->req_type = type;
    c->req_id = id;
    c->req_first_ms = now;
    c->req_sends = 0;
    c->req_held = held;
    send_request(c, now);
}

/* Retransmit the same req_id up to n_r times, then start a new attempt after t_retry. */
static void request_timers(pm_client_t *c, uint32_t now) {
    uint32_t since = now - c->req_last_ms;
    if (c->req_sends <= c->t.n_r) {
        if (since >= c->t.rto_ms) send_request(c, now);
    } else if (since >= c->t.t_retry_ms) {
        start_attempt(c, now, c->req_type, c->req_held);
    }
}

static void send_release(pm_client_t *c, uint32_t now) {
    pm_client_out_t o;
    memset(&o, 0, sizeof o);
    o.type = PM_T_ZONE_RELEASE;
    o.dst = PM_NODE_COORDINATOR;
    o.lifetime_ms = u16_clamp(c->t.t_req_ms);
    o.u.release.lease_id = c->rel_lease;
    o.u.release.reason = c->rel_reason;
    o.u.release.pose = pose_now(c, now);
    c->rel_last_ms = now;
    push(c, &o);
}

static void remember_released(pm_client_t *c, uint32_t lease) {
    c->released[c->released_i] = lease;
    c->released_i = (uint8_t)((c->released_i + 1) % PM_CLIENT_RELEASED);
}

static bool was_released(const pm_client_t *c, uint32_t lease) {
    for (int i = 0; i < PM_CLIENT_RELEASED; i++)
        if (c->released[i] == lease) return true;
    return false;
}

static void start_release(pm_client_t *c, uint32_t now, uint32_t lease, uint8_t reason) {
    remember_released(c, lease); /* never accept a GRANT for it again */
    c->req_active = false;
    c->lease_id = PM_LEASE_NONE;
    c->evac_lease = PM_LEASE_NONE;
    c->rel_lease = lease;
    c->rel_reason = reason;
    c->phase = PM_CL_RELEASING;
    send_release(c, now);
}

void pm_client_init(pm_client_t *c, const pm_zone_timing_t *t, const pm_client_cfg_t *cfg,
                    uint32_t nonce, uint32_t now_ms) {
    (void)now_ms;
    memset(c, 0, sizeof *c);
    c->t = *t;
    c->cfg = *cfg;
    c->phase = PM_CL_IDLE;
    c->next_req_id = nonce ? nonce : 1u;
}

void pm_client_set_pose(pm_client_t *c, const pm_pose_sum *p, uint32_t acq_ms) {
    c->have_pose = true;
    c->pose = *p;
    c->pose_acq_ms = acq_ms;
}

void pm_client_on_status(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx,
                         const pm_zone_status *s) {
    bool newer = !c->have_status ||
                 (s->epoch != c->epoch ? (int16_t)(uint16_t)(s->epoch - c->epoch) > 0
                                       : (int16_t)(uint16_t)(s->hb_seq - c->hb_seq) > 0);
    if (!newer) return; /* a reordered older heartbeat never extends permission */
    uint32_t age = pm_rx_age_ms(rx);
    c->have_status = true;
    c->epoch = s->epoch;
    c->hb_seq = s->hb_seq;
    c->zs_state = s->zone_state;
    c->zs_holder = s->holder;
    c->zs_lease = s->lease_id;
    c->status_rx_ms = now_ms;
    c->status_age_ms = age;
    /* Age-based run_enable: expires T_ctl after creation at the coordinator. */
    c->run_ok = s->run_enable != 0 && age < c->t.t_ctl_ms;
    if (c->run_ok) c->run_until_ms = now_ms + (c->t.t_ctl_ms - age);
}

void pm_client_on_grant(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx,
                        const pm_zone_grant *g) {
    (void)now_ms;
    (void)rx;
    if (!c->req_active || g->req_id != c->req_id) return; /* only the outstanding req_id */
    if (!c->have_status || PM_LEASE_EPOCH(g->lease_id) != c->epoch) return; /* current epoch */
    if (g->lease_id == PM_LEASE_NONE || was_released(c, g->lease_id)) return;
    uint8_t p = c->phase;
    if (p != PM_CL_REQUESTING && p != PM_CL_INSIDE && p != PM_CL_STOPPED_IN_ZONE) return;
    c->req_active = false;
    c->lease_id = g->lease_id;
    c->lease_ms = g->lease_ms;
    c->lease_end_ms = c->req_first_ms + g->lease_ms; /* S5: from the first send of the req_id */
    if (p == PM_CL_REQUESTING) {
        c->phase = PM_CL_HELD;
        c->enter_by_ms = c->req_first_ms + g->enter_by_ms;
    } else { /* renewal, or evacuation lease for a vehicle stopped in the zone */
        c->phase = PM_CL_INSIDE;
        c->evac_lease = PM_LEASE_NONE;
    }
}

void pm_client_on_wait(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx, const pm_zone_wait *w) {
    (void)rx;
    if (!c->req_active || w->req_id != c->req_id) return;
    c->req_active = false;
    uint32_t d = w->retry_after_ms > c->t.t_retry_ms ? w->retry_after_ms : c->t.t_retry_ms;
    c->next_attempt_ms = now_ms + d;
    if (c->phase == PM_CL_REQUESTING) c->phase = PM_CL_WAITING;
}

void pm_client_on_clearance(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx,
                            const pm_zone_clearance *m) {
    (void)now_ms;
    (void)rx;
    uint32_t l = m->lease_id;
    if (l == PM_LEASE_NONE) return;
    if ((c->phase == PM_CL_HELD || c->phase == PM_CL_INSIDE) && l == c->lease_id) {
        remember_released(c, l); /* the coordinator ended this lease: revoke it here */
        c->req_active = false;
        c->lease_id = PM_LEASE_NONE;
        c->evac_lease = PM_LEASE_NONE;
        c->phase = c->phase == PM_CL_HELD ? PM_CL_IDLE : PM_CL_STOPPED_IN_ZONE;
    } else if (c->phase == PM_CL_RELEASING && l == c->rel_lease) {
        c->phase = PM_CL_IDLE; /* already freed: no ACK needed */
    } else if (c->phase == PM_CL_STOPPED_IN_ZONE && l == c->evac_lease) {
        remember_released(c, l);
        c->req_active = false;
        c->evac_lease = PM_LEASE_NONE; /* cleared by the operator: no evacuation lease exists */
    }
}

void pm_client_on_ack(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx, const pm_ack *a) {
    (void)now_ms;
    (void)rx;
    if (c->phase != PM_CL_RELEASING || a->acked_type != PM_T_ZONE_RELEASE ||
        a->acked_origin != c->cfg.vehicle)
        return;
    if (a->epoch != (uint8_t)PM_LEASE_EPOCH(c->rel_lease) || a->acked_id != PM_LEASE_CTR(c->rel_lease))
        return;
    c->phase = PM_CL_IDLE;
}

void pm_client_request(pm_client_t *c, uint32_t now_ms) {
    c->want = true;
    pm_client_tick(c, now_ms);
}

void pm_client_entered(pm_client_t *c, uint32_t now_ms) {
    (void)now_ms;
    if (c->phase == PM_CL_HELD) {
        c->phase = PM_CL_INSIDE;
        c->want = false;
        c->next_attempt_ms = now_ms;
    } else if (c->phase != PM_CL_INSIDE && c->phase != PM_CL_STOPPED_IN_ZONE) {
        c->violations++; /* crossed the entry line without a lease */
    }
}

void pm_client_exited(pm_client_t *c, uint32_t now_ms) {
    if (c->phase == PM_CL_INSIDE) start_release(c, now_ms, c->lease_id, PM_REL_EXITED);
    else if (c->phase == PM_CL_HELD) start_release(c, now_ms, c->lease_id, PM_REL_ABORTED_BEFORE_ENTRY);
    else if (c->phase == PM_CL_STOPPED_IN_ZONE) {
        if (c->evac_lease != PM_LEASE_NONE) start_release(c, now_ms, c->evac_lease, PM_REL_EXITED);
        else { c->req_active = false; c->phase = PM_CL_IDLE; }
    }
}

void pm_client_abort(pm_client_t *c, uint32_t now_ms) {
    c->want = false;
    if (c->phase == PM_CL_HELD) {
        start_release(c, now_ms, c->lease_id, PM_REL_ABORTED_BEFORE_ENTRY);
    } else if (c->phase == PM_CL_REQUESTING || c->phase == PM_CL_WAITING) {
        c->req_active = false;
        c->phase = PM_CL_IDLE;
    }
}

/* The latest heartbeat names this vehicle as GRANTED holder of a lease it does not
 * hold (its GRANT was lost or abandoned): release it so the zone can clear. */
static bool orphan_lease(const pm_client_t *c, uint32_t now) {
    return !c->req_active && pm_client_coordinator_fresh(c, now) && c->zs_state == PM_ZS_GRANTED &&
           c->zs_holder == c->cfg.vehicle && c->zs_lease != PM_LEASE_NONE &&
           PM_LEASE_EPOCH(c->zs_lease) == c->epoch && !was_released(c, c->zs_lease);
}

void pm_client_tick(pm_client_t *c, uint32_t now_ms) {
    uint32_t now = now_ms;
    switch (c->phase) {
    case PM_CL_IDLE:
    case PM_CL_WAITING:
        if (orphan_lease(c, now)) {
            start_release(c, now, c->zs_lease, PM_REL_ABORTED_BEFORE_ENTRY);
            break;
        }
        if (c->phase == PM_CL_IDLE && c->want) {
            c->phase = PM_CL_REQUESTING;
            start_attempt(c, now, PM_T_ZONE_REQUEST, PM_LEASE_NONE);
        } else if (c->phase == PM_CL_WAITING && pm_time_ge(now, c->next_attempt_ms)) {
            c->phase = PM_CL_REQUESTING;
            start_attempt(c, now, PM_T_ZONE_REQUEST, PM_LEASE_NONE);
        }
        break;
    case PM_CL_REQUESTING:
        request_timers(c, now);
        break;
    case PM_CL_HELD:
        /* Unusable lease (enter-by passed or too little time left): give it back. */
        if (pm_time_ge(now, c->lease_end_ms) || pm_time_ge(now, c->enter_by_ms) ||
            c->lease_end_ms - now < c->t.t_cross_max_ms + c->t.entry_margin_ms)
            start_release(c, now, c->lease_id, PM_REL_ABORTED_BEFORE_ENTRY);
        break;
    case PM_CL_INSIDE:
        if (pm_time_ge(now, c->lease_end_ms)) { /* stop inside; ask for an evacuation lease */
            c->phase = PM_CL_STOPPED_IN_ZONE;
            c->evac_lease = c->lease_id;
            c->lease_id = PM_LEASE_NONE;
            c->req_active = false;
            c->next_attempt_ms = now;
            break;
        }
        if (c->req_active) request_timers(c, now);
        else if (c->lease_end_ms - now <= c->lease_ms / 2u && pm_time_ge(now, c->next_attempt_ms))
            start_attempt(c, now, PM_T_ZONE_RENEW, c->lease_id); /* renew at D/2 */
        break;
    case PM_CL_STOPPED_IN_ZONE:
        if (c->evac_lease == PM_LEASE_NONE) break; /* operator intervention needed */
        if (c->req_active) request_timers(c, now);
        else if (pm_time_ge(now, c->next_attempt_ms))
            start_attempt(c, now, PM_T_ZONE_RENEW, c->evac_lease);
        break;
    case PM_CL_RELEASING:
        if (now - c->rel_last_ms >= c->t.rto_ms) send_release(c, now); /* until ACK */
        break;
    default:
        break;
    }
}

bool pm_client_pop(pm_client_t *c, pm_client_out_t *out) {
    if (c->out_n == 0) return false;
    *out = c->out[c->out_head];
    c->out_head = (uint8_t)((c->out_head + 1) % PM_CLIENT_OUTBOX);
    c->out_n--;
    return true;
}

bool pm_client_run_enabled(const pm_client_t *c, uint32_t now_ms) {
    return c->have_status && c->run_ok && !pm_time_ge(now_ms, c->run_until_ms);
}

bool pm_client_coordinator_fresh(const pm_client_t *c, uint32_t now_ms) {
    if (!c->have_status || c->status_age_ms >= c->t.t_cl_ms) return false;
    return now_ms - c->status_rx_ms < c->t.t_cl_ms - c->status_age_ms;
}

bool pm_client_lease_valid(const pm_client_t *c, uint32_t now_ms) {
    return (c->phase == PM_CL_HELD || c->phase == PM_CL_INSIDE) && c->lease_id != PM_LEASE_NONE &&
           !pm_time_ge(now_ms, c->lease_end_ms);
}

uint32_t pm_client_lease_remaining_ms(const pm_client_t *c, uint32_t now_ms) {
    return pm_client_lease_valid(c, now_ms) ? c->lease_end_ms - now_ms : 0;
}

bool pm_client_may_enter(const pm_client_t *c, uint32_t now_ms) {
    if (c->phase != PM_CL_HELD || !pm_client_lease_valid(c, now_ms)) return false;
    if (pm_time_ge(now_ms, c->enter_by_ms)) return false;
    if (c->lease_end_ms - now_ms < c->t.t_cross_max_ms + c->t.entry_margin_ms) return false;
    if (!pm_client_run_enabled(c, now_ms) || !pm_client_coordinator_fresh(c, now_ms)) return false;
    /* The latest heartbeat must name this vehicle as holder of exactly this lease. */
    return c->zs_state == PM_ZS_GRANTED && c->zs_holder == c->cfg.vehicle &&
           c->zs_lease == c->lease_id && PM_LEASE_EPOCH(c->lease_id) == c->epoch;
}

bool pm_client_may_move_in_zone(const pm_client_t *c, uint32_t now_ms) {
    return c->phase == PM_CL_INSIDE && pm_client_lease_valid(c, now_ms) &&
           pm_client_run_enabled(c, now_ms);
}

uint8_t pm_client_phase(const pm_client_t *c) { return c->phase; }

const char *pm_client_phase_name(uint8_t p) {
    static const char *const n[] = {"IDLE", "REQUESTING", "WAITING", "HELD",
                                    "INSIDE", "STOPPED_IN_ZONE", "RELEASING"};
    return p < 7 ? n[p] : "?";
}
