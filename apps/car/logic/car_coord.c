/* Car side of the zone protocol. See car_coord.h. */
#include "car_coord.h"

#include <string.h>

void car_coord_init(car_coord_t *k, const pm_zone_timing_t *t, const car_coord_cfg_t *cfg,
                    uint32_t nonce, uint32_t now_ms) {
    memset(k, 0, sizeof *k);
    k->cfg = *cfg;
    /* One registered route: entry and exit arms 0; eta and dwell are hints the coordinator ignores. */
    pm_client_cfg_t cc = {cfg->car_id, cfg->zone_id, 0, 0, 0, t->t_cross_max_ms};
    pm_client_init(&k->cl, t, &cc, nonce, now_ms);
    pm_stop_rx_init(&k->stop, cfg->car_id, 0);
}

static void on_position(car_coord_t *k, uint32_t now, const pm_rx_t *rx, const uint8_t *p, size_t n,
                        car_coord_act_t *act) {
    pm_position_est m;
    if (pm_position_est_decode(p, n, &m) != PM_OK) return;
    for (unsigned i = 0; i < m.count; i++) {
        const pm_pose_rec *r = &m.rec[i];
        if (r->target != k->cfg.car_id) continue;
        if (k->cfg.self_pos) { /* one source per vehicle: the coordinator keeps the newest of any */
            k->n_pos_drop++;
            continue;
        }
        pm_est_t e;
        pm_est_from_pose_rec(&e, r, rx); /* age bound: record age + its uncertainty + wire age + u */
        uint32_t acq = now - e.age_ms;
        if (r->frame_id != k->cfg.reg_version || r->mode != PM_MODE_ROUTE_1D || e.age_ms >= k->cl.t.t_occ_ms ||
            (k->have_pos && !pm_time_ge(acq, k->pos_acq_ms + 1u))) {
            k->n_pos_drop++; /* other registration, 2-D mode, stale, or not newer */
            continue;
        }
        k->have_pos = true;
        k->pos_state = r->state;
        k->pos_s_mm = r->x_mm;
        k->pos_acq_ms = acq;
        k->n_pos++;
        pm_pose_sum ps = {r->mode, r->state, r->x_mm, r->y_mm, 0};
        pm_client_set_pose(&k->cl, &ps, acq); /* carried in REQUEST, RENEW and RELEASE */
        act->pos = r->state != PM_STATE_LOST;
        act->pos_s_m = (float)r->x_mm / 1000.0f;
        act->pos_age_ms = e.age_ms;
    }
}

void car_coord_on_frame(car_coord_t *k, uint32_t now_ms, const pm_header *h, uint32_t queue_delay_ms,
                        const uint8_t *payload, size_t len, car_coord_act_t *act) {
    memset(act, 0, sizeof *act);
    uint32_t wire = (uint32_t)h->age_ms + queue_delay_ms;
    pm_rx_t rx = {h->origin, h->hop_count, (uint16_t)(wire > 0xFFFFu ? 0xFFFFu : wire)};
    switch (h->type) {
    case PM_T_POSITION_EST: on_position(k, now_ms, &rx, payload, len, act); return;
    case PM_T_COMMAND: /* from any node: the e-stop button sits on a fixed node */
        act->estop = pm_stop_rx_frame(&k->stop, now_ms, h, payload, len, &act->stop);
        return;
    case PM_T_ZONE_STATUS:
    case PM_T_ZONE_GRANT_WAIT:
    case PM_T_ZONE_CLEARANCE:
    case PM_T_ACK: break;
    default: return;
    }
    if (h->origin != k->cfg.coord_id) { /* zone traffic counts only from the coordinator */
        k->n_foreign++;
        return;
    }
    switch (h->type) {
    case PM_T_ZONE_STATUS: {
        pm_zone_status s;
        if (pm_zone_status_decode(payload, len, &s) != PM_OK) return;
        bool had = k->cl.have_status;
        uint16_t ep = k->cl.epoch, hb = k->cl.hb_seq;
        pm_client_on_status(&k->cl, now_ms, &rx, &s);
        if (!k->cl.have_status || (had && k->cl.epoch == ep && k->cl.hb_seq == hb))
            return; /* older or repeated heartbeat: never touches run_enable */
        k->n_status++;
        if (s.run_enable) {
            act->feed_run = true;
            act->wire_age_ms = rx.age_ms;
            act->u_ms = pm_age_unc_ms(h->hop_count);
        } else {
            act->stop_run = true;
        }
        return;
    }
    case PM_T_ZONE_GRANT_WAIT: {
        if (h->dst != k->cfg.car_id) return;
        pm_zone_grant g;
        pm_zone_wait w;
        if (pm_zone_grant_decode(payload, len, &g) == PM_OK) pm_client_on_grant(&k->cl, now_ms, &rx, &g);
        else if (pm_zone_wait_decode(payload, len, &w) == PM_OK) pm_client_on_wait(&k->cl, now_ms, &rx, &w);
        return;
    }
    case PM_T_ZONE_CLEARANCE: {
        pm_zone_clearance c;
        if (pm_zone_clearance_decode(payload, len, &c) == PM_OK) pm_client_on_clearance(&k->cl, now_ms, &rx, &c);
        return;
    }
    case PM_T_ACK: { /* RELEASE ACKs are broadcast; pm_client filters on acked_origin */
        pm_ack a;
        if (pm_ack_decode(payload, len, &a) == PM_OK) pm_client_on_ack(&k->cl, now_ms, &rx, &a);
        return;
    }
    default: return;
    }
}

void car_coord_own_pose(car_coord_t *k, uint8_t state, int32_t s_mm, uint32_t acq_ms) {
    if (k->have_pos && !pm_time_ge(acq_ms, k->pos_acq_ms + 1u)) {
        k->n_pos_drop++;
        return;
    }
    k->have_pos = true;
    k->pos_state = state;
    k->pos_s_mm = state == PM_STATE_LOST ? 0 : s_mm;
    k->pos_acq_ms = acq_ms;
    k->n_pos++;
    pm_pose_sum ps = {PM_MODE_ROUTE_1D, state, k->pos_s_mm, 0, 0};
    pm_client_set_pose(&k->cl, &ps, acq_ms);
}

void car_coord_pose_rec(const car_coord_cfg_t *cfg, uint8_t state, int32_t s_mm, uint32_t sigma_mm,
                        uint32_t age_us, uint8_t seq, pm_pose_rec *out) {
    memset(out, 0, sizeof *out);
    out->target = cfg->car_id;
    out->estimator_id = cfg->car_id;
    out->frame_id = cfg->reg_version;
    out->mode = PM_MODE_ROUTE_1D;
    out->state = state;
    out->age_us = age_us;
    out->age_unc_10us = 100; /* the estimate time is known to the 1 ms tick */
    out->est_seq = seq;
    if (state == PM_STATE_LOST) return;
    out->n_refs = 1;
    out->ref_bitmap = 1u;
    out->x_mm = s_mm;
    uint64_t v = (uint64_t)sigma_mm * sigma_mm; /* sigma_s^2, mm^2 */
    out->cov_xx = v > 0xFFFFFFFFull ? 0xFFFFFFFFu : (uint32_t)v;
}

bool car_coord_pos_fresh(const car_coord_t *k, uint32_t now_ms) {
    return k->have_pos && k->pos_state == PM_STATE_VALID && now_ms - k->pos_acq_ms < k->cl.t.t_occ_ms;
}

void car_coord_status(const car_coord_t *k, uint32_t now_ms, car_coord_status_t *st) {
    const pm_client_t *c = &k->cl;
    uint8_t ph = pm_client_phase(c);
    st->coord_fresh = pm_client_coordinator_fresh(c, now_ms);
    st->pos_fresh = car_coord_pos_fresh(k, now_ms);
    if (ph == PM_CL_HELD) /* before entry: X-01 and a fresh VALID own position */
        st->lease_valid = pm_client_may_enter(c, now_ms) && st->pos_fresh;
    else if (ph == PM_CL_INSIDE)
        st->lease_valid = pm_client_lease_valid(c, now_ms);
    else
        st->lease_valid = false;
    st->lease_remaining_ms = st->lease_valid ? pm_client_lease_remaining_ms(c, now_ms) : 0;
    /* Nothing left to release: no lease held and no RELEASE waiting for its ACK. */
    st->release_acked = ph != PM_CL_HELD && ph != PM_CL_INSIDE && ph != PM_CL_STOPPED_IN_ZONE &&
                        ph != PM_CL_RELEASING;
}
