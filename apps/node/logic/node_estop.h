/* Emergency-stop button of a fixed node: debounce and the STOP burst. Pure C99, no I/O,
 * injected time; the firmware (main/estop.c) samples the button and sends the frames.
 *
 * Rules:
 *  - Off unless enabled (NVS "estop", default off). While off nothing fires.
 *  - A press counts once the button has read pressed for NODE_ESTOP_DEBOUNCE_MS without a
 *    break, after a debounced release. It fires at once, on the press: holding the button
 *    longer changes nothing, and the next press needs a release first. A button that reads
 *    pressed at start or when the feature is switched on fires only after a release.
 *  - Each firing is one command: a new command_id, sent NODE_ESTOP_COPIES times
 *    NODE_ESTOP_GAP_MS apart (0, 150, 300 ms) with the same id, so receivers act once.
 *    A firing during a burst starts a new burst with a new id.
 *  - The payload is a COMMAND STOP for every node (target 255) with reason
 *    EMERGENCY_BUTTON; the caller sends it to dst 255 with hop limit NODE_ESTOP_HOP_LIMIT.
 */
#ifndef NODE_ESTOP_H
#define NODE_ESTOP_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define NODE_ESTOP_DEBOUNCE_MS 30u
#define NODE_ESTOP_COPIES 3u
#define NODE_ESTOP_GAP_MS 150u
#define NODE_ESTOP_HOP_LIMIT 6u
#define NODE_ESTOP_LIFETIME_MS 2000u

typedef struct {
    bool enabled;
    bool raw;            /* last sample */
    uint32_t raw_ms;     /* time the raw level last changed */
    bool pressed;        /* debounced level */
    uint16_t next_id;    /* command_id of the next firing */
    uint16_t burst_id;   /* command_id of the burst in progress */
    uint8_t burst_left;  /* copies still to send */
    uint8_t burst_sent;  /* copies sent so far */
    uint32_t burst_due;  /* time the next copy is due */
    uint32_t n_fired;
} node_estop_t;

/* first_id: command_id of the first firing (any value; ids then count up). */
void node_estop_init(node_estop_t *e, bool enabled, bool pressed_now, uint16_t first_id, uint32_t now_ms);
/* Switches the feature on or off now. On: a button already pressed fires only after a release.
 * Off: a burst in progress stops. */
void node_estop_enable(node_estop_t *e, bool on, bool pressed_now, uint32_t now_ms);
/* One button sample (call every few ms). Returns true when a press fires a burst. */
bool node_estop_button(node_estop_t *e, bool pressed_raw, uint32_t now_ms);
/* Fires a burst now (button or console). Returns false, changing nothing, while off. */
bool node_estop_fire(node_estop_t *e, uint32_t now_ms);
/* A copy due now: true with its command_id and copy number (1..NODE_ESTOP_COPIES). Call
 * until it returns false. */
bool node_estop_due(node_estop_t *e, uint32_t now_ms, uint16_t *command_id, uint8_t *copy);
/* The COMMAND STOP payload for command_id. Returns its length or a negative pm_wire error. */
int node_estop_payload(uint16_t command_id, uint8_t *buf, size_t cap);

#endif
