/* run_enable validity on the local clock (IF-COORDINATION 4.13): expiry = receipt + T_ctl - (wire age + u). */
#ifndef RUN_WD_H
#define RUN_WD_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    int64_t expiry_us;  /* local monotonic clock */
    bool armed;         /* true once a usable run_enable was fed */
} run_wd_t;

void run_wd_init(run_wd_t *w);
/* Returns false (and leaves it expired) when age + u >= T_ctl. Never extends past receipt + T_ctl. */
bool run_wd_feed(run_wd_t *w, int64_t now_us, uint32_t t_ctl_ms, uint32_t wire_age_ms, uint32_t u_ms);
void run_wd_expire(run_wd_t *w);
bool run_wd_valid(const run_wd_t *w, int64_t now_us);
#endif
