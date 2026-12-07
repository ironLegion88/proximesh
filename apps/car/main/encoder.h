#ifndef CAR_ENCODER_H
#define CAR_ENCODER_H
#include <stdint.h>
typedef enum { ENC_L = 0, ENC_R = 1 } enc_side_t;
void encoder_init(void);
/* Signed cumulative x4 counts since init (direction normalised by the invert flags). */
int64_t encoder_count(enc_side_t side);
#endif
