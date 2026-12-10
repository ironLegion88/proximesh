/* node_estop: debounce, one firing per press, the STOP burst and its payload. */
#include <stdio.h>
#include <string.h>

#include "node_estop.h"
#include "pm_wire.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

static node_estop_t e;

/* Holds the raw level from t0 to t1 (exclusive), sampling every 2 ms like the main loop.
 * Returns the number of firings. */
static int hold(bool pressed, uint32_t t0, uint32_t t1) {
    int n = 0;
    for (uint32_t t = t0; t != t1; t += 2) n += node_estop_button(&e, pressed, t);
    return n;
}

/* Drains the copies due at t into ids[]; returns how many. */
static int drain(uint32_t t, uint16_t *ids, uint8_t *copies, int max) {
    int n = 0;
    uint16_t id;
    uint8_t c;
    while (n < max && node_estop_due(&e, t, &id, &c)) {
        ids[n] = id;
        copies[n] = c;
        n++;
    }
    return n;
}

static void test_debounce(void) {
    node_estop_init(&e, true, false, 0x100, 1000);
    CHECK(hold(false, 1000, 1100) == 0);
    /* bounces shorter than the debounce time never fire */
    for (uint32_t t = 1100; t < 1300; t += 20) {
        CHECK(hold(true, t, t + 10) == 0);
        CHECK(hold(false, t + 10, t + 20) == 0);
    }
    /* a clean press fires once, NODE_ESTOP_DEBOUNCE_MS after it starts */
    CHECK(hold(true, 1300, 1300 + NODE_ESTOP_DEBOUNCE_MS) == 0);
    CHECK(node_estop_button(&e, true, 1300 + NODE_ESTOP_DEBOUNCE_MS));
    CHECK(e.n_fired == 1);
    /* holding it does not fire again, nor does bouncing while held */
    CHECK(hold(true, 1332, 4000) == 0);
    CHECK(hold(false, 4000, 4010) == 0);
    CHECK(hold(true, 4010, 6000) == 0);
    /* release, then press: fires again */
    CHECK(hold(false, 6000, 6100) == 0);
    CHECK(hold(true, 6100, 6200) == 1);
    CHECK(e.n_fired == 2);
}

static void test_held_at_start_and_off(void) {
    /* pressed at start: fires only after a release */
    node_estop_init(&e, true, true, 1, 0);
    CHECK(hold(true, 0, 3000) == 0);
    CHECK(hold(false, 3000, 3100) == 0);
    CHECK(hold(true, 3100, 3200) == 1);
    /* off: presses never fire, and fire() refuses */
    node_estop_init(&e, false, false, 1, 0);
    CHECK(hold(true, 0, 200) == 0);
    CHECK(hold(false, 200, 400) == 0);
    CHECK(hold(true, 400, 600) == 0);
    CHECK(!node_estop_fire(&e, 600));
    uint16_t id;
    uint8_t c;
    CHECK(!node_estop_due(&e, 600, &id, &c));
    CHECK(e.n_fired == 0);
    /* switched on while held: needs a release first */
    node_estop_enable(&e, true, true, 600);
    CHECK(hold(true, 600, 900) == 0);
    CHECK(hold(false, 900, 1000) == 0);
    CHECK(hold(true, 1000, 1100) == 1);
    /* switched off during a burst: the rest is not sent */
    node_estop_enable(&e, false, false, 1100);
    CHECK(!node_estop_due(&e, 1400, &id, &c));
}

static void test_burst(void) {
    uint16_t ids[8];
    uint8_t cp[8];
    node_estop_init(&e, true, false, 0xFFFF, 0xFFFFFF00u); /* across the id and millisecond wraps */
    uint32_t t0 = 0xFFFFFF80u;
    CHECK(node_estop_fire(&e, t0));
    CHECK(drain(t0, ids, cp, 8) == 1 && ids[0] == 0xFFFF && cp[0] == 1);
    CHECK(drain(t0 + NODE_ESTOP_GAP_MS - 1, ids, cp, 8) == 0);
    CHECK(drain(t0 + NODE_ESTOP_GAP_MS, ids, cp, 8) == 1 && ids[0] == 0xFFFF && cp[0] == 2);
    CHECK(drain(t0 + 2 * NODE_ESTOP_GAP_MS, ids, cp, 8) == 1 && ids[0] == 0xFFFF && cp[0] == 3);
    CHECK(drain(t0 + 10000, ids, cp, 8) == 0);
    /* the next firing has the next id; a late caller gets the overdue copies at once */
    CHECK(node_estop_fire(&e, t0 + 20000));
    CHECK(drain(t0 + 20000 + 2 * NODE_ESTOP_GAP_MS, ids, cp, 8) == 3 && ids[0] == 0 && ids[2] == 0 && cp[2] == 3);
    /* firing during a burst starts a new one with a new id */
    CHECK(node_estop_fire(&e, 50000));
    CHECK(drain(50000, ids, cp, 8) == 1 && ids[0] == 1);
    CHECK(node_estop_fire(&e, 50100));
    CHECK(drain(50100, ids, cp, 8) == 1 && ids[0] == 2 && cp[0] == 1);
    CHECK(drain(50100 + NODE_ESTOP_GAP_MS, ids, cp, 8) == 1 && ids[0] == 2 && cp[0] == 2);
    CHECK(drain(50100 + 2 * NODE_ESTOP_GAP_MS, ids, cp, 8) == 1 && ids[0] == 2 && cp[0] == 3);
    CHECK(drain(60000, ids, cp, 8) == 0);
    /* the burst spans NODE_ESTOP_GAP_MS x (copies - 1) = 300 ms */
    CHECK(NODE_ESTOP_GAP_MS * (NODE_ESTOP_COPIES - 1) == 300);
}

static void test_payload(void) {
    uint8_t p[PM_MAX_PAYLOAD];
    int n = node_estop_payload(0x2A51, p, sizeof p);
    pm_command c;
    CHECK(n == 6);
    CHECK(pm_command_decode(p, (size_t)n, &c) == PM_OK);
    CHECK(c.command_id == 0x2A51 && c.target == 255 && c.opcode == PM_OP_STOP && c.args_len == 1 &&
          c.args[0] == PM_STOP_EMERGENCY_BUTTON);
    static const uint8_t want[] = {0x51, 0x2A, 0xFF, 0x01, 0x01, 0x01}; /* IF-WIRE: command_id LE, target, opcode, len, reason */
    CHECK(!memcmp(p, want, sizeof want));
    CHECK(node_estop_payload(1, p, 5) < 0);
}

int main(void) {
    test_debounce();
    test_held_at_start_and_off();
    test_burst();
    test_payload();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail != 0;
}
