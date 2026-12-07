#include "speed_pi.h"

void speed_pi_init(speed_pi_t *p, float kp, float ki, float kff, float out_max) {
    p->kp = kp; p->ki = ki; p->kff = kff; p->out_max = out_max; p->i_term = 0.0f;
}
void speed_pi_reset(speed_pi_t *p) { p->i_term = 0.0f; }

float speed_pi_step(speed_pi_t *p, float target, float meas, float dt) {
    float err = target - meas;
    float ff = p->kff * target;
    float u = ff + p->kp * err + p->i_term;
    float sat = u > p->out_max ? p->out_max : (u < -p->out_max ? -p->out_max : u);
    /* integrate only when not pushing further into saturation */
    if (u == sat || (u > sat && err < 0.0f) || (u < sat && err > 0.0f)) p->i_term += p->ki * err * dt;
    if (p->i_term > p->out_max) p->i_term = p->out_max;
    if (p->i_term < -p->out_max) p->i_term = -p->out_max;
    return sat;
}
