#include <stdio.h>
#include "car_oper.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

static const btn_cfg_t k_btn = {.debounce_ms = 50, .long_ms = 1500};

/* Feeds n samples of one level; returns the events seen as a bit mask (1 << event). */
static unsigned feed(btn_t *b, bool pressed, int n) {
    unsigned ev = 0;
    for (int i = 0; i < n; i++) ev |= 1u << btn_step(b, &k_btn, pressed, 10);
    return ev & ~1u;
}

static void test_short_press_arms_on_release(void) {
    btn_t b; btn_init(&b, false);
    CHECK(feed(&b, true, 30) == 0);           /* 300 ms held: nothing yet */
    CHECK(feed(&b, false, 10) == 1u << BTN_ARM);
    CHECK(feed(&b, false, 100) == 0);         /* once */
}

static void test_bounce_is_ignored(void) {
    btn_t b; btn_init(&b, false);
    /* contact bounce: shorter than the debounce time, no press registered */
    unsigned ev = 0;
    for (int k = 0; k < 10; k++) { ev |= feed(&b, true, 2); ev |= feed(&b, false, 2); }
    ev |= feed(&b, false, 20);
    CHECK(ev == 0 && !b.pressed);
    /* a bouncy but real press: one arm */
    ev = feed(&b, true, 1) | feed(&b, false, 1) | feed(&b, true, 20);
    ev |= feed(&b, false, 1) | feed(&b, true, 1) | feed(&b, false, 20);
    CHECK(ev == 1u << BTN_ARM);
}

static void test_long_press_disarms_without_arming(void) {
    btn_t b; btn_init(&b, false);
    unsigned ev = feed(&b, true, 140);
    CHECK(ev == 0);
    ev = feed(&b, true, 20);                  /* crosses 1.5 s while held */
    CHECK(ev == 1u << BTN_DISARM);
    ev = feed(&b, true, 500) | feed(&b, false, 20);
    CHECK(ev == 0);                           /* no arm on release, no second disarm */
}

static void test_held_at_start_never_arms(void) {
    btn_t b; btn_init(&b, true);              /* stuck or held through a reset */
    CHECK(feed(&b, true, 500) == 0);
    CHECK(feed(&b, false, 20) == 0);
    /* the next real press works */
    CHECK((feed(&b, true, 20) | feed(&b, false, 20)) == 1u << BTN_ARM);
}

static void test_led(void) {
    CHECK(led_mode(false, 0, ARM_OK) == LED_READY);
    CHECK(led_mode(false, 0, ARM_RAIL_OFF) == LED_BLOCKED);
    CHECK(led_mode(true, 0, ARM_OK) == LED_ARMED);
    CHECK(led_mode(false, 1, ARM_OK) == LED_FAULT);
    CHECK(led_mode(true, 8, ARM_VBAT_LOW) == LED_FAULT);
    /* duty of each pattern over a 2 s window */
    led_mode_t m[4] = {LED_READY, LED_BLOCKED, LED_ARMED, LED_FAULT};
    int want_on_ms[4] = {100, 1000, 2000, 1000};
    for (int k = 0; k < 4; k++) {
        int on = 0;
        for (uint32_t t = 0; t < 2000; t++) on += led_on(m[k], 4000u + t);
        CHECK(on == want_on_ms[k]);
    }
    /* the fault blink is fast: it changes within 100 ms */
    CHECK(led_on(LED_FAULT, 0) && !led_on(LED_FAULT, 100));
}

int main(void) {
    test_short_press_arms_on_release(); test_bounce_is_ignored(); test_long_press_disarms_without_arming();
    test_held_at_start_never_arms(); test_led();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail ? 1 : 0;
}
