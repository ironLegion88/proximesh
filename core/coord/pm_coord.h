/* pm_coord: zone coordinator kernel (IF-COORDINATION 4.9, 4.10, 4.14).
 *
 * One instance serves one zone. Pure state machine: every entry point takes
 * the current local time and queues its outputs (messages to send and decision
 * log events) in an internal outbox. No I/O, no dynamic allocation.
 *
 * Integration contract (the caller's loop):
 *   1. At boot read the persisted epoch and holder record, store epoch + 1, then
 *      pm_coord_init() with the incremented epoch and the record.
 *   2. Feed decoded inputs: pm_coord_on_estimate() for POSITION_EST records and
 *      the on_request/on_renew/on_release handlers for zone messages. Drop
 *      frames whose header age_ms >= lifetime_ms before calling.
 *   3. Call pm_coord_tick() every 10-20 ms; it emits ZONE_STATUS every H.
 *   4. After every call: if pm_coord_persist_pending() returns a record, write
 *      it to non-volatile storage and call pm_coord_persist_done(). Until then
 *      pm_coord_pop() returns nothing, so no GRANT or CLEARANCE leaves before the
 *      holder record it reflects is stored. Then send or log every output.
 *
 * Safety rules implemented here:
 *   - New holders only under SafetyPredicate (S2a); renewal and evacuation
 *     grants only under HolderPredicate against the two-slot record (S2b).
 *   - A RELEASE acts only if its lease_id is the record's cur slot (GRANTED) or
 *     one of its slots (UNCERTAIN); otherwise it is ACKed (status IGNORED).
 *   - held_lease = NONE is a release declaration only in UNCERTAIN. A holder's
 *     new REQUEST while GRANTED gets WAIT.
 *   - A duplicate REQUEST gets the original GRANT unchanged, only while that
 *     lease is outstanding; granted (src, req_id) pairs are remembered for
 *     T_req after their lease ends and late duplicates are dropped.
 *   - Lease expiry never frees the zone (S8); every path to FREE emits CLEARANCE
 *     and erases the record; no grant within T_grace of init (S4).
 *   - Emergency stop (pm_coord_set_estop): while it is on, every ZONE_STATUS
 *     carries run_enable = 0 and no GRANT leaves; it frees nothing.
 */
#ifndef PM_COORD_H
#define PM_COORD_H

#include "pm_zone.h"

#ifdef __cplusplus
extern "C" {
#endif

#define PM_COORD_TREQ_SLOTS 8
#define PM_COORD_OUTBOX 24

/* Two-slot holder record, persisted before every GRANT and erased (holder 0)
 * at every transition to FREE. */
typedef struct {
    uint8_t holder; /* mobile ID, 0 = no record */
    uint32_t prev;  /* lease the holder presented in the request last granted (NONE for a new holder) */
    uint32_t cur;   /* lease in the last GRANT */
} pm_holder_rec_t;

/* Output kinds. */
#define PM_CO_GRANT 1u
#define PM_CO_WAIT 2u
#define PM_CO_ACK 3u
#define PM_CO_CLEARANCE 4u
#define PM_CO_STATUS 5u
#define PM_CO_ALERT 6u /* ZONE_ALERT is not in the wire codec yet: log it */
#define PM_CO_EVENT 7u /* decision log only, never sent */

/* Alert codes (IF-COORDINATION 4.9 ALERT row). */
#define PM_ALERT_INTRUSION 1u
#define PM_ALERT_HOLDER_LOST 2u
#define PM_ALERT_STUCK_IN_ZONE 3u

/* Event codes (decision log). Fields per code in the comment. */
#define PM_EV_STATE 1u           /* a = from, b = to, value = PM_WHY_*, lease_id = record cur */
#define PM_EV_GRANT_NEW 2u       /* mobile, lease_id */
#define PM_EV_GRANT_RENEW 3u     /* mobile, lease_id, value = presented lease */
#define PM_EV_GRANT_EVAC 4u      /* mobile, lease_id (new), value = presented lease */
#define PM_EV_GRANT_RESEND 5u    /* mobile, lease_id, value = req_id */
#define PM_EV_DROP_DUP 6u        /* mobile, value = req_id: duplicate REQUEST after its lease ended */
#define PM_EV_DROP_STALE 7u      /* mobile, value = age bound in ms */
#define PM_EV_DROP_INVALID 8u    /* mobile, a = message type: wrong zone, vehicle or unregistered */
#define PM_EV_RELEASE_ACCEPT 9u  /* mobile, lease_id */
#define PM_EV_RELEASE_IGNORED 10u /* mobile, lease_id = released, value = record cur */
#define PM_EV_RELEASE_DECL 11u   /* mobile: held_lease = NONE from the holder in UNCERTAIN */
#define PM_EV_OPERATOR_CLEAR 12u /* a = 1 accepted, 0 ignored (not UNCERTAIN) */
#define PM_EV_INTRUSION_CLEAR 13u /* mobile */
#define PM_EV_OUTBOX_FULL 14u    /* value = outputs dropped so far */

/* Reasons for PM_EV_STATE. */
#define PM_WHY_GRACE_CONFIRMED 1u /* BOOT_GRACE -> FREE: every mobile confirmed outside */
#define PM_WHY_GRACE_UNCONFIRMED 2u
#define PM_WHY_GRANT 3u
#define PM_WHY_RELEASE 4u
#define PM_WHY_EXPIRED 5u
#define PM_WHY_CONFIRMED 6u      /* release + K-position confirmation */
#define PM_WHY_HOLDER_LOST 7u
#define PM_WHY_CLEAR_TIMEOUT 8u  /* not confirmed outside within t_clear after RELEASE */
#define PM_WHY_OPERATOR 9u
#define PM_WHY_EVACUATION 10u

typedef struct {
    uint8_t kind;         /* PM_CO_* */
    uint8_t dst;          /* destination node ID or PM_NODE_BROADCAST */
    uint8_t type;         /* wire message type, 0 for ALERT and EVENT */
    uint16_t lifetime_ms; /* frame header lifetime */
    uint32_t t_ms;        /* coordinator time the output was produced */
    union {
        pm_zone_grant grant;
        pm_zone_wait wait;
        pm_ack ack;
        pm_zone_clearance clearance;
        pm_zone_status status;
        struct { uint8_t code, mobile; } alert;
        struct { uint8_t code, a, b, mobile; uint32_t lease_id, value; } event;
    } u;
} pm_coord_out_t;

typedef struct {
    bool have;
    pm_est_t e;          /* latest accepted estimate */
    uint32_t acq_ms;     /* local time bound of its acquisition (receipt - age bound) */
    uint8_t streak;      /* consecutive fresh VALID outside samples, spaced >= t_persist/(K-1) */
    uint32_t streak_ms;  /* acquisition time of the last counted sample */
    bool intruding;
} pm_coord_mob_t;

typedef struct {
    bool used, ended;
    uint8_t src;
    uint32_t req_id;
    uint32_t ended_ms;
    pm_zone_grant grant; /* the original GRANT, re-sent unchanged */
} pm_coord_treq_t;

typedef struct {
    pm_zone_timing_t t;
    pm_zone_geom_t g;
    uint16_t epoch;
    uint32_t start_ms;
    uint8_t state;        /* PM_ZS_* */
    pm_holder_rec_t rec;  /* current record; stored copy may lag until persist_done */
    bool rec_dirty;
    uint16_t lease_ctr;
    uint32_t lease_end_ms; /* GRANTED: coordinator lease end, D + drift after the grant */
    uint32_t clearing_ms;  /* CLEARING entry time */
    bool release_seen;     /* holder released or declared NONE since the last grant */
    bool intrusion;
    bool inputs_healthy;
    bool run_enable;
    bool estop;            /* emergency stop on: run_enable 0, no GRANT */
    uint16_t hb_seq;
    uint32_t next_hb_ms;
    pm_coord_mob_t mob[PM_ZONE_MAX_MOBILES];
    pm_coord_treq_t treq[PM_COORD_TREQ_SLOTS];
    uint8_t queue_n;
    uint8_t queue_id[PM_STATUS_MAX_QUEUE];
    uint32_t queue_seen_ms[PM_STATUS_MAX_QUEUE];
    pm_coord_out_t out[PM_COORD_OUTBOX];
    uint8_t out_head, out_n;
    uint32_t out_dropped;
} pm_coord_t;

/* Geometry and timing must pass pm_zone_config_check(); epoch is this incarnation's
 * (already incremented and stored); persisted may be NULL for an empty record. */
void pm_coord_init(pm_coord_t *c, const pm_zone_timing_t *t, const pm_zone_geom_t *g,
                   uint16_t epoch, const pm_holder_rec_t *persisted, uint32_t now_ms);

void pm_coord_on_estimate(pm_coord_t *c, uint32_t now_ms, uint8_t mobile, const pm_est_t *e);
void pm_coord_on_request(pm_coord_t *c, uint32_t now_ms, const pm_rx_t *rx,
                         const pm_zone_request *m);
void pm_coord_on_renew(pm_coord_t *c, uint32_t now_ms, const pm_rx_t *rx, const pm_zone_renew *m);
void pm_coord_on_release(pm_coord_t *c, uint32_t now_ms, const pm_rx_t *rx,
                         const pm_zone_release *m);
/* Logged operator intervention; acts only in UNCERTAIN (CLEARANCE basis OPERATOR). */
void pm_coord_operator_clear(pm_coord_t *c, uint32_t now_ms);
void pm_coord_set_inputs_healthy(pm_coord_t *c, bool healthy);
/* Operator stop: false publishes run_enable = 0 in every heartbeat. */
void pm_coord_set_run_enable(pm_coord_t *c, bool on);
/* Emergency stop (COMMAND STOP). The latch, its origin and its clearing belong to the caller,
 * which must restore it after a restart. While on:
 *   - every ZONE_STATUS carries run_enable = 0; turning it on queues one at once;
 *   - no GRANT leaves: REQUEST and RENEW, a holder's renewal or evacuation included, get WAIT
 *     OCCUPANCY_UNCERTAIN, and a duplicate REQUEST of an outstanding lease gets that WAIT instead
 *     of the original GRANT;
 *   - nothing else changes: leases keep their expiry (GRANTED -> UNCERTAIN, never FREE, S8),
 *     RELEASE (current lease only), clearance, the holder record and OPERATOR_CLEAR work as usual.
 * Turning it off restores normal answers from the next request and heartbeat on. */
void pm_coord_set_estop(pm_coord_t *c, uint32_t now_ms, bool on);
void pm_coord_tick(pm_coord_t *c, uint32_t now_ms);

bool pm_coord_persist_pending(const pm_coord_t *c, pm_holder_rec_t *rec);
void pm_coord_persist_done(pm_coord_t *c);
bool pm_coord_pop(pm_coord_t *c, pm_coord_out_t *out);

const char *pm_zone_state_name(uint8_t state);
const char *pm_wait_reason_name(uint8_t reason);
const char *pm_coord_why_name(uint8_t why);
const char *pm_coord_event_name(uint8_t code);

#ifdef __cplusplus
}
#endif
#endif
