#include "car_sm.h"

const char *car_state_name(car_state_t s) {
    static const char *const n[] = {"STOPPED", "CRUISE", "APPROACH", "WAIT_AT_LINE",
                                    "CROSSING", "EXITED", "STOPPED_IN_ZONE"};
    return (unsigned)s < 7u ? n[s] : "?";
}

void car_sm_init(car_sm_t *sm) {
    sm->state = CAR_STOPPED;
    sm->passed_zone = false;
    sm->req_sent = false;
    sm->last_req_ms = 0;
}

bool car_entry_ok(const car_cfg_t *cfg, const car_in_t *in) {
    return in->lease_valid && in->coord_fresh && in->run_enable &&
           in->lease_remaining_ms >= cfg->t_cross_max_ms + cfg->entry_margin_ms;
}

static bool retry_due(const car_sm_t *sm, const car_cfg_t *cfg, uint32_t now) {
    return !sm->req_sent || (uint32_t)(now - sm->last_req_ms) >= cfg->t_retry_ms;
}

void car_sm_step(car_sm_t *sm, const car_cfg_t *cfg, const car_in_t *in, car_out_t *out) {
    out->drive_allowed = false;
    out->speed_target_mps = 0.0f;
    out->send_request = false;
    out->send_release = false;
    out->in_zone_stopped = false;

    const bool permit = in->armed && !in->fault && !in->stop_cmd && in->run_enable;
    car_state_t s = sm->state;

    /* Loss of permission: inside the zone the car stays there, elsewhere it is simply stopped. */
    if (!permit) {
        if (s == CAR_CROSSING || s == CAR_STOPPED_IN_ZONE) s = CAR_STOPPED_IN_ZONE;
        else s = CAR_STOPPED;
        sm->state = s;
        sm->req_sent = (s == CAR_STOPPED_IN_ZONE) ? sm->req_sent : false;
        if (s == CAR_STOPPED_IN_ZONE) {
            out->in_zone_stopped = true;
            if (in->coord_fresh && retry_due(sm, cfg, in->now_ms)) {
                out->send_request = true; sm->req_sent = true; sm->last_req_ms = in->now_ms;
            }
        }
        return;
    }

    switch (s) {
    case CAR_STOPPED:
        if (in->progress_known) {
            if (in->s_m >= cfg->exit_line_m) sm->passed_zone = true;
            s = CAR_CRUISE;
        }
        break;
    case CAR_STOPPED_IN_ZONE:
        /* evacuation lease for the same holder */
        if (in->lease_valid && in->coord_fresh && in->lease_remaining_ms > 0) s = CAR_CROSSING;
        else {
            out->in_zone_stopped = true;
            if (in->coord_fresh && retry_due(sm, cfg, in->now_ms)) {
                out->send_request = true; sm->req_sent = true; sm->last_req_ms = in->now_ms;
            }
        }
        break;
    default: break;
    }

    if (s == CAR_CRUISE || s == CAR_APPROACH || s == CAR_WAIT_AT_LINE ||
        s == CAR_CROSSING || s == CAR_EXITED) {
        if (!in->progress_known) {
            /* lost progress: stop, outside the zone this is plain STOPPED */
            sm->state = (s == CAR_CROSSING) ? CAR_STOPPED_IN_ZONE : CAR_STOPPED;
            sm->req_sent = false;
            out->in_zone_stopped = (sm->state == CAR_STOPPED_IN_ZONE);
            return;
        }
        /* Progress before the request point is a new pass (restart at the start mark, or the
         * position moved back): the zone must be requested again. */
        if (in->s_m < cfg->request_point_m) sm->passed_zone = false;
        if (s == CAR_CRUISE && !sm->passed_zone && in->s_m >= cfg->request_point_m) {
            s = CAR_APPROACH;
            sm->req_sent = false;
        }
        if (s == CAR_APPROACH || s == CAR_WAIT_AT_LINE) {
            if (in->s_m <= cfg->stop_line_m + 0.02f && car_entry_ok(cfg, in)) {
                s = CAR_CROSSING;
            } else if (s == CAR_APPROACH && in->s_m >= cfg->stop_line_m - cfg->brake_margin_m) {
                s = CAR_WAIT_AT_LINE;
            }
        }
        if (s == CAR_CROSSING && in->s_m >= cfg->exit_line_m) {
            s = CAR_EXITED;
            sm->passed_zone = true;
        } else if (s == CAR_CROSSING && in->lease_remaining_ms == 0) {
            s = CAR_STOPPED_IN_ZONE; /* lease expired: motors off, report; never continue on lease time */
        }
        if (s == CAR_EXITED && in->release_acked) s = CAR_CRUISE;
        if ((s == CAR_CRUISE || s == CAR_EXITED) && in->s_m >= cfg->route_end_m) {
            sm->state = CAR_STOPPED;
            return;
        }
    }

    sm->state = s;
    switch (s) {
    case CAR_CRUISE:
        out->drive_allowed = true; out->speed_target_mps = cfg->v_cruise_mps; break;
    case CAR_APPROACH:
        out->drive_allowed = true; out->speed_target_mps = cfg->v_approach_mps;
        if (retry_due(sm, cfg, in->now_ms)) { out->send_request = true; sm->req_sent = true; sm->last_req_ms = in->now_ms; }
        break;
    case CAR_WAIT_AT_LINE:
        if (retry_due(sm, cfg, in->now_ms) && in->coord_fresh) { out->send_request = true; sm->req_sent = true; sm->last_req_ms = in->now_ms; }
        break;
    case CAR_CROSSING:
        out->drive_allowed = true; out->speed_target_mps = cfg->v_cross_mps; break;
    case CAR_EXITED:
        out->drive_allowed = true; out->speed_target_mps = cfg->v_cruise_mps;
        out->send_release = true; break;
    case CAR_STOPPED_IN_ZONE:
        out->in_zone_stopped = true; break;
    default: break;
    }
}
