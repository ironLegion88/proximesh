#include <math.h>
#include <stdio.h>
#include "drv8833.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

#define FULL 1024u

static void map(float d, drv8833_decay_t m, uint32_t *a, uint32_t *b) { drv8833_inputs(d, m, FULL, a, b); }

/* Share of the period the bridge drives forward (+) or reverse (-), from the two input compare values,
 * assuming edge-aligned PWM (both inputs rise at the start of the period). */
static float drive_share(uint32_t in1, uint32_t in2) {
    if (in1 > in2) return (float)(in1 - in2) / (float)FULL;
    return -(float)(in2 - in1) / (float)FULL;
}

static void test_zero_coasts(void) {
    uint32_t a = 7, b = 7;
    map(0.0f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == 0 && b == 0);
    map(0.0f, DRV8833_DECAY_FAST, &a, &b); CHECK(a == 0 && b == 0);
    map(0.0009f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == 0 && b == 0);
    map(-0.0009f, DRV8833_DECAY_FAST, &a, &b); CHECK(a == 0 && b == 0);
    map(NAN, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == 0 && b == 0);
    /* a duty that rounds to no drive coasts instead of braking for the whole period */
    drv8833_inputs(0.002f, DRV8833_DECAY_SLOW, 100u, &a, &b); CHECK(a == 0 && b == 0);
}

static void test_slow_decay(void) {
    uint32_t a, b;
    /* forward: IN1 held high, IN2 low for the drive share (high = brake) */
    map(0.25f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == FULL && b == 768);
    map(1.0f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == FULL && b == 0);
    map(1.5f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == FULL && b == 0);
    /* reverse mirrors it */
    map(-0.25f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == 768 && b == FULL);
    map(-2.0f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == 0 && b == FULL);
    /* never 1/0 or 0/1 at partial duty in slow decay: the off part is a brake, not a coast */
    map(0.5f, DRV8833_DECAY_SLOW, &a, &b); CHECK(a == FULL && b == 512);
}

static void test_fast_decay(void) {
    uint32_t a, b;
    map(0.25f, DRV8833_DECAY_FAST, &a, &b); CHECK(a == 256 && b == 0);
    map(1.0f, DRV8833_DECAY_FAST, &a, &b); CHECK(a == FULL && b == 0);
    map(-0.75f, DRV8833_DECAY_FAST, &a, &b); CHECK(a == 0 && b == 768);
}

/* Both modes give the commanded drive share and direction over the whole range. */
static void test_share_and_sign(void) {
    for (int m = 0; m < 2; m++) {
        for (int k = -100; k <= 100; k++) {
            float d = (float)k / 100.0f;
            uint32_t a, b;
            map(d, (drv8833_decay_t)m, &a, &b);
            CHECK(a <= FULL && b <= FULL);
            float s = drive_share(a, b);
            CHECK(fabsf(s - d) <= 0.5f / (float)FULL + 1e-6f);
        }
    }
}

int main(void) {
    test_zero_coasts(); test_slow_decay(); test_fast_decay(); test_share_and_sign();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail ? 1 : 0;
}
