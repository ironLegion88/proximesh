/* bu03_uart2: the same contract cases as host/uwb/tests/test_parsers.py (synthetic frames, plus the
 * captured frames of Bu03Captured). */
#include <stdio.h>
#include <string.h>

#include "bu03_uart2.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); } } while (0)

static void make_frame(uint8_t *f, const uint32_t *slots, int n, uint8_t length_byte, uint8_t version, int bad_sum) {
    memset(f, 0, BU03_FRAME_LEN);
    f[0] = 0xAA; f[1] = length_byte; f[2] = version;
    for (int i = 0; i < n; i++)
        for (int b = 0; b < 4; b++) f[3 + 4 * i + b] = (uint8_t)(slots[i] >> (8 * b));
    f[36] = 0x55;
    f[35] = (uint8_t)(bu03_checksum(f) + (bad_sum ? 1 : 0));
}

static void frame1(uint8_t *f, uint32_t range) { make_frame(f, &range, 1, 0x25, 0x01, 0); }

static uint32_t got[64];
static int n_got;
static void collect(void *ctx, const bu03_frame_t *f) {
    (void)ctx;
    if (n_got < 64) got[n_got++] = f->slot[0];
}

static void test_parse(void) {
    uint8_t f[BU03_FRAME_LEN], g[BU03_FRAME_LEN + 1];
    bu03_frame_t out;
    uint32_t s[8] = {1500, 1490};
    make_frame(f, s, 8, 0x25, 0x01, 0);
    CHECK(bu03_parse_frame(f, sizeof f, &out) && out.slot[0] == 1500 && out.slot[1] == 1490 && out.checksum_ok);
    CHECK(memcmp(out.raw, f, sizeof f) == 0);
    make_frame(f, s, 1, 0x23, 0x01, 0);
    CHECK(bu03_parse_frame(f, sizeof f, &out) && out.length_byte == 0x23);
    make_frame(f, s, 1, 0x24, 0x01, 0);
    CHECK(!bu03_parse_frame(f, sizeof f, &out));
    /* malformed: short, long, wrong start, wrong end, wrong version */
    frame1(f, 1000);
    CHECK(!bu03_parse_frame(f, BU03_FRAME_LEN - 1, &out));
    memcpy(g, f, sizeof f); g[BU03_FRAME_LEN] = 0;
    CHECK(!bu03_parse_frame(g, sizeof g, &out));
    f[0] = 0x00; CHECK(!bu03_parse_frame(f, sizeof f, &out)); f[0] = 0xAA;
    f[36] = 0x54; CHECK(!bu03_parse_frame(f, sizeof f, &out)); f[36] = 0x55;
    make_frame(f, s, 1, 0x25, 0x02, 0);
    CHECK(!bu03_parse_frame(f, sizeof f, &out));
    make_frame(f, s, 1, 0x25, 0x01, 1);
    CHECK(bu03_parse_frame(f, sizeof f, &out) && !out.checksum_ok);
    /* little-endian across all four bytes */
    frame1(f, 0x01020304u);
    CHECK(bu03_parse_frame(f, sizeof f, &out) && out.slot[0] == 0x01020304u);
}

static void test_stream_resync(void) {
    uint8_t st[4 + 37 + 1 + 37 + 37], *p = st;
    memcpy(p, "\x01\x02\xAA\x99", 4); p += 4;
    frame1(p, 1200); p += 37;
    *p++ = 0xAA;
    frame1(p, 1300); p += 37;
    frame1(p, 1400); p += 37;
    bu03_stream_t s;
    bu03_stream_init(&s, false);
    n_got = 0;
    bu03_stream_feed(&s, st, 20, collect, NULL);
    bu03_stream_feed(&s, st + 20, 30, collect, NULL);
    bu03_stream_feed(&s, st + 50, sizeof st - 50, collect, NULL);
    CHECK(n_got == 3 && got[0] == 1200 && got[1] == 1300 && got[2] == 1400);
    CHECK(s.bad_format >= 1 && s.frames == 3);
    /* byte at a time gives the same frames */
    bu03_stream_init(&s, false);
    n_got = 0;
    for (size_t i = 0; i < sizeof st; i++) bu03_stream_feed(&s, st + i, 1, collect, NULL);
    CHECK(n_got == 3 && got[0] == 1200 && got[1] == 1300 && got[2] == 1400);
}

static void test_strict(void) {
    uint8_t st[74];
    uint32_t r = 1000;
    make_frame(st, &r, 1, 0x25, 0x01, 1);
    frame1(st + 37, 1100);
    bu03_stream_t s;
    bu03_stream_init(&s, true);
    n_got = 0;
    CHECK(bu03_stream_feed(&s, st, sizeof st, collect, NULL) == 1);
    CHECK(n_got == 1 && got[0] == 1100 && s.bad_checksum == 1 && s.frames == 1);
    /* non-strict delivers both and still counts the bad checksum */
    bu03_stream_init(&s, false);
    n_got = 0;
    CHECK(bu03_stream_feed(&s, st, sizeof st, collect, NULL) == 2 && s.bad_checksum == 1);
}

static void test_fuzz(void) {
    uint32_t x = 5;
    uint8_t buf[80], f[BU03_FRAME_LEN];
    bu03_stream_t s;
    bu03_stream_init(&s, false);
    n_got = 0;
    for (int i = 0; i < 300; i++) {
        x = x * 1103515245u + 12345u;
        size_t n = 1 + (x >> 16) % 79;
        for (size_t j = 0; j < n; j++) { x = x * 1103515245u + 12345u; buf[j] = (uint8_t)(x >> 16); }
        bu03_stream_feed(&s, buf, n, collect, NULL);
        CHECK(s.n < BU03_FRAME_LEN);
    }
    frame1(f, 4242);
    n_got = 0;
    bu03_stream_feed(&s, f, sizeof f, collect, NULL);
    CHECK(n_got >= 1 && got[n_got - 1] == 4242);
}

/* CAPTURED: five consecutive UART2 frames from a stock anchor (firmware V1.0.0, Rate 1) ranging one
 * tag about 0.9 m away, read by the car Glyph on GPIO44. Same frames as the Python test. */
static const char *const k_captured[] = {
    "aa 25 01 7a 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 4d 55",
    "aa 25 01 8e 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 61 55",
    "aa 25 01 84 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 57 55",
    "aa 25 01 c0 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 93 55",
    "aa 25 01 ac 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 7f 55",
};
static const uint32_t k_captured_mm[] = {890, 910, 900, 960, 940};

static int hex_frame(const char *hex, uint8_t *f) {
    int n = 0;
    unsigned v;
    while (n < BU03_FRAME_LEN && sscanf(hex, "%2x", &v) == 1) {
        f[n++] = (uint8_t)v;
        hex += 2;
        while (*hex == ' ') hex++;
    }
    return n;
}

static void test_captured(void) {
    uint8_t all[5 * BU03_FRAME_LEN];
    bu03_frame_t out;
    for (int i = 0; i < 5; i++) {
        uint8_t *f = all + i * BU03_FRAME_LEN;
        CHECK(hex_frame(k_captured[i], f) == BU03_FRAME_LEN);
        CHECK(bu03_parse_frame(f, BU03_FRAME_LEN, &out) && out.checksum_ok && out.length_byte == 0x25);
        CHECK(out.slot[0] == k_captured_mm[i]);
        int rest_zero = 1;
        for (int k = 1; k < BU03_SLOTS; k++) rest_zero &= out.slot[k] == 0;
        CHECK(rest_zero);
    }
    bu03_stream_t s;
    bu03_stream_init(&s, 1);
    n_got = 0;
    CHECK(bu03_stream_feed(&s, all, sizeof all, collect, NULL) == 5 && s.bad_checksum == 0);
    CHECK(n_got == 5 && got[0] == 890 && got[4] == 940);
}

int main(void) {
    test_parse();
    test_stream_resync();
    test_strict();
    test_fuzz();
    test_captured();
    printf("%d checks, %d failed\n", g_run, g_fail);
    return g_fail ? 1 : 0;
}
