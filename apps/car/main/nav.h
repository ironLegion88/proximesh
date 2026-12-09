/* Wheel speeds and route progress s from the encoders, corrected by route positions (POSITION_EST)
 * or fused with BU03 ranges through core/loc ROUTE_1D. */
#ifndef CAR_NAV_H
#define CAR_NAV_H
#include <stdbool.h>
#include <stdint.h>
#include "loc.h"
#include "wheel_enc.h"

typedef struct {
    float v_l, v_r;          /* side speeds, m/s: mean of the side's filtered front and rear wheel speeds */
    float v_w[WHEEL_N];      /* filtered wheel speeds, m/s, in wheel_t order */
    int64_t count[WHEEL_N];  /* wheel counts read by the last update (positive forward) */
    bool disagree[SIDE_N];   /* front and rear encoder of a side disagree (CAR_ENC_DISAGREE_*) */
    uint32_t disagree_events[SIDE_N];
    float s_m;               /* route progress used by the state machine */
    float s_odo_m;           /* encoder progress, corrected by route positions */
    bool progress_known;
    int fusion;              /* 0 odometry only, 1 DEGRADED, 2 VALID (loc_validity_t) */
    float sigma_s_m;
    float s_est_m;           /* ROUTE_1D estimator output (what the car publishes as its position) */
    uint32_t est_ms;         /* local time of that estimate; 0 before the start mark */
    int64_t last_move_us;    /* last control period with a nonzero count on any wheel */
    bool stationary;         /* three consecutive periods without counts on any wheel */
} nav_state_t;

/* Lane reference of the ROUTE_1D fusion: the BU03 board's position, a constant range bias
 * (subtracted from every range) and an odometry scale (multiplies the encoder distance).
 * nav_init() starts from the car_config.h values; calibration (cal.c) replaces them. */
typedef struct {
    loc_pt3_t anchor;
    float bias_m;
    float odo_scale;
} nav_ref_t;

void nav_init(void);
/* Applies a new reference at once; route progress and its uncertainty are kept. */
void nav_set_ref(const nav_ref_t *r);
void nav_get_ref(nav_ref_t *r);
const loc_route_t *nav_route(void);
/* Declare the car is at s0 (arming at the known start mark). */
void nav_set_start(float s0_m);
void nav_clear_start(void);
/* Call once per control period. */
void nav_update(int64_t now_us, float dt_s);
void nav_get(nav_state_t *out);
/* BU03 range to the reference, millimetres, from the spatial node link (stub until wired). */
void nav_on_range_mm(uint32_t range_mm);
/* Route position s of this car from a ROUTE_1D POSITION_EST, age_ms old at receipt. The first one
 * makes progress known; later ones pull the encoder progress towards them (CAR_POS_GAIN). */
void nav_on_position(float s_m, uint32_t age_ms);
#endif
