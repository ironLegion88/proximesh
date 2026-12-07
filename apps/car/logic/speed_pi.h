/* Wheel-speed PI controller with feed-forward and anti-windup. Output is a signed duty in [-1, 1]. */
#ifndef SPEED_PI_H
#define SPEED_PI_H
typedef struct {
    float kp, ki, kff;   /* duty per (m/s), duty per (m/s*s), duty per m/s */
    float out_max;       /* 0..1 */
    float i_term;
} speed_pi_t;

void speed_pi_init(speed_pi_t *p, float kp, float ki, float kff, float out_max);
void speed_pi_reset(speed_pi_t *p);
float speed_pi_step(speed_pi_t *p, float target_mps, float meas_mps, float dt_s);
#endif
