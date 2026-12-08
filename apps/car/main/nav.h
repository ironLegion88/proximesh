/* Wheel speeds and route progress s from the encoders, corrected by route positions (POSITION_EST)
 * or fused with BU03 ranges through core/loc ROUTE_1D. */
#ifndef CAR_NAV_H
#define CAR_NAV_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float v_l, v_r;          /* filtered m/s */
    float s_m;               /* route progress used by the state machine */
    float s_odo_m;           /* encoder progress, corrected by route positions */
    bool progress_known;
    int fusion;              /* 0 odometry only, 1 DEGRADED, 2 VALID (loc_validity_t) */
    float sigma_s_m;
    float s_est_m;           /* ROUTE_1D estimator output (what the car publishes as its position) */
    uint32_t est_ms;         /* local time of that estimate; 0 before the start mark */
    int64_t last_move_us;    /* last control period with a nonzero encoder count */
    bool stationary;         /* three consecutive periods without counts */
} nav_state_t;

void nav_init(void);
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
