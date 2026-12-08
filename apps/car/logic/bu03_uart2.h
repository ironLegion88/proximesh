/* Stock BU03-Kit UART2 binary frame parser, the C twin of host/uwb/bu03.py.
 *
 * Confirmed (legacy firmware, the vendor UART2 frame note and a bench capture, host/uwb/README.md):
 * 115200 8N1; 37-byte frame, byte 0 0xAA, byte 1 length 0x23 or 0x25 (0x25 seen), byte 2 version
 * 0x01, 32 data bytes as eight little-endian uint32 slots, byte 35 checksum (sum of bytes 0..34
 * modulo 256), byte 36 0x55; slot 0 is the range in millimetres, 10 frames per second at Rate 1.
 * UNCONFIRMED: the meaning of slots 1..7 with more than one tag (zero with one tag).
 *
 * Pure C99, no I/O, no allocation. Feed received bytes in any chunking; each complete frame
 * is handed to the callback. A frame with bad framing costs one byte (resync on the next 0xAA).
 */
#ifndef BU03_UART2_H
#define BU03_UART2_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BU03_FRAME_LEN 37
#define BU03_START 0xAAu
#define BU03_END 0x55u
#define BU03_VERSION 0x01u
#define BU03_SLOTS 8

typedef struct {
    uint8_t length_byte;
    bool checksum_ok;
    uint32_t slot[BU03_SLOTS]; /* slot[0] is the range used, in mm */
    uint8_t raw[BU03_FRAME_LEN];
} bu03_frame_t;

typedef void (*bu03_frame_cb)(void *ctx, const bu03_frame_t *f);

typedef struct {
    bool strict;      /* drop frames whose checksum does not match */
    uint8_t buf[BU03_FRAME_LEN];
    uint8_t n;
    uint32_t frames, bad_format, bad_checksum, skipped_bytes;
} bu03_stream_t;

uint8_t bu03_checksum(const uint8_t *frame);
/* Parse exactly one 37-byte frame. Returns false when the framing is wrong. */
bool bu03_parse_frame(const uint8_t *frame, size_t len, bu03_frame_t *out);
void bu03_stream_init(bu03_stream_t *s, bool strict_checksum);
/* Returns the number of frames delivered to cb (cb may be NULL to count only). */
unsigned bu03_stream_feed(bu03_stream_t *s, const uint8_t *data, size_t len, bu03_frame_cb cb, void *ctx);

#endif
