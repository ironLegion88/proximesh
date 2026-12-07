/* Fixed-route car client state machine (IF-COORDINATION 4.11). Pure C99, no I/O, no clock reads. */
#ifndef CAR_SM_H
#define CAR_SM_H
#include <stdbool.h>
#include <stdint.h>

typedef enum {
    CAR_STOPPED = 0,
    CAR_CRUISE,
    CAR_APPROACH,
    CAR_WAIT_AT_LINE,
    CAR_CROSSING,
    CAR_EXITED,
    CAR_STOPPED_IN_ZONE
} car_state_t;

typedef struct {
    float request_point_m;   /* send REQUEST once progress reaches this */
    float stop_line_m;       /* entry line of the shared zone */
    float brake_margin_m;    /* start the stop this far before the line when there is no usable lease */
    float exit_line_m;       /* zone is left beyond this */
    float route_end_m;       /* drive disabled at the end of the taped route */
    float v_cruise_mps;
    float v_approach_mps;    /* creep speed between the request point and the line */
    float v_cross_mps;
    uint32_t t_cross_max_ms; /* worst-case time to cross the zone */
    uint32_t entry_margin_ms;/* entry rule: remaining >= t_cross_max + margin (1 s) */
    uint32_t t_retry_ms;     /* re-REQUEST period while waiting */
} car_cfg_t;

typedef struct {
    uint32_t now_ms;
    bool armed;                /* operator arm (ED-34); cleared on reset */
    bool fault;                /* any latched local fault */
    bool stop_cmd;             /* explicit STOP */
    bool run_enable;           /* run_enable fresh (not expired on the local clock) */
    bool progress_known;       /* route progress usable */
    float s_m;
    bool coord_fresh;          /* ZONE_STATUS heartbeat fresh (T_cl) */
    bool lease_valid;          /* ZONE_STATUS names this car as holder with our lease_id, lease not expired */
    uint32_t lease_remaining_ms;
    bool release_acked;
} car_in_t;

typedef struct {
    bool drive_allowed;        /* false: drivers must be disabled */
    float speed_target_mps;
    bool send_request;         /* pulse: (re)send REQUEST, or evacuation REQUEST with held_lease when stopped in zone */
    bool send_release;         /* level: retransmit RELEASE until release_acked */
    bool in_zone_stopped;      /* report STOPPED_IN_ZONE */
} car_out_t;

typedef struct {
    car_state_t state;
    bool passed_zone;
    bool req_sent;
    uint32_t last_req_ms;
} car_sm_t;

void car_sm_init(car_sm_t *sm);
void car_sm_step(car_sm_t *sm, const car_cfg_t *cfg, const car_in_t *in, car_out_t *out);
const char *car_state_name(car_state_t s);
/* Entry rule: valid lease, remaining >= T_cross_max + margin, fresh coordinator. */
bool car_entry_ok(const car_cfg_t *cfg, const car_in_t *in);

#endif
