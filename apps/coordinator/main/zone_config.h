/* Zone registration for the embedded coordinator: node IDs, zone geometry and the
 * registered mobiles. Values marked PLACEHOLDER must be replaced from the lane survey
 * and the board-to-role binding before a supervised run. The coordinator checks this
 * configuration at boot (pm_zone_config_check) and refuses to start on any failure.
 *
 * Contract with the other lanes:
 *  - A mobile's ID is its mesh node ID: the origin of its REQUEST / RENEW / RELEASE
 *    frames, the `vehicle` field of its REQUEST and the `target` of its POSITION_EST
 *    records. For the car this is the car controller's node ID.
 *  - POSITION_EST records count only if their frame_id equals ZC_REG_VERSION;
 *    any other frame_id is treated as unknown occupancy (inside).
 *  - ROUTE_1D positions are along-route s of the car's antenna, in mm, in the same
 *    route frame as the car's stop and exit lines (both apps take the lines from
 *    apps/common/demo_registration.h).
 */
#ifndef ZONE_CONFIG_H
#define ZONE_CONFIG_H

#include "demo_registration.h"
#include "pm_zone.h"

/* Node IDs, zone ID, registration version and route lines: apps/common/demo_registration.h. */
#define ZC_COORD_NODE_ID DEMO_COORD_NODE_ID
#define ZC_FW_VERSION 0x0100u /* 1.0 */

/* Registered mobiles. */
#define ZC_CAR_ID DEMO_CAR_ID
#define ZC_UGV_ID DEMO_UGV_ID

/* 0: register only the car (car-only rehearsal without UGV position estimates).
 * Every registered mobile must be confirmed outside before anyone else is granted,
 * so registering a mobile that has no position source blocks the zone. */
#ifndef ZC_REGISTER_UGV
#define ZC_REGISTER_UGV 1
#endif

#define ZC_ZONE_ID DEMO_ZONE_ID
#define ZC_REG_VERSION DEMO_REG_VERSION

/* OPERATOR_CLEAR: BOOT button (GPIO0, active low) held this long. */
#define ZC_CLEAR_GPIO 0
#define ZC_CLEAR_HOLD_MS 2000u

static inline void zone_config_load(pm_zone_timing_t *t, pm_zone_geom_t *g) {
    pm_zone_timing_default(t); /* IF-COORDINATION 4.13 defaults */

    static const pm_mobile_cfg_t car = {
        .id = ZC_CAR_ID, .kind = PM_MOB_ROUTE_1D,
        .l_front_mm = 120, .l_rear_mm = 80, .half_width_mm = 60, /* PLACEHOLDER: measure (VEH-01) */
        .v_max_mm_s = 300,
        .sigma_valid_mm = 100, .sigma_degraded_mm = 150,
    };
    static const pm_mobile_cfg_t ugv = {
        .id = ZC_UGV_ID, .kind = PM_MOB_PLANAR,
        .l_front_mm = 250, .l_rear_mm = 250, .half_width_mm = 200, /* PLACEHOLDER: measure */
        .v_max_mm_s = 500,
        .sigma_valid_mm = 150, .sigma_degraded_mm = 300,
    };

    *g = (pm_zone_geom_t){
        .zone_id = ZC_ZONE_ID,
        .reg_version = ZC_REG_VERSION,
        /* Car route, along-route s (mm), shared with the car. The stop line must be more
         * than l_front + delta_max (here 120 + 568 mm) before the entry line (X-02 check). */
        .s_stop_mm = DEMO_ROUTE_STOP_MM, .s_entry_mm = DEMO_ROUTE_ENTRY_MM, .s_exit_mm = DEMO_ROUTE_EXIT_MM,
        /* Zone rectangle in the arena frame for planar mobiles (mm). PLACEHOLDER: survey. */
        .x_min_mm = 2600, .x_max_mm = 3400, .y_min_mm = 1100, .y_max_mm = 1900,
        .k_x100 = 245, /* k = 2.45 */
        .margin_mm = 50,
        .n_mobiles = ZC_REGISTER_UGV ? 2 : 1,
    };
    g->mobile[0] = car;
    g->mobile[1] = ugv;
}

#endif
