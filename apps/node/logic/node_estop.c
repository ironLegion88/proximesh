/* Emergency-stop button of a fixed node. See node_estop.h. */
#include "node_estop.h"

#include <string.h>

#include "pm_wire.h"

static bool time_ge(uint32_t a, uint32_t b) { return (int32_t)(a - b) >= 0; }

void node_estop_init(node_estop_t *e, bool enabled, bool pressed_now, uint16_t first_id, uint32_t now_ms) {
    memset(e, 0, sizeof *e);
    e->next_id = first_id;
    node_estop_enable(e, enabled, pressed_now, now_ms);
}

void node_estop_enable(node_estop_t *e, bool on, bool pressed_now, uint32_t now_ms) {
    e->enabled = on;
    /* Take the level as it is as the debounced state: a held button needs a release first. */
    e->raw = e->pressed = pressed_now;
    e->raw_ms = now_ms;
    if (!on) e->burst_left = 0;
}

bool node_estop_button(node_estop_t *e, bool pressed_raw, uint32_t now_ms) {
    if (pressed_raw != e->raw) {
        e->raw = pressed_raw;
        e->raw_ms = now_ms;
        return false;
    }
    if (pressed_raw == e->pressed || !time_ge(now_ms, e->raw_ms + NODE_ESTOP_DEBOUNCE_MS)) return false;
    e->pressed = pressed_raw;
    return pressed_raw && node_estop_fire(e, now_ms);
}

bool node_estop_fire(node_estop_t *e, uint32_t now_ms) {
    if (!e->enabled) return false;
    e->burst_id = e->next_id++;
    e->burst_left = NODE_ESTOP_COPIES;
    e->burst_sent = 0;
    e->burst_due = now_ms;
    e->n_fired++;
    return true;
}

bool node_estop_due(node_estop_t *e, uint32_t now_ms, uint16_t *command_id, uint8_t *copy) {
    if (!e->burst_left || !time_ge(now_ms, e->burst_due)) return false;
    e->burst_left--;
    e->burst_sent++;
    e->burst_due += NODE_ESTOP_GAP_MS; /* on the schedule, not from a late call */
    *command_id = e->burst_id;
    *copy = e->burst_sent;
    return true;
}

int node_estop_payload(uint16_t command_id, uint8_t *buf, size_t cap) {
    pm_command c;
    memset(&c, 0, sizeof c);
    c.command_id = command_id;
    c.target = PM_CMD_TARGET_ALL;
    c.opcode = PM_OP_STOP;
    c.args_len = 1;
    c.args[0] = PM_STOP_EMERGENCY_BUTTON;
    return pm_command_encode(&c, buf, cap);
}
