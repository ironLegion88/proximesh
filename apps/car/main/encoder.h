/* Four quadrature encoders on the S3's four PCNT units, x4 decoding. */
#ifndef CAR_ENCODER_H
#define CAR_ENCODER_H
#include <stdint.h>
#include "wheel_enc.h"
void encoder_init(void);
/* Signed cumulative x4 counts of one wheel since init, positive forward (CAR_ENC_*_INVERT applied). */
int64_t encoder_count(wheel_t w);
#endif
