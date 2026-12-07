#ifndef CAR_MOTOR_H
#define CAR_MOTOR_H
#include <stdbool.h>
#include "esp_attr.h"

typedef enum { MOTOR_L = 0, MOTOR_R = 1 } motor_side_t;

/* Configures STBY as a driven-low output before anything else, then PWM and direction pins (all low). */
void motor_init(void);
/* Signed duty in [-1, 1]; ignored while drivers are disabled (duty is still latched at zero). */
void motor_set_duty(motor_side_t side, float duty);
/* Task-context PWM off and direction pins low. Does not touch STBY. */
void motor_outputs_zero(void);
/* STBY control. Only safety.c calls these. IRAM-safe, callable from ISR. */
void motor_stby_low(void);
void motor_stby_high(void);
bool motor_stby_is_high(void);
#endif
