/* DRV8833 H-bridge input mapping. Pure C99, no I/O.
 *
 * One bridge has two inputs; on the car both are PWM outputs. DRV8833 truth table (nSLEEP high):
 *   IN1 IN2
 *    0   0   coast (outputs off, fast decay)
 *    1   0   forward (OUT1 high, OUT2 low)
 *    0   1   reverse
 *    1   1   brake (both low sides on, slow decay)
 * nSLEEP low puts the whole device to sleep with every output off, whatever the inputs.
 *
 * Slow decay holds one input high and pulses the other low: between drive pulses the bridge brakes, so
 * the motor current recirculates slowly and the speed follows the duty almost linearly, also at low duty.
 * Fast decay pulses one input high with the other low: between pulses the bridge coasts. */
#ifndef DRV8833_H
#define DRV8833_H
#include <stdint.h>

typedef enum { DRV8833_DECAY_SLOW = 0, DRV8833_DECAY_FAST = 1 } drv8833_decay_t;

/* Duty magnitudes below this are zero: both inputs low (coast). */
#define DRV8833_DUTY_ZERO 0.001f

/* Compare values for IN1 and IN2 of one bridge, each in [0, full], where `full` is the PWM count that
 * holds an input high for the whole period. duty is signed in [-1, 1] (clamped); positive drives
 * forward (IN1 side high). Zero gives both inputs low in either decay mode. */
void drv8833_inputs(float duty, drv8833_decay_t decay, uint32_t full, uint32_t *in1, uint32_t *in2);

#endif
