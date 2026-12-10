/* Car side of the zone protocol: filters the mesh messages addressed to the car, drives the
 * pm_client kernel (core/coord) and maps it onto the car state machine inputs.
 * Pure C99, no I/O, no clock reads; the caller serialises access and owns pm_net.
 *
 * Rules:
 *  - run_enable: only a ZONE_STATUS from the coordinator node that pm_client accepts as newer
 *    (epoch, hb_seq) feeds the watchdog, with wire age = header age_ms + local queue delay and
 *    u = 10 ms x (hop_count + 1). A newer ZONE_STATUS without run_enable withdraws it.
 *  - Zone replies (GRANT, WAIT, CLEARANCE, ACK) count only from the coordinator node.
 *  - Position: POSITION_EST records with target = this car, frame_id = the registration
 *    version and mode ROUTE_1D, younger than t_occ at receipt and newer than the last one.
 *    With self_pos the car is its own estimator: received records about it are dropped and
 *    car_coord_own_pose() supplies the position; car_coord_pose_rec() builds what it publishes.
 *  - Entry (X-01): before entry the lease is reported valid only while pm_client_may_enter()
 *    holds (the latest ZONE_STATUS names this car as holder of its own lease_id) and the
 *    latest own position is VALID and younger than t_occ. Stale or missing positions keep
 *    the car at the line.
 *  - Emergency stop: a COMMAND STOP from any node for every node (target 255) or for this car
 *    is reported once per command (pm_stop.h); the caller stops the car and disarms it.
 */
#ifndef CAR_COORD_H
#define CAR_COORD_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "pm_client.h"
#include "pm_stop.h"

typedef struct {
    uint8_t car_id;      /* own node ID: REQUEST vehicle, POSITION_EST target */
    uint8_t coord_id;    /* coordinator node ID */
    uint8_t zone_id;
    uint8_t reg_version; /* POSITION_EST frame_id that counts */
    bool self_pos;       /* the car estimates its own position (BU03 on the car) */
} car_coord_cfg_t;

typedef struct {
    pm_client_t cl;
    car_coord_cfg_t cfg;
    bool have_pos;
    uint8_t pos_state;   /* PM_STATE_* of the latest accepted record */
    int32_t pos_s_mm;
    uint32_t pos_acq_ms; /* local time the estimate was taken (receipt - age bound) */
    uint32_t n_status, n_pos, n_pos_drop, n_foreign;
    pm_stop_rx_t stop;
} car_coord_t;

/* What the caller does after a frame. */
typedef struct {
    bool feed_run;        /* safety_feed_run_enable(T_ctl, wire_age_ms, u_ms) */
    bool stop_run;        /* the coordinator withdrew run_enable: expire it now */
    uint32_t wire_age_ms; /* header age_ms + local queue delay */
    uint32_t u_ms;        /* 10 ms x (hop_count + 1) */
    bool pos;             /* new own route position for nav */
    float pos_s_m;
    uint32_t pos_age_ms;  /* age bound of the estimate at receipt */
    int estop;            /* PM_STOP_NEW: stop and disarm now; PM_STOP_REPEAT: a copy of one taken */
    pm_stop_t stop;       /* what the STOP carried, with estop set */
} car_coord_act_t;

/* Inputs of the car state machine that come from the link (car_link_status_t). */
typedef struct {
    bool coord_fresh;
    bool lease_valid;
    uint32_t lease_remaining_ms;
    bool release_acked;
    bool pos_fresh;
} car_coord_status_t;

void car_coord_init(car_coord_t *k, const pm_zone_timing_t *t, const car_coord_cfg_t *cfg,
                    uint32_t nonce, uint32_t now_ms);
/* A frame pm_net delivered to this node. queue_delay_ms: radio receipt to this call. */
void car_coord_on_frame(car_coord_t *k, uint32_t now_ms, const pm_header *h, uint32_t queue_delay_ms,
                        const uint8_t *payload, size_t len, car_coord_act_t *act);
/* Own estimate (self_pos): state PM_STATE_*, along-route s in mm, local time it was computed.
 * Ignored unless newer than the last one; it then counts for the entry rule and rides in
 * REQUEST, RENEW and RELEASE like a received one. */
void car_coord_own_pose(car_coord_t *k, uint8_t state, int32_t s_mm, uint32_t acq_ms);
/* The ROUTE_1D POSITION_EST record for an own estimate: target and estimator = car_id, frame
 * = reg_version, one reference (the lane BU03); LOST carries no position or covariance.
 * age_us: estimate to send. */
void car_coord_pose_rec(const car_coord_cfg_t *cfg, uint8_t state, int32_t s_mm, uint32_t sigma_mm,
                        uint32_t age_us, uint8_t seq, pm_pose_rec *out);
bool car_coord_pos_fresh(const car_coord_t *k, uint32_t now_ms);
void car_coord_status(const car_coord_t *k, uint32_t now_ms, car_coord_status_t *st);

#endif
