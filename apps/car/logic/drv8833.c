#include "drv8833.h"

void drv8833_inputs(float duty, drv8833_decay_t decay, uint32_t full, uint32_t *in1, uint32_t *in2) {
    if (duty > 1.0f) duty = 1.0f;
    if (duty < -1.0f) duty = -1.0f;
    float a = duty < 0.0f ? -duty : duty;
    if (!(a >= DRV8833_DUTY_ZERO)) { /* also catches NaN */
        *in1 = 0; *in2 = 0;
        return;
    }
    uint32_t on = (uint32_t)(a * (float)full + 0.5f); /* drive share of the period, in counts */
    if (on > full) on = full;
    if (on == 0) { *in1 = 0; *in2 = 0; return; } /* rounds to no drive: coast, not a full brake */
    uint32_t drive_hi, drive_lo;
    if (decay == DRV8833_DECAY_SLOW) {
        /* driving input held high, the other high (brake) except for the drive share */
        drive_hi = full;
        drive_lo = full - on;
    } else {
        /* driving input high for the drive share, the other low (coast between pulses) */
        drive_hi = on;
        drive_lo = 0;
    }
    if (duty > 0.0f) { *in1 = drive_hi; *in2 = drive_lo; }
    else { *in1 = drive_lo; *in2 = drive_hi; }
}
