/* Narrow interface between the car controller and the coordinator client / mesh.
 * Two implementations, chosen at build time: car_link_mesh.c (default) runs pm_net on ESP-NOW
 * and the zone client core/coord/pm_client.h through logic/car_coord; car_link_stub.c
 * (idf.py -DCAR_LINK_STUB=1) is driven from the CLI for bench tests without a coordinator.
 * The control code uses nothing else.
 *
 * An implementation must:
 *  - feed run_enable only from a ZONE_STATUS of the coordinator that is newer than the last one
 *    and has run_enable set: safety_feed_run_enable(CAR_T_CTL_MS, wire age, u) with
 *    u = 10 ms x (hop_count + 1);
 *  - before entry, report lease_valid only when the latest ZONE_STATUS names this car as holder
 *    with the lease_id of the GRANT it holds and the car's own position is fresh;
 *    lease_remaining_ms is the conservative client-side remaining time;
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
/* The state machine committed to the zone (entered CROSSING). */
void car_link_entered(void);
/* The state machine gave up the zone before entry (stopped from APPROACH or WAIT_AT_LINE). */
void car_link_abort(void);
/* Send or retransmit RELEASE until acked (poll reports release_acked). */
void car_link_release(void);
void car_link_report_stopped_in_zone(bool stopped);
void car_link_print(void); /* one status block for the CLI */

#ifdef CAR_LINK_STUB
/* Bench and demo-rehearsal injection through the USB CLI; absent in the real link. */
void car_link_stub_run(uint32_t ttl_ms);          /* feed run_enable as if a heartbeat arrived */
void car_link_stub_coord(bool fresh);
void car_link_stub_lease(uint32_t remaining_ms);  /* 0 clears */
void car_link_stub_ack(bool acked);
#else
/* Mesh settings in NVS, applied after a reset: "node_id" 1..239, "channel" 1..13. Returns 0 or -1. */
int car_link_cfg_set(const char *key, long value);
/* Allowed-link list (accepted transmitters), NVS "links": text "all" or "2,3". NULL shows it.
 * A new list is saved and handed to the mesh task, which applies it within a few ms. Prints the
 * stored list; returns 0, or -1 for a malformed list or a failed save. */
int car_link_links(const char *text);
#endif
#endif
