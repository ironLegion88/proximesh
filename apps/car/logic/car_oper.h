/* Operator side of the car: the arming gate. Pure C99, no I/O, no clock reads.
 * The same preconditions decide an arm request (CLI `arm`, ARM button) and keep holding while armed:
 * the car disarms as soon as one fails. */
#ifndef CAR_OPER_H
#define CAR_OPER_H
#include <stdbool.h>
#include <stdint.h>

typedef enum {
    ARM_OK = 0,
    ARM_SENSE_FAILED,   /* rail or battery sense did not start: nothing is known, so no arming */
    ARM_RAIL_OFF,       /* motor kill switch off (motor rail not powered) */
    ARM_VBAT_LOW,       /* pack below the low threshold (with hysteresis) */
    ARM_DRIVER_FAULT,   /* nFAULT low */
} arm_block_t;

typedef struct {
    bool power_checked; /* false only in the no-wheels bench image: rail and battery are not checked */
    bool sense_ok;      /* the ADC and its readings are up */
    bool rail_on;
    bool vbat_low;
    bool nfault_low;
} arm_in_t;

/* First precondition that fails, in the order of the enum, or ARM_OK. */
arm_block_t arm_check(const arm_in_t *in);
const char *arm_block_text(arm_block_t b);

#endif
