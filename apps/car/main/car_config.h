/* Tunables. Mechanical and encoder numbers are PLACEHOLDERS until VEH-01 measures them. */
#ifndef CAR_CONFIG_H
#define CAR_CONFIG_H
#include "car_sm.h"
#include "demo_registration.h"

/* Encoder: x4 quadrature counts per wheel revolution = motor CPR x gear ratio. Measure (VEH-01). */
#define CAR_ENC_COUNTS_PER_WHEEL_REV 1400.0f
#define CAR_WHEEL_DIAMETER_M 0.043f
#define CAR_ENC_R_INVERT 1 /* right motor is mirrored */
#define CAR_ENC_L_INVERT 0
#define CAR_MOTOR_R_INVERT 0
#define CAR_MOTOR_L_INVERT 0

#define CAR_PWM_FREQ_HZ 20000
#define CAR_CTRL_PERIOD_MS 10
#define CAR_SPEED_FILTER_ALPHA 0.4f

/* PI (duty per m/s). Feed-forward 1/v_max_duty1; retune on the bench. */
#define CAR_PI_KP 0.8f
#define CAR_PI_KI 2.5f
#define CAR_PI_KFF 1.6f
#define CAR_DUTY_MAX 0.85f

/* Timing, IF-COORDINATION 4.13 */
#define CAR_T_CTL_MS 500
#define CAR_T_STOP_BUDGET_US 100000
#define CAR_T_HALT_BUDGET_US 300000

/* Stall / encoder fault: commanded motion with no wheel movement */
#ifndef CAR_NO_WHEELS
#define CAR_NO_WHEELS 0 /* 1 only in the no-wheels bench image (idf.py -DCAR_NO_WHEELS=1): stall check off */
#endif
#define CAR_STALL_SPEED_FRAC 0.2f
#define CAR_STALL_TIME_MS 1000
#define CAR_STALL_MIN_TARGET_MPS 0.05f

/* Bench mode limits */
#define CAR_BENCH_MAX_MPS 0.30f
#define CAR_BENCH_DEFAULT_TTL_MS 3000

/* Share of the gap to a received route position (POSITION_EST) closed per estimate; the
 * encoders carry progress between estimates. */
#define CAR_POS_GAIN 0.3f

/* Taped route and zone, along-route metres (placeholders, set from the lane survey) */
#define CAR_ROUTE_LEN_M 6.0f
#define CAR_ROUTE_ANCHOR_X 3.0f
#define CAR_ROUTE_ANCHOR_Y 1.5f
#define CAR_ROUTE_ANCHOR_Z 0.30f
#define CAR_ROUTE_TAG_Z 0.10f

/* BU03 UART2 range (uwb.c). The unit is UNCONFIRMED until a bench capture: millimetres assumed.
 * Frames failing the documented checksum (sum mod 256) are dropped; if the bench shows the rule is
 * wrong, every frame lands in csum_dropped and this is the switch to revisit. */
#define CAR_UWB_MM_PER_UNIT 1u
#define CAR_UWB_STRICT_CHECKSUM 1
#define CAR_UWB_MAX_RANGE_MM 30000u
/* Own ROUTE_1D POSITION_EST period when the car estimates its own position (NVS uwb = 1). */
#define CAR_POS_PERIOD_MS 100u

static inline car_cfg_t car_default_cfg(void) {
    /* Stop and exit lines are the coordinator's registered route lines (demo_registration.h). */
    car_cfg_t c = {.request_point_m = 2.0f, .stop_line_m = DEMO_ROUTE_STOP_MM / 1000.0f, .brake_margin_m = 0.10f,
                   .exit_line_m = DEMO_ROUTE_EXIT_MM / 1000.0f, .route_end_m = 5.5f, .v_cruise_mps = 0.20f,
                   .v_approach_mps = 0.12f, .v_cross_mps = 0.15f, .t_cross_max_ms = 4000,
                   .entry_margin_ms = 1000, .t_retry_ms = 500};
    return c;
}
#endif
