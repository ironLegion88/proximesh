/* Four-wheel encoder logic of the 4WD car. Pure C99, no I/O, no clock reads.
 *
 * Each side has a front and a rear motor driven from one DRV8833 input pair, so the side has one speed:
 * the mean of its two encoders. A side whose two encoders disagree for a while raises a flag.
 * The stall detector watches every wheel on its own: a commanded side with one wheel that does not turn
 * (blocked, motor wired backwards, encoder unplugged) trips it, so the speed loop never runs on a mean
 * that hides a dead wheel. */
#ifndef WHEEL_ENC_H
#define WHEEL_ENC_H
#include <stdbool.h>
#include <stdint.h>

/* Wheel order: the left side first, front before rear. Side of wheel w is w / 2. */
typedef enum { WHEEL_FL = 0, WHEEL_RL = 1, WHEEL_FR = 2, WHEEL_RR = 3, WHEEL_N = 4 } wheel_t;
typedef enum { SIDE_L = 0, SIDE_R = 1, SIDE_N = 2 } side_t;

/* ---- Side speed and disagreement ---- */
typedef struct {
    float disagree_mps;   /* |v_front - v_rear| above this ... */
    uint32_t disagree_ms; /* ... for at least this long raises the flag */
} side_speed_cfg_t;

typedef struct {
    uint32_t over_ms;     /* time the two encoders have disagreed without a break */
    bool disagree;        /* flag; drops as soon as they agree again */
    uint32_t events;      /* rising edges of the flag */
} side_speed_t;

void side_speed_init(side_speed_t *s);
/* Returns the side speed (mean of front and rear, m/s) and updates the disagreement flag. */
float side_speed_step(side_speed_t *s, const side_speed_cfg_t *c, float v_front, float v_rear, uint32_t dt_ms);

/* ---- Stall: a wheel that does not turn while its side is driven ---- */
typedef struct {
    float duty_min;       /* |duty| at or above this: the side is commanded */
    uint32_t time_ms;     /* commanded this long without movement: stall */
    int32_t min_counts;   /* encoder counts in the commanded direction that count as movement */
} wheel_stall_cfg_t;

typedef struct {
    int64_t ref;          /* count at the start of the current window */
    uint32_t still_ms;    /* commanded time without movement */
} wheel_stall_t;

void wheel_stall_init(wheel_stall_t *w, int64_t count);
/* duty: the duty applied to the wheel's side; count: the wheel's cumulative count, positive forward.
 * Counts against the commanded direction are not movement. Returns true while stalled. */
bool wheel_stall_step(wheel_stall_t *w, const wheel_stall_cfg_t *c, float duty, int64_t count, uint32_t dt_ms);

/* ---- Under-speed: the closed-loop side speed stays far below its target ---- */
typedef struct {
    float frac;           /* side speed (in the target direction) below frac x |target| ... */
    float min_target_mps; /* ... while |target| is at least this ... */
    uint32_t time_ms;     /* ... for this long: stall */
} underspeed_cfg_t;

/* slow_ms is the caller's per-side timer. Returns true once the condition has held for time_ms. */
bool underspeed_step(uint32_t *slow_ms, const underspeed_cfg_t *c, float target_mps, float v_mps, uint32_t dt_ms);

#endif
