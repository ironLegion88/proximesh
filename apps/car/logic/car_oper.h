/* Operator side of the car: the arming gate, the ARM button and the status LED pattern.
 * Pure C99, no I/O, no clock reads.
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

/* ---- ARM button: debounced; a short press arms on release, a long press disarms ---- */
typedef enum { BTN_NONE = 0, BTN_ARM, BTN_DISARM } btn_event_t;

typedef struct {
    uint32_t debounce_ms; /* the raw level must stay unchanged this long to count */
    uint32_t long_ms;     /* held this long: BTN_DISARM at once, and the release then does nothing */
} btn_cfg_t;

typedef struct {
    bool raw_last;
    uint32_t stable_ms;
    bool pressed;         /* debounced */
    uint32_t held_ms;
    bool long_fired;      /* this press already gave BTN_DISARM (or was held at start) */
} btn_t;

/* pressed_now: level at start. A button already pressed (or stuck) at start never arms on its release. */
void btn_init(btn_t *b, bool pressed_now);
/* One sample per control period. A press released before long_ms gives BTN_ARM on the release; holding it
 * long_ms gives BTN_DISARM while still held. Arming on the release keeps a long press from arming first. */
btn_event_t btn_step(btn_t *b, const btn_cfg_t *c, bool pressed_raw, uint32_t dt_ms);

/* ---- Status LED pattern ---- */
typedef enum {
    LED_READY = 0, /* disarmed, arming possible: 100 ms flash every 2 s */
    LED_BLOCKED,   /* disarmed, arming refused (rail, battery, sense, nFAULT): 1 Hz blink */
    LED_ARMED,     /* armed: on */
    LED_FAULT,     /* latched stall or driver fault: 5 Hz blink */
} led_mode_t;

led_mode_t led_mode(bool armed, uint32_t faults, arm_block_t block);
bool led_on(led_mode_t m, uint32_t now_ms);

#endif
