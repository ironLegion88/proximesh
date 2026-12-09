/* Shared operator and bench state between the CLI and the control task. */
#ifndef CAR_CTL_H
#define CAR_CTL_H
#include <stdbool.h>
#include "car_oper.h"

typedef struct {
    volatile bool armed;          /* operator arm; false after every reset (ED-34) */
    volatile bool stop_cmd;
    volatile bool bench;          /* wheels-off-the-ground mode: SM bypassed */
    volatile float bench_mps;     /* PI target in bench mode */
    volatile float bench_duty;    /* open-loop duty in bench mode when bench_open_loop */
    volatile bool bench_open_loop;
    volatile bool bench_run;      /* bench command active */
    volatile bool start_request;  /* AUTO: set progress to the start mark */
} car_ctl_t;

extern car_ctl_t g_ctl;
/* Arms when every arming precondition holds (car_oper.h): clears latched faults and STOP. Otherwise returns the
 * first precondition that failed and changes nothing. CLI `arm` and the ARM button both come here. */
arm_block_t car_arm(void);
/* Disarms and puts the drivers to sleep (nSLEEP low). */
void car_disarm(void);
void cli_start(void);
const char *car_ctl_mode_name(void);
#endif
