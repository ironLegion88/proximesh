/* Motor rail and battery sense of the car controller. Pure C99, no I/O, no clock reads.
 * The ADC driver (main/power.c) turns pin voltages into these inputs. */
#ifndef CAR_POWER_H
#define CAR_POWER_H
#include <stdbool.h>
#include <stdint.h>

/* Resistor divider: source - r_top - pin - r_bot - GND. trim corrects the whole chain (resistor tolerance,
 * ADC calibration) from one multimeter reading: trim = multimeter / reported, 1.0 untrimmed. */
typedef struct {
    uint32_t r_top_ohm, r_bot_ohm;
    float trim;
} divider_t;

/* Source voltage in mV for a pin voltage in mV. */
uint32_t divider_source_mv(const divider_t *d, uint32_t pin_mv);

/* Motor rail after the kill switch: on above on_mv, off below off_mv, unchanged in between. */
typedef struct {
    uint32_t on_mv, off_mv;
} rail_cfg_t;

bool rail_on_step(bool was_on, const rail_cfg_t *c, uint32_t rail_mv);

/* Battery low, with hysteresis and a hold time so that a dip under motor start current does not trip it. */
typedef struct {
    uint32_t low_mv;   /* low after the pack stays below this for hold_ms ... */
    uint32_t hyst_mv;  /* ... and until it is above low_mv + hyst_mv again */
    uint32_t hold_ms;
} vbat_cfg_t;

typedef struct {
    bool init;
    bool low;
    uint32_t below_ms;
} vbat_t;

void vbat_init(vbat_t *b);
/* Returns the low flag. The first sample decides at once, without the hold time. */
bool vbat_step(vbat_t *b, const vbat_cfg_t *c, uint32_t pack_mv, uint32_t dt_ms);

#endif
