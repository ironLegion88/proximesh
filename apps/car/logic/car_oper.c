#include "car_oper.h"

arm_block_t arm_check(const arm_in_t *in) {
    if (in->power_checked) {
        if (!in->sense_ok) return ARM_SENSE_FAILED;
        /* rail first: with the motor rail off the drivers are unpowered and nFAULT means nothing */
        if (!in->rail_on) return ARM_RAIL_OFF;
        if (in->vbat_low) return ARM_VBAT_LOW;
    }
    if (in->nfault_low) return ARM_DRIVER_FAULT;
    return ARM_OK;
}

const char *arm_block_text(arm_block_t b) {
    switch (b) {
    case ARM_OK: return "ok";
    case ARM_SENSE_FAILED: return "rail/battery sense not running";
    case ARM_RAIL_OFF: return "motor rail off (kill switch)";
    case ARM_VBAT_LOW: return "battery low";
    case ARM_DRIVER_FAULT: return "driver fault (nFAULT low)";
    }
    return "?";
}
