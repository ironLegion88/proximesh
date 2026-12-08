#include <stdio.h>
#include <string.h>
#include "car_oper.h"
#include "car_power.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

static int near(uint32_t a, uint32_t b, uint32_t tol) { return a > b ? a - b <= tol : b - a <= tol; }

static void test_divider(void) {
    divider_t vb = {.r_top_ohm = 47000, .r_bot_ohm = 10000, .trim = 1.0f};
    /* 3S full 12.6 V gives 2.211 V at the pin; 9.9 V gives 1.737 V */
    CHECK(near(divider_source_mv(&vb, 2211), 12603, 2));
    CHECK(near(divider_source_mv(&vb, 1737), 9901, 2));
    CHECK(divider_source_mv(&vb, 0) == 0);
    vb.trim = 1.02f;
    CHECK(near(divider_source_mv(&vb, 1737), 10099, 2));
    divider_t kill = {.r_top_ohm = 33000, .r_bot_ohm = 10000, .trim = 1.0f};
    /* 10 V motor rail gives 2.326 V at the pin */
    CHECK(near(divider_source_mv(&kill, 2326), 10002, 2));
    divider_t bad = {.r_top_ohm = 47000, .r_bot_ohm = 0, .trim = 1.0f};
    CHECK(divider_source_mv(&bad, 1000) == 0);
}

static void test_rail(void) {
    rail_cfg_t c = {.on_mv = 6000, .off_mv = 4000};
    CHECK(!rail_on_step(false, &c, 0));
    CHECK(!rail_on_step(false, &c, 5000));   /* between: stays off */
    CHECK(rail_on_step(false, &c, 9800));
    CHECK(rail_on_step(true, &c, 5000));     /* between: stays on */
    CHECK(!rail_on_step(true, &c, 3999));
    CHECK(rail_on_step(true, &c, 6001));
}

static void test_vbat(void) {
    vbat_cfg_t c = {.low_mv = 9900, .hyst_mv = 300, .hold_ms = 500};
    vbat_t b;
    /* first sample decides at once */
    vbat_init(&b); CHECK(vbat_step(&b, &c, 9800, 50));
    vbat_init(&b); CHECK(!vbat_step(&b, &c, 11500, 50));
    /* a dip shorter than the hold time (motor start) does not trip */
    for (int i = 0; i < 9; i++) CHECK(!vbat_step(&b, &c, 9500, 50));
    CHECK(!vbat_step(&b, &c, 11000, 50));
    CHECK(b.below_ms == 0);
    /* a lasting low does */
    bool low = false;
    for (int i = 0; i < 10; i++) low = vbat_step(&b, &c, 9850, 50);
    CHECK(low);
    /* hysteresis: back above 9.9 V is not enough, above 10.2 V is */
    CHECK(vbat_step(&b, &c, 10000, 50));
    CHECK(vbat_step(&b, &c, 10200, 50));
    CHECK(!vbat_step(&b, &c, 10201, 50));
    /* exactly at the threshold is not below it */
    for (int i = 0; i < 20; i++) low = vbat_step(&b, &c, 9900, 50);
    CHECK(!low);
}

static void test_arm_gate(void) {
    arm_in_t ok = {.power_checked = true, .sense_ok = true, .rail_on = true, .vbat_low = false, .nfault_low = false};
    arm_in_t i = ok;
    CHECK(arm_check(&i) == ARM_OK);
    i.rail_on = false; CHECK(arm_check(&i) == ARM_RAIL_OFF);
    i = ok; i.vbat_low = true; CHECK(arm_check(&i) == ARM_VBAT_LOW);
    i = ok; i.nfault_low = true; CHECK(arm_check(&i) == ARM_DRIVER_FAULT);
    i = ok; i.sense_ok = false; CHECK(arm_check(&i) == ARM_SENSE_FAILED);
    /* rail off is reported before a low nFAULT: an unpowered driver says nothing about faults */
    i = ok; i.rail_on = false; i.nfault_low = true; CHECK(arm_check(&i) == ARM_RAIL_OFF);
    i = ok; i.rail_on = false; i.vbat_low = true; CHECK(arm_check(&i) == ARM_RAIL_OFF);
    /* no-wheels image: rail and battery not checked, nFAULT still is */
    arm_in_t nw = {.power_checked = false, .sense_ok = false, .rail_on = false, .vbat_low = true, .nfault_low = false};
    CHECK(arm_check(&nw) == ARM_OK);
    nw.nfault_low = true; CHECK(arm_check(&nw) == ARM_DRIVER_FAULT);
    for (int b = ARM_OK; b <= ARM_DRIVER_FAULT; b++) CHECK(strcmp(arm_block_text((arm_block_t)b), "?") != 0);
}

int main(void) {
    test_divider(); test_rail(); test_vbat(); test_arm_gate();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail ? 1 : 0;
}
