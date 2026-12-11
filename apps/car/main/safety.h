/* Motion permission and the drivers-off guarantee.
 * The run_enable expiry timer fires from the esp_timer ISR and drives nSLEEP low without any task. */
#ifndef CAR_SAFETY_H
#define CAR_SAFETY_H
#include <stdbool.h>
#include <stdint.h>

/* Latched faults: nSLEEP low and the car disarmed; the next arm clears them.
 * FAULT_ESTOP: a COMMAND STOP (emergency stop) was received over the mesh. */
typedef enum {
    FAULT_NONE = 0, FAULT_STALL = 1, FAULT_ENCODER = 2, FAULT_MANUAL = 4, FAULT_DRIVER = 8, FAULT_ESTOP = 16
} car_fault_t;

/* G15 stop trace: the first run_enable expiry after the latest grant, and nothing after it until the next grant. */
typedef struct {
    int64_t t_expiry_us;     /* scheduled (or forced) expiry instant */
    int64_t t_nsleep_low_us; /* nSLEEP driven low */
    int64_t t_halt_us;       /* wheels measured stationary (set by control task) */
    bool pending;            /* run_enable was granted: its expiry is being (or has been) measured */
    bool nsleep_done;
    bool halt_done;
} car_stop_trace_t;

void safety_init(void); /* creates the timer; drivers stay off */
/* Feed run_enable: wire_age_ms and u_ms per IF-COORDINATION 4.13. Returns false if already too old. */
bool safety_feed_run_enable(uint32_t t_ctl_ms, uint32_t wire_age_ms, uint32_t u_ms);
void safety_expire_now(void);          /* run_enable lost now; traced only if it was granted and not yet expired */
bool safety_run_enable_valid(void);
/* Enable the drivers only if run_enable is valid and no fault is latched. */
bool safety_try_enable_drivers(void);
void safety_disable_drivers(void);     /* task context: nSLEEP low then PWM inputs low */
void safety_fault(car_fault_t f);     /* latch f and drop nSLEEP */
uint32_t safety_faults(void);
void safety_clear_faults(void);
/* nFAULT of both DRV8833 (open drain, low = over-current or over-temperature). A falling edge while nSLEEP is
 * high drops nSLEEP from the GPIO ISR and latches FAULT_DRIVER, with no task involved. */
void safety_nfault_init(void);
bool safety_nfault_low(void);         /* pin level now */
uint32_t safety_nfault_events(void);  /* faults latched by the ISR since boot */
void safety_trace_get(car_stop_trace_t *out);
void safety_trace_halt(int64_t t_us); /* control task: wheels stationary after the expiry */
#endif
