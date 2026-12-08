/* Tunables. Mechanical and encoder numbers are PLACEHOLDERS until VEH-01 measures them. */
#ifndef CAR_CONFIG_H
#define CAR_CONFIG_H
#include "car_sm.h"
#include "demo_registration.h"

/* Drive: four 12 V 120 rpm N20 encoder motors on two DRV8833, motor rail ~10 V from one MP1584 per driver.
 * Encoder: x4 quadrature counts per wheel revolution = 4 x encoder lines per motor revolution x gear ratio. */
#define CAR_ENC_LINES_PER_MOTOR_REV 7.0f /* MEASURE: pulses per channel per motor-shaft turn (N20 magnetic: often 7) */
#define CAR_GEAR_RATIO 100.0f            /* MEASURE: the 120 rpm gearbox ratio is not known (see README) */
#define CAR_ENC_COUNTS_PER_WHEEL_REV (4.0f * CAR_ENC_LINES_PER_MOTOR_REV * CAR_GEAR_RATIO)
#define CAR_WHEEL_DIAMETER_M 0.043f      /* MEASURE on the 4WD chassis */
/* Positive counts = forward. The right side is mirrored. Check every wheel by hand (BENCH-CHECKLIST). */
#define CAR_ENC_FL_INVERT 0
#define CAR_ENC_RL_INVERT 0
#define CAR_ENC_FR_INVERT 1
#define CAR_ENC_RR_INVERT 1
#define CAR_MOTOR_R_INVERT 0
#define CAR_MOTOR_L_INVERT 0

/* DRV8833 decay mode: DRV8833_DECAY_SLOW (0) brakes between PWM pulses, so wheel speed follows duty nearly
 * linearly down to low duty, which suits the speed loop; DRV8833_DECAY_FAST (1) coasts between pulses. */
#define CAR_DRV8833_DECAY 0
#define CAR_PWM_FREQ_HZ 20000
#define CAR_CTRL_PERIOD_MS 10
#define CAR_SPEED_FILTER_ALPHA 0.4f

/* Wheel speed at full duty: 120 rpm at 12 V, so about 100 rpm on the 10 V rail. MEASURE with `duty`. */
#define CAR_WHEEL_RPM_FULL_DUTY 100.0f
#define CAR_V_FULL_DUTY_MPS (CAR_WHEEL_RPM_FULL_DUTY / 60.0f * 3.14159265f * CAR_WHEEL_DIAMETER_M)

/* PI (duty per m/s). Feed-forward is 1 / speed at full duty; retune all three on the bench. */
#define CAR_PI_KP 0.8f
#define CAR_PI_KI 2.5f
#define CAR_PI_KFF (1.0f / CAR_V_FULL_DUTY_MPS)
#define CAR_DUTY_MAX 0.85f

/* Timing, IF-COORDINATION 4.13 */
#define CAR_T_CTL_MS 500
#define CAR_T_STOP_BUDGET_US 100000
#define CAR_T_HALT_BUDGET_US 300000

/* Stall: a wheel on a side driven at CAR_STALL_DUTY_MIN or more that has not turned CAR_STALL_MIN_COUNTS in the
 * commanded direction for CAR_STALL_TIME_MS latches a fault: nSLEEP low and disarm, cleared by the next arm. The
 * closed-loop under-speed check (side speed below CAR_STALL_SPEED_FRAC of a target of at least
 * CAR_STALL_MIN_TARGET_MPS for the same time) does the same. */
#ifndef CAR_NO_WHEELS
#define CAR_NO_WHEELS 0 /* 1 only in the no-wheels bench image (idf.py -DCAR_NO_WHEELS=1): stall check off */
#endif
#define CAR_STALL_DUTY_MIN 0.30f /* MEASURE: above the duty at which a wheel on the floor starts to turn */
#define CAR_STALL_MIN_COUNTS 16
#define CAR_STALL_TIME_MS 1000
#define CAR_STALL_SPEED_FRAC 0.2f
#define CAR_STALL_MIN_TARGET_MPS 0.05f
/* Front and rear encoder of a side differ by more than this for this long: disagreement flag (reported). */
#define CAR_ENC_DISAGREE_MPS 0.05f
#define CAR_ENC_DISAGREE_MS 300

/* Power sense on ADC1 (12 dB, eFuse curve-fitting calibration), sampled every CAR_POWER_PERIOD_MS. Arming needs the
 * motor rail on and the battery not low; an armed car disarms when either fails. The no-wheels bench image runs on a
 * bare Glyph and does not check them. */
#ifndef CAR_POWER_CHECKS
#define CAR_POWER_CHECKS (!CAR_NO_WHEELS)
#endif
#define CAR_POWER_PERIOD_MS 50u
/* 3S pack through 47 k / 10 k: 12.6 V full gives 2.21 V at the pin. */
#define CAR_VBAT_R_TOP_OHM 47000u
#define CAR_VBAT_R_BOT_OHM 10000u
#define CAR_VBAT_TRIM 1.0f    /* MEASURE: multimeter pack voltage / reported vbat */
#define CAR_VBAT_LOW_MV 9900u /* 3.3 V per cell */
#define CAR_VBAT_HYST_MV 300u /* arming possible again above 10.2 V */
#define CAR_VBAT_HOLD_MS 500u /* below the threshold this long (load dips at motor start do not count) */
/* Motor rail after the kill switch through 33 k / 10 k: 10 V gives 2.33 V at the pin. That is below the S3's
 * guaranteed logic-high level (0.75 x 3.3 V), so the rail is read as a voltage, not as a digital input. */
#define CAR_KILL_R_TOP_OHM 33000u
#define CAR_KILL_R_BOT_OHM 10000u
#define CAR_KILL_TRIM 1.0f
#define CAR_RAIL_ON_MV 6000u  /* rail on above this ... */
#define CAR_RAIL_OFF_MV 4000u /* ... off below this */

/* ARM button: a short press arms on release (if the gate allows it), holding CAR_BTN_LONG_MS disarms. */
#define CAR_BTN_DEBOUNCE_MS 50u
#define CAR_BTN_LONG_MS 1500u

/* Status LED on GPIO43 (pad TX, U0TXD). The console is on the native USB; only the ROM boot messages use UART0
 * TX, before the application takes the pin. 0 leaves GPIO43 to UART0 (needed for a UART console). */
#ifndef CAR_STATUS_LED
#define CAR_STATUS_LED 1
#endif
#define CAR_STATUS_LED_ACTIVE_HIGH 1 /* LED from the pin to GND through its resistor */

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

/* BU03 UART2 range (uwb.c). Bench capture (host/uwb/README.md): slot 0 is in millimetres and the
 * documented checksum (sum mod 256) holds, so frames failing it are dropped. */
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
