#include "car_link.h"
#include <stdio.h>
#include "car_config.h"
#include "esp_timer.h"
#include "safety.h"

static volatile int64_t s_coord_until_us;
static volatile int64_t s_lease_until_us;
static volatile bool s_acked;
static volatile uint32_t s_req_count, s_rel_count;

void car_link_init(void) {}

void car_link_poll(car_link_status_t *st) {
    int64_t now = esp_timer_get_time();
    st->coord_fresh = now < s_coord_until_us;
    int64_t rem = s_lease_until_us - now;
    st->lease_valid = rem > 0;
    st->lease_remaining_ms = rem > 0 ? (uint32_t)(rem / 1000) : 0;
    st->release_acked = s_acked;
}

void car_link_request(float s_m, bool evacuation) {
    s_req_count++;
    printf("[link-stub] REQUEST%s at s=%.2f m (#%lu)\n", evacuation ? " (evacuation)" : "", (double)s_m, (unsigned long)s_req_count);
}
void car_link_entered(void) { printf("[link-stub] entered\n"); }
void car_link_abort(void) { printf("[link-stub] abort\n"); }
void car_link_release(void) { s_rel_count++; }
void car_link_report_stopped_in_zone(bool stopped) { (void)stopped; }

void car_link_stub_run(uint32_t ttl_ms) {
    /* a heartbeat with age such that T_ctl - age = ttl */
    uint32_t age = ttl_ms >= CAR_T_CTL_MS ? 0 : CAR_T_CTL_MS - ttl_ms;
    safety_feed_run_enable(ttl_ms >= CAR_T_CTL_MS ? ttl_ms : CAR_T_CTL_MS, age, 0);
}
void car_link_stub_coord(bool fresh) { s_coord_until_us = fresh ? esp_timer_get_time() + 600000 : 0; }
void car_link_stub_lease(uint32_t ms) { s_lease_until_us = ms ? esp_timer_get_time() + (int64_t)ms * 1000 : 0; }
void car_link_stub_ack(bool a) { s_acked = a; }
void car_link_print(void) {
    car_link_status_t st; car_link_poll(&st);
    printf("link-stub: coord_fresh=%d lease_valid=%d remaining=%lu ms acked=%d requests=%lu releases=%lu\n",
           st.coord_fresh, st.lease_valid, (unsigned long)st.lease_remaining_ms, st.release_acked,
           (unsigned long)s_req_count, (unsigned long)s_rel_count);
}
