/* pm_stop: receiver of the COMMAND STOP (IF-WIRE 4.2, 4.6; IF-COORDINATION 4.9 STOP),
 * shared by the zone coordinator and the car. Pure C99, no I/O, no allocation, injected time.
 *
 * Rules:
 *   - A frame counts only if it is a COMMAND that decodes, its opcode is STOP and its target
 *     is PM_CMD_TARGET_ALL (255) or one of the receiver's two IDs. Anything else is ignored.
 *   - The STOP reason is reported as sent. A STOP without an argument, or with a reason this
 *     code does not know, still stops: the reason never decides whether to stop.
 *   - Each command identity (header origin, origin_epoch, command_id) is acted on at most once.
 *     The sender repeats a STOP with the same command_id, and relays may deliver further
 *     copies; those report PM_STOP_REPEAT, also after the receiver has resumed, so a late
 *     copy of an old press never stops the system a second time. Identities are remembered
 *     for PM_STOP_MEMORY_MS, longer than any COMMAND lifetime; when the memory is full the
 *     oldest entry is replaced (a copy of that command would then act again, which only stops).
 */
#ifndef PM_STOP_H
#define PM_STOP_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "pm_wire.h"

#ifdef __cplusplus
extern "C" {
#endif

#define PM_STOP_SEEN 8
#define PM_STOP_MEMORY_MS 10000u

/* pm_stop_rx_frame results */
#define PM_STOP_NONE 0   /* not a STOP for this node (or malformed): ignore */
#define PM_STOP_NEW 1    /* a STOP to act on now */
#define PM_STOP_REPEAT 2 /* a copy of a STOP already acted on */

typedef struct {
    bool used;
    uint8_t origin, epoch;
    uint16_t command_id;
    uint32_t t_ms; /* local time it was first seen */
} pm_stop_seen_t;

typedef struct {
    uint8_t self_id;  /* the receiver's node ID */
    uint8_t alt_id;   /* a second ID it answers to (coordinator: PM_NODE_COORDINATOR), 0 = none */
    pm_stop_seen_t seen[PM_STOP_SEEN];
    uint32_t n_new, n_repeat, n_other; /* counters: acted on, repeats, COMMANDs ignored */
} pm_stop_rx_t;

/* What a STOP carried. */
typedef struct {
    uint8_t origin, epoch; /* header origin and origin_epoch */
    uint16_t command_id;
    uint8_t target;
    uint8_t reason;        /* args[0], 0 when the STOP had no argument */
    uint8_t hop_count;
    uint16_t age_ms;       /* header age at receipt */
} pm_stop_t;

void pm_stop_rx_init(pm_stop_rx_t *s, uint8_t self_id, uint8_t alt_id);
/* A frame pm_net delivered to this node. Returns PM_STOP_NONE, PM_STOP_NEW or PM_STOP_REPEAT;
 * *out is filled for NEW and REPEAT. */
int pm_stop_rx_frame(pm_stop_rx_t *s, uint32_t now_ms, const pm_header *h, const uint8_t *payload,
                     size_t len, pm_stop_t *out);
/* "EMERGENCY_BUTTON", "OPERATOR" or "?" */
const char *pm_stop_reason_name(uint8_t reason);

#ifdef __cplusplus
}
#endif
#endif
