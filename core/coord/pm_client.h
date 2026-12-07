/* pm_client: vehicle-side zone client kernel (IF-COORDINATION 4.9, 4.11, 4.13).
 *
 * Shared by the demonstration car and the UGV link. It owns the lease protocol
 * (REQUEST, RENEW, RELEASE, retransmission), lease timing, the entry rule and
 * the run_enable motion permission. The vehicle application owns motion and
 * route progress and asks this kernel for permission every control cycle.
 * Pure state machine: no I/O, no dynamic allocation, injected local time.
 *
 * Use:
 *   init:      pm_client_init(); pm_client_set_pose() whenever a new estimate exists.
 *   inputs:    pm_client_on_status/on_grant/on_wait/on_clearance/on_ack for decoded
 *              messages (drop frames whose header age_ms >= lifetime_ms first).
 *   vehicle:   pm_client_request() at the request point; pm_client_entered() on
 *              crossing the entry line; pm_client_exited() on crossing the exit
 *              line; pm_client_abort() to give the zone up before entry.
 *   periodic:  pm_client_tick() every 10-20 ms, then send every pm_client_pop()
 *              output to PM_NODE_COORDINATOR.
 *   permission: motors only while pm_client_run_enabled(); cross the entry line
 *              only while pm_client_may_enter(); move inside the zone only while
 *              pm_client_may_move_in_zone(). Each returns false on any doubt.
 *
 * Rules implemented here:
 *   - A GRANT is accepted only if it echoes the single outstanding req_id, its
 *     lease carries the epoch of the latest ZONE_STATUS, and the lease was not
 *     released here. The lease is timed from the first send of that req_id.
 *   - Entry needs a valid lease with remaining >= t_cross_max + entry_margin,
 *     before enter-by, a coordinator heartbeat younger than T_cl, run_enable,
 *     and the latest ZONE_STATUS naming this vehicle as GRANTED holder with
 *     this lease_id. A CLEARANCE naming the held lease revokes it.
 *   - run_enable expires at receipt + T_ctl - (age_ms + u), u = 10 ms x
 *     (hop_count + 1), never later than receipt + T_ctl.
 *   - A lease that expires inside the zone stops the vehicle (STOPPED_IN_ZONE);
 *     it then asks for an evacuation lease with RENEW(held_lease) every t_retry.
 */
#ifndef PM_CLIENT_H
#define PM_CLIENT_H

#include "pm_zone.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Client phases. */
#define PM_CL_IDLE 0u            /* no lease, nothing outstanding */
#define PM_CL_REQUESTING 1u      /* REQUEST outstanding */
#define PM_CL_WAITING 2u         /* WAIT received; next attempt after the retry delay */
#define PM_CL_HELD 3u            /* lease held, not entered */
#define PM_CL_INSIDE 4u          /* lease held, inside the zone */
#define PM_CL_STOPPED_IN_ZONE 5u /* inside without a valid lease: stop, ask for evacuation */
#define PM_CL_RELEASING 6u       /* RELEASE sent, retransmitted until ACK */

typedef struct {
    uint8_t vehicle;       /* own node ID */
    uint8_t zone;
    uint8_t entry_arm, exit_arm;
    uint32_t eta_ms;       /* REQUEST eta hint */
    uint32_t dwell_ms;     /* REQUEST dwell hint */
} pm_client_cfg_t;

typedef struct {
    uint8_t type;         /* PM_T_ZONE_REQUEST, PM_T_ZONE_RENEW or PM_T_ZONE_RELEASE */
    uint8_t dst;          /* PM_NODE_COORDINATOR */
    uint16_t lifetime_ms; /* frame header lifetime */
    union {
        pm_zone_request request;
        pm_zone_renew renew;
        pm_zone_release release;
    } u;
} pm_client_out_t;

#define PM_CLIENT_OUTBOX 6
#define PM_CLIENT_RELEASED 4

typedef struct {
    pm_zone_timing_t t;
    pm_client_cfg_t cfg;
    uint8_t phase;
    bool want;               /* the vehicle wants the zone (request pending) */
    uint32_t next_req_id;
    /* Coordinator view from the latest accepted ZONE_STATUS. */
    bool have_status;
    uint16_t epoch, hb_seq;
    uint8_t zs_state, zs_holder;
    uint32_t zs_lease;
    uint32_t status_rx_ms, status_age_ms;
    uint32_t run_until_ms;
    bool run_ok;
    /* Outstanding request (REQUEST or RENEW). */
    bool req_active;
    uint8_t req_type;
    uint32_t req_id, req_first_ms, req_last_ms, req_held;
    uint8_t req_sends;
    uint32_t next_attempt_ms;
    /* Lease. */
    uint32_t lease_id, lease_end_ms, enter_by_ms, lease_ms;
    uint32_t evac_lease;     /* STOPPED_IN_ZONE: lease to present, NONE if revoked */
    /* Release. */
    uint32_t rel_lease, rel_last_ms;
    uint8_t rel_reason;
    uint32_t released[PM_CLIENT_RELEASED];
    uint8_t released_i;
    /* Latest own pose. */
    bool have_pose;
    pm_pose_sum pose;
    uint32_t pose_acq_ms;
    uint32_t violations;     /* entered() without a lease */
    pm_client_out_t out[PM_CLIENT_OUTBOX];
    uint8_t out_head, out_n;
} pm_client_t;

/* nonce seeds req_id; use a hardware random value so req_ids differ across reboots. */
void pm_client_init(pm_client_t *c, const pm_zone_timing_t *t, const pm_client_cfg_t *cfg,
                    uint32_t nonce, uint32_t now_ms);
/* Own latest estimate; p->age_ms is ignored, ages are computed from acq_ms at send. */
void pm_client_set_pose(pm_client_t *c, const pm_pose_sum *p, uint32_t acq_ms);

void pm_client_on_status(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx,
                         const pm_zone_status *s);
void pm_client_on_grant(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx,
                        const pm_zone_grant *g);
void pm_client_on_wait(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx,
                       const pm_zone_wait *w);
void pm_client_on_clearance(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx,
                            const pm_zone_clearance *m);
void pm_client_on_ack(pm_client_t *c, uint32_t now_ms, const pm_rx_t *rx, const pm_ack *a);

/* The vehicle wants the zone; requests start as soon as nothing else is pending. */
void pm_client_request(pm_client_t *c, uint32_t now_ms);
void pm_client_entered(pm_client_t *c, uint32_t now_ms);
void pm_client_exited(pm_client_t *c, uint32_t now_ms);
void pm_client_abort(pm_client_t *c, uint32_t now_ms);
void pm_client_tick(pm_client_t *c, uint32_t now_ms);
bool pm_client_pop(pm_client_t *c, pm_client_out_t *out);

bool pm_client_run_enabled(const pm_client_t *c, uint32_t now_ms);
bool pm_client_coordinator_fresh(const pm_client_t *c, uint32_t now_ms);
bool pm_client_may_enter(const pm_client_t *c, uint32_t now_ms);
bool pm_client_may_move_in_zone(const pm_client_t *c, uint32_t now_ms);
/* True while this client holds a locally valid lease (HELD or INSIDE, unexpired). */
bool pm_client_lease_valid(const pm_client_t *c, uint32_t now_ms);
uint32_t pm_client_lease_remaining_ms(const pm_client_t *c, uint32_t now_ms);
uint8_t pm_client_phase(const pm_client_t *c);
const char *pm_client_phase_name(uint8_t phase);

#ifdef __cplusplus
}
#endif
#endif
