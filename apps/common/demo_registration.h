/* Demonstration registration shared by the coordinator, the car and the UGV link:
 * mesh node IDs, the zone and the car route lines. Every app that takes part in the
 * zone protocol includes this header instead of repeating the values.
 *
 * Values marked PLACEHOLDER come from the role binding and the lane survey and must
 * be replaced before a supervised run. Plain C99 macros only: no types, no code.
 */
#ifndef DEMO_REGISTRATION_H
#define DEMO_REGISTRATION_H

/* Mesh node IDs (1..239). A mobile's ID is the origin of its zone messages, the
 * `vehicle` of its REQUEST and the `target` of its POSITION_EST records. */
#define DEMO_COORD_NODE_ID 7u /* zone coordinator host. PLACEHOLDER (G07) */
#define DEMO_CAR_ID 6u        /* car controller, default node_id of apps/car. PLACEHOLDER (G06) */
#define DEMO_UGV_ID 30u       /* UGV mesh leaf. PLACEHOLDER */

#define DEMO_ZONE_ID 1u
/* Registration version: POSITION_EST records count only with frame_id equal to it. */
#define DEMO_REG_VERSION 1u

/* Car route lines, along-route s of the car antenna in mm (ROUTE_1D frame).
 * PLACEHOLDER: lane survey. The car stops at the stop line without a lease and
 * releases the lease once past the exit line. The coordinator requires
 * s_entry - s_stop > l_front + delta_max (pm_zone_config_check). */
#define DEMO_ROUTE_STOP_MM 2400
#define DEMO_ROUTE_ENTRY_MM 3200
#define DEMO_ROUTE_EXIT_MM 4000

#endif
