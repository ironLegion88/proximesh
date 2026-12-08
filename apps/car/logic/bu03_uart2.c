/* Stock BU03-Kit UART2 frame parser. See bu03_uart2.h. */
#include "bu03_uart2.h"

#include <string.h>

uint8_t bu03_checksum(const uint8_t *f) {
    unsigned sum = 0;
    for (int i = 0; i < 35; i++) sum += f[i];
    return (uint8_t)(sum & 0xFFu);
}

bool bu03_parse_frame(const uint8_t *f, size_t len, bu03_frame_t *out) {
    if (len != BU03_FRAME_LEN) return false;
    if (f[0] != BU03_START || f[36] != BU03_END || f[2] != BU03_VERSION) return false;
    if (f[1] != 0x23u && f[1] != 0x25u) return false;
    out->length_byte = f[1];
    for (int i = 0; i < BU03_SLOTS; i++) {
        const uint8_t *p = f + 3 + 4 * i;
        out->slot[i] = (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
    }
    out->checksum_ok = bu03_checksum(f) == f[35];
    memcpy(out->raw, f, BU03_FRAME_LEN);
    return true;
}

void bu03_stream_init(bu03_stream_t *s, bool strict_checksum) {
    memset(s, 0, sizeof *s);
    s->strict = strict_checksum;
}

/* Drop the buffer up to the next 0xAA after position `from`; counts the dropped bytes. */
static void resync(bu03_stream_t *s, uint8_t from) {
    uint8_t i = from;
    while (i < s->n && s->buf[i] != BU03_START) i++;
    s->skipped_bytes += i;
    memmove(s->buf, s->buf + i, (size_t)(s->n - i));
    s->n = (uint8_t)(s->n - i);
}

unsigned bu03_stream_feed(bu03_stream_t *s, const uint8_t *data, size_t len, bu03_frame_cb cb, void *ctx) {
    unsigned delivered = 0;
    size_t k = 0;
    while (k < len) {
        if (s->n == 0 && data[k] != BU03_START) { /* hunting for a start byte */
            s->skipped_bytes++;
            k++;
            continue;
        }
        size_t take = (size_t)(BU03_FRAME_LEN - s->n);
        if (take > len - k) take = len - k;
        memcpy(s->buf + s->n, data + k, take);
        s->n = (uint8_t)(s->n + take);
        k += take;
        while (s->n == BU03_FRAME_LEN) {
            bu03_frame_t f;
            if (!bu03_parse_frame(s->buf, BU03_FRAME_LEN, &f)) {
                s->bad_format++;
                resync(s, 1); /* the 0xAA was not a frame start: try the next one */
                continue;
            }
            s->n = 0;
            if (!f.checksum_ok) {
                s->bad_checksum++;
                if (s->strict) break;
            }
            s->frames++;
            delivered++;
            if (cb) cb(ctx, &f);
        }
    }
    return delivered;
}
