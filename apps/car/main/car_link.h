/* Narrow interface between the car controller and the coordinator client / mesh.
 * Integration step (issues #16 and #18): replace car_link_stub.c with an implementation on top of
 * the ESP-NOW mesh and core/coord/pm_client.h. The control code uses nothing else.
 *
 * The real implementation must:
 *  - on each valid ZONE_STATUS (epoch not lower, lifetime not exceeded) call
 *    safety_feed_run_enable(CAR_T_CTL_MS, age_ms, CAR_AGE_UNCERTAINTY_PER_HOP_MS * hop_count) when run_enable is set;
 *  - report lease_valid only when ZONE_STATUS names this car as holder with the lease_id of the GRANT it holds,
 *    and lease_remaining_ms is the conservative client-side remaining time;
 *  - report coord_fresh = a ZONE_STATUS heartbeat newer than T_cl (600 ms).
 */
#ifndef CAR_LINK_H
#define CAR_LINK_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool coord_fresh;
    bool lease_valid;
    uint32_t lease_remaining_ms;
    bool release_acked;
} car_link_status_t;

void car_link_init(void);
void car_link_poll(car_link_status_t *st);
/* Send REQUEST (a new req_id per attempt after WAIT; reuse for retransmission). evacuation: stopped in zone, send held_lease. */
void car_link_request(float s_m, bool evacuation);
/* Send or retransmit RELEASE until acked (poll reports release_acked). */
void car_link_release(void);
void car_link_report_stopped_in_zone(bool stopped);

#ifdef CAR_LINK_STUB
/* Bench and demo-rehearsal injection through the USB CLI; absent in the real link. */
void car_link_stub_run(uint32_t ttl_ms);          /* feed run_enable as if a heartbeat arrived */
void car_link_stub_coord(bool fresh);
void car_link_stub_lease(uint32_t remaining_ms);  /* 0 clears */
void car_link_stub_ack(bool acked);
void car_link_stub_print(void);
#endif
#endif
