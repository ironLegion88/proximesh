/* Motor rail (after the kill switch) and 3S battery sense on ADC1, with the eFuse curve-fitting calibration. */
#ifndef CAR_POWER_SENSE_H
#define CAR_POWER_SENSE_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool checked;     /* CAR_POWER_CHECKS: false in the no-wheels bench image */
    bool sense_ok;    /* ADC up and sampled at least once */
    bool calibrated;  /* eFuse calibration in use; otherwise a nominal raw-to-mV scale */
    uint32_t vbat_mv; /* pack, through the divider and trim */
    uint32_t rail_mv; /* motor rail after the kill switch */
    bool rail_on;
    bool vbat_low;
} power_state_t;

void power_init(void);
/* Control task, every period: samples both channels every CAR_POWER_PERIOD_MS. */
void power_update(uint32_t dt_ms);
void power_get(power_state_t *out);
#endif
