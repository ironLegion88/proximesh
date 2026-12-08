/* Drive: two DRV8833 modules, one per side. Each side's front and rear motor share one input pair
 * (AIN1 = BIN1, AIN2 = BIN2 on the board), so the firmware has two channels with two PWM inputs each.
 * nSLEEP of both modules is one pin: low puts both to sleep with every motor output off. */
#ifndef CAR_MOTOR_H
#define CAR_MOTOR_H
#include <stdbool.h>
#include "esp_attr.h"

typedef enum { MOTOR_L = 0, MOTOR_R = 1 } motor_side_t;

/* Drives nSLEEP low before any other pin is configured, then the four PWM inputs (all low). */
void motor_init(void);
/* Signed duty in [-1, 1] for one side, mapped by CAR_DRV8833_DECAY. While nSLEEP is low the inputs are
 * held low instead. */
void motor_set_duty(motor_side_t side, float duty);
/* Task context: every PWM input low (coast). Does not touch nSLEEP. */
void motor_outputs_zero(void);
/* nSLEEP control. Only safety.c drives it. Register writes, IRAM-safe, callable from an ISR. */
void motor_nsleep_low(void);
void motor_nsleep_high(void);
bool motor_nsleep_is_high(void);
#endif
