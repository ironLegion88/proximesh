/* Simulator shim for core/coord: structure sizes, so the ctypes mirror in proximesh_sim/core.py
 * refuses to run when it no longer matches the C headers, and read-only views of kernel state
 * for the simulator's monitors and frames. Nothing here feeds back into a kernel. */
#include <stddef.h>

#include "pm_client.h"
#include "pm_coord.h"

size_t pmsim_sizeof(int which)
{
    switch (which) {
    case 0: return sizeof(pm_zone_timing_t);
    case 1: return sizeof(pm_mobile_cfg_t);
    case 2: return sizeof(pm_zone_geom_t);
    case 3: return sizeof(pm_rx_t);
    case 4: return sizeof(pm_pose_sum);
    case 5: return sizeof(pm_est_t);
    case 6: return sizeof(pm_zone_request);
    case 7: return sizeof(pm_zone_grant);
    case 8: return sizeof(pm_zone_wait);
    case 9: return sizeof(pm_zone_renew);
    case 10: return sizeof(pm_zone_release);
    case 11: return sizeof(pm_zone_clearance);
    case 12: return sizeof(pm_zone_status);
    case 13: return sizeof(pm_ack);
    case 14: return sizeof(pm_holder_rec_t);
    case 15: return sizeof(pm_coord_out_t);
    case 16: return sizeof(pm_client_out_t);
    case 17: return sizeof(pm_client_cfg_t);
    case 100: return sizeof(pm_coord_t);
    case 101: return sizeof(pm_client_t);
    case 102: return PM_ZONE_MAX_MOBILES;
    default: return 0;
    }
}

uint8_t pmsim_coord_state(const pm_coord_t *c) { return c->state; }
uint16_t pmsim_coord_epoch(const pm_coord_t *c) { return c->epoch; }
void pmsim_coord_record(const pm_coord_t *c, pm_holder_rec_t *rec) { *rec = c->rec; }
uint32_t pmsim_coord_lease_end(const pm_coord_t *c) { return c->lease_end_ms; }
uint8_t pmsim_coord_intrusion(const pm_coord_t *c) { return c->intrusion ? 1u : 0u; }
uint32_t pmsim_coord_start(const pm_coord_t *c) { return c->start_ms; }
uint32_t pmsim_client_lease_id(const pm_client_t *c) { return c->lease_id; }
uint32_t pmsim_client_violations(const pm_client_t *c) { return c->violations; }
/* Zone state from the latest accepted ZONE_STATUS, 0xFF before the first one. */
uint8_t pmsim_client_zs_state(const pm_client_t *c) { return c->have_status ? c->zs_state : 0xFFu; }
