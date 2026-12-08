/* Structure sizes of core/loc, so the ctypes mirror in proximesh_ros/pmloc.py can refuse to run
 * when it no longer matches the C headers. */
#include <stddef.h>

#include "loc.h"

size_t pmloc_sizeof(int which)
{
    switch (which) {
    case 0: return sizeof(loc_range_obs_t);
    case 1: return sizeof(loc_ingest_cfg_t);
    case 2: return sizeof(loc_ingest_t);
    case 3: return sizeof(loc_anchor_t);
    case 4: return sizeof(loc_snapshot_t);
    case 5: return sizeof(loc_solve_cfg_t);
    case 6: return sizeof(loc_fix_t);
    default: return 0;
    }
}
