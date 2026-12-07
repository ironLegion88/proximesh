/* pm_zone: definitions shared by the zone coordinator (pm_coord.h) and the
 * vehicle client (pm_client.h): timing, zone geometry, position estimates and
 * the inflated occupancy predicate (IF-COORDINATION 4.10, 4.13; CRD-05).
 *
 * C99, no dynamic allocation, no I/O. Time is injected as a wrapping uint32
 * millisecond counter on the caller's local clock. Lengths are millimetres.
 */
#ifndef PM_ZONE_H
#define PM_ZONE_H

#include <stdbool.h>
#include <stdint.h>

#include "pm_wire.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Wrap-safe comparison: true when time a is at or after time b. */
static inline bool pm_time_ge(uint32_t a, uint32_t b) { return (int32_t)(a - b) >= 0; }

/* lease_id = coordinator epoch (u16) << 16 | per-incarnation counter (u16); 0 is NONE. */
#define PM_LEASE_MAKE(epoch, ctr) ((((uint32_t)(epoch)) << 16) | (uint32_t)(uint16_t)(ctr))
#define PM_LEASE_EPOCH(id) ((uint16_t)((uint32_t)(id) >> 16))
#define PM_LEASE_CTR(id) ((uint16_t)((uint32_t)(id) & 0xFFFFu))

/* Receive metadata taken from the frame header of a decoded message. */
typedef struct {
    uint8_t src;       /* header origin */
    uint8_t hop_count; /* header hop_count at receipt */
    uint16_t age_ms;   /* header age_ms at receipt */
} pm_rx_t;

/* Age uncertainty u = 10 ms x (hop_count + 1): the bound on age not captured
 * in age_ms, including the last hop (IF-COORDINATION 4.13). */
uint32_t pm_age_unc_ms(uint8_t hop_count);
/* Upper bound on a message's age at receipt: age_ms + u. */
uint32_t pm_rx_age_ms(const pm_rx_t *rx);

/* Timing parameters (IF-COORDINATION 4.13). Defaults in brackets. */
typedef struct {
    uint32_t hb_ms;           /* H, ZONE_STATUS period [150] */
    uint32_t t_cl_ms;         /* coordinator-lost timeout at the client [600] */
    uint32_t rto_ms;          /* retransmission timeout [100] */
    uint8_t n_r;              /* retransmissions per attempt [3] */
    uint32_t t_occ_ms;        /* maximum estimate age for any decision [500] */
    uint32_t lease_ms;        /* D, lease duration [8000] */
    uint32_t t_enter_ms;      /* enter-by, from the first send of the request [3000] */
    uint32_t t_cross_max_ms;  /* worst-case zone crossing time [4000] */
    uint32_t entry_margin_ms; /* entry rule: remaining >= t_cross_max + margin [1000] */
    uint8_t k_confirm;        /* K, VALID outside estimates needed for clearance [3] */
    uint32_t t_persist_ms;    /* minimum span of the K estimates [300] */
    uint32_t t_grace_ms;      /* restart grace [9000] */
    uint32_t t_ctl_ms;        /* run_enable lifetime from creation [500] */
    uint32_t t_req_ms;        /* request validity and T_req memory [2000] */
    uint32_t drift_ms;        /* coordinator-side lease extension, >= 2*100 ppm*D + 10 [12] */
    uint32_t t_retry_ms;      /* client re-request period after WAIT or silence [500] */
    uint32_t t_clear_ms;      /* CLEARING window before UNCERTAIN [3000] */
    uint32_t t_queue_ms;      /* queue entry lifetime without a new REQUEST [1500] */
} pm_zone_timing_t;

void pm_zone_timing_default(pm_zone_timing_t *t);

/* Registered mobile (registration `vehicles` entry, IF-SPATIAL 4.3). */
#define PM_MOB_ROUTE_1D 1u /* car on the registered route: along-route interval test */
#define PM_MOB_PLANAR 2u   /* 2-D mobile (UGV, surrogate): footprint disc vs zone rectangle */
typedef struct {
    uint8_t id;                /* node ID: frame origin, REQUEST vehicle, POSITION_EST target */
    uint8_t kind;              /* PM_MOB_* */
    int32_t l_front_mm;        /* antenna to front extreme */
    int32_t l_rear_mm;         /* antenna to rear extreme */
    int32_t half_width_mm;
    int32_t v_max_mm_s;        /* speed bound used for age inflation */
    int32_t sigma_valid_mm;    /* 1-sigma assumed for a VALID estimate without covariance */
    int32_t sigma_degraded_mm; /* 1-sigma assumed for a DEGRADED one (zone pose summaries) */
} pm_mobile_cfg_t;

#define PM_ZONE_MAX_MOBILES 4
typedef struct {
    uint8_t zone_id;
    uint8_t reg_version; /* registration version; POSITION_EST frame_id must match */
    /* Registered route (ROUTE_1D mobiles), along-route s of the lines. */
    int32_t s_stop_mm, s_entry_mm, s_exit_mm;
    /* Zone extent in the arena frame (PLANAR mobiles), axis-aligned. */
    int32_t x_min_mm, x_max_mm, y_min_mm, y_max_mm;
    uint16_t k_x100;   /* k of k*sigma, times 100 (245 = 2.45) */
    int32_t margin_mm; /* fixed inflation margin */
    uint8_t n_mobiles;
    pm_mobile_cfg_t mobile[PM_ZONE_MAX_MOBILES];
} pm_zone_geom_t;

/* Configuration check results. */
#define PM_CFG_OK 0
#define PM_CFG_E_TIMING (-1)    /* a 4.13 constraint between timing parameters fails */
#define PM_CFG_E_ZONE (-2)      /* empty span or rectangle */
#define PM_CFG_E_STOP_LINE (-3) /* stop line closer than l_front + delta_max to the entry line */
#define PM_CFG_E_MOBILE (-4)    /* bad, duplicate or reserved mobile ID, kind or footprint */

/* Rejects inconsistent timing and geometry. For every ROUTE_1D mobile it requires
 * s_entry - s_stop > l_front + delta_max, with delta_max = k*sigma_degraded +
 * v_max*t_occ + margin: a car waiting at its stop line must count as outside,
 * or it would hold INTRUSION and block every grant. */
int pm_zone_config_check(const pm_zone_timing_t *t, const pm_zone_geom_t *g);
/* delta = k*sigma + v_max*age + margin, rounded up (mm). */
int32_t pm_zone_delta_mm(const pm_zone_geom_t *g, const pm_mobile_cfg_t *m, uint32_t sigma_mm,
                         uint32_t age_ms);
const pm_mobile_cfg_t *pm_zone_mobile(const pm_zone_geom_t *g, uint8_t id);

/* A position estimate as the coordinator uses it. */
typedef struct {
    uint8_t mode, state;  /* PM_MODE_*, PM_STATE_* */
    int32_t x_mm, y_mm;   /* ROUTE_1D: x = along-route s of the antenna */
    uint32_t sigma_mm;    /* sigma_s (ROUTE_1D) or sqrt(lambda_max(P)) (2-D) */
    uint32_t age_ms;      /* upper bound on the estimate's age at receipt */
    uint8_t reg_version;
} pm_est_t;

/* From a POSITION_EST record: age = record age + age uncertainty + wire age + u. */
void pm_est_from_pose_rec(pm_est_t *e, const pm_pose_rec *r, const pm_rx_t *rx);
/* From a zone message pose summary (no covariance): sigma is the mobile's bound for
 * the reported state; the registration version is taken as the coordinator's. */
void pm_est_from_pose_sum(pm_est_t *e, const pm_pose_sum *p, const pm_rx_t *rx,
                          const pm_mobile_cfg_t *m, uint8_t reg_version);

typedef enum { PM_OCC_OUTSIDE = 0, PM_OCC_INSIDE = 1, PM_OCC_UNKNOWN = 2 } pm_occ_t;
/* Inflated occupancy of mobile m from estimate e that is now age_ms old.
 * UNKNOWN (callers treat it as inside) when the estimate is older than t_occ,
 * LOST, of a mode that does not fit the mobile's kind, or from another
 * registration. ROUTE_1D: [s - l_rear - d, s + l_front + d] against
 * [s_entry, s_exit]. PLANAR: disc of radius (footprint corner + d) against the
 * zone rectangle. Touching counts as inside. */
pm_occ_t pm_zone_occupancy(const pm_zone_geom_t *g, const pm_zone_timing_t *t,
                           const pm_mobile_cfg_t *m, const pm_est_t *e, uint32_t age_ms);

#ifdef __cplusplus
}
#endif
#endif
