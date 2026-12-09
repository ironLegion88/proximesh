#include <math.h>
#include <stdio.h>
#include "wheel_enc.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

static void test_side_speed(void) {
    side_speed_cfg_t c = {.disagree_mps = 0.05f, .disagree_ms = 200};
    side_speed_t s; side_speed_init(&s);
    CHECK(fabsf(side_speed_step(&s, &c, 0.20f, 0.18f, 10) - 0.19f) < 1e-6f);
    CHECK(!s.disagree);
    /* a short disagreement (wheel slip over a tape seam) does not raise the flag */
    for (int i = 0; i < 19; i++) side_speed_step(&s, &c, 0.20f, 0.10f, 10);
    CHECK(!s.disagree && s.events == 0);
    side_speed_step(&s, &c, 0.20f, 0.19f, 10);
    CHECK(s.over_ms == 0);
    /* a lasting one does, once */
    for (int i = 0; i < 20; i++) side_speed_step(&s, &c, 0.20f, 0.0f, 10);
    CHECK(s.disagree && s.events == 1);
    for (int i = 0; i < 50; i++) side_speed_step(&s, &c, 0.20f, 0.0f, 10);
    CHECK(s.disagree && s.events == 1);
    /* the mean is still reported: a dead encoder halves it (the stall check covers that case) */
    CHECK(fabsf(side_speed_step(&s, &c, 0.20f, 0.0f, 10) - 0.10f) < 1e-6f);
    /* opposite directions disagree */
    side_speed_step(&s, &c, 0.10f, 0.10f, 10);
    CHECK(!s.disagree);
    for (int i = 0; i < 20; i++) side_speed_step(&s, &c, 0.10f, -0.10f, 10);
    CHECK(s.disagree && s.events == 2);
}

static const wheel_stall_cfg_t k_stall = {.duty_min = 0.30f, .time_ms = 1000, .min_counts = 16};

static void test_stall_blocked(void) {
    wheel_stall_t w; wheel_stall_init(&w, 500);
    /* commanded, no counts: trips at exactly 1 s */
    bool st = false;
    for (int i = 0; i < 99; i++) st = wheel_stall_step(&w, &k_stall, 0.5f, 500, 10);
    CHECK(!st);
    st = wheel_stall_step(&w, &k_stall, 0.5f, 500, 10);
    CHECK(st);
    /* jitter of a few counts is not movement */
    wheel_stall_init(&w, 0);
    for (int i = 0; i < 100; i++) st = wheel_stall_step(&w, &k_stall, 0.5f, (i & 1) ? 3 : 0, 10);
    CHECK(st);
}

static void test_stall_moving(void) {
    wheel_stall_t w; wheel_stall_init(&w, 0);
    bool st = false;
    int64_t c = 0;
    /* 4 counts per 10 ms forward: moving */
    for (int i = 0; i < 500; i++) { c += 4; st |= wheel_stall_step(&w, &k_stall, 0.5f, c, 10); }
    CHECK(!st);
    /* reverse command, counts going down: moving */
    for (int i = 0; i < 500; i++) { c -= 4; st |= wheel_stall_step(&w, &k_stall, -0.5f, c, 10); }
    CHECK(!st);
}

static void test_stall_wrong_direction(void) {
    /* driven forward, the wheel turns backwards (motor wired the other way round, or inverted encoder) */
    wheel_stall_t w; wheel_stall_init(&w, 0);
    bool st = false;
    int64_t c = 0;
    for (int i = 0; i < 100; i++) { c -= 20; st = wheel_stall_step(&w, &k_stall, 0.5f, c, 10); }
    CHECK(st);
}

static void test_stall_not_commanded(void) {
    wheel_stall_t w; wheel_stall_init(&w, 0);
    bool st = false;
    /* below the duty threshold nothing accumulates */
    for (int i = 0; i < 500; i++) st |= wheel_stall_step(&w, &k_stall, 0.29f, 0, 10);
    CHECK(!st && w.still_ms == 0);
    /* a break in the command restarts the window */
    for (int i = 0; i < 90; i++) st |= wheel_stall_step(&w, &k_stall, 0.5f, 0, 10);
    wheel_stall_step(&w, &k_stall, 0.0f, 0, 10);
    for (int i = 0; i < 90; i++) st |= wheel_stall_step(&w, &k_stall, 0.5f, 0, 10);
    CHECK(!st);
    /* coasting counts before the command do not count as movement afterwards */
    wheel_stall_init(&w, 0);
    wheel_stall_step(&w, &k_stall, 0.0f, 1000, 10);
    for (int i = 0; i < 100; i++) st = wheel_stall_step(&w, &k_stall, 0.5f, 1000, 10);
    CHECK(st);
}

static void test_underspeed(void) {
    underspeed_cfg_t c = {.frac = 0.2f, .min_target_mps = 0.05f, .time_ms = 1000};
    uint32_t t = 0;
    bool st = false;
    for (int i = 0; i < 99; i++) st = underspeed_step(&t, &c, 0.20f, 0.03f, 10);
    CHECK(!st);
    CHECK(underspeed_step(&t, &c, 0.20f, 0.03f, 10));
    /* reaching speed resets it */
    t = 0;
    for (int i = 0; i < 80; i++) underspeed_step(&t, &c, 0.20f, 0.0f, 10);
    underspeed_step(&t, &c, 0.20f, 0.05f, 10);
    CHECK(t == 0);
    /* moving fast the wrong way is under speed in the target direction */
    t = 0;
    for (int i = 0; i < 100; i++) st = underspeed_step(&t, &c, 0.20f, -0.20f, 10);
    CHECK(st);
    /* reverse target */
    t = 0; st = false;
    for (int i = 0; i < 200; i++) st |= underspeed_step(&t, &c, -0.20f, -0.15f, 10);
    CHECK(!st);
    /* small targets are not checked */
    t = 0; st = false;
    for (int i = 0; i < 200; i++) st |= underspeed_step(&t, &c, 0.04f, 0.0f, 10);
    CHECK(!st && t == 0);
}

int main(void) {
    test_side_speed(); test_stall_blocked(); test_stall_moving(); test_stall_wrong_direction();
    test_stall_not_commanded(); test_underspeed();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail ? 1 : 0;
}
