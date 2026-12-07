/* Host link over the native USB-Serial-JTAG port.
 *
 * Relay role: plain text (CLI and status lines).
 * Bridge role: COBS-framed records (IF-WIRE serial framing): MESH_FRAME for every
 * received mesh frame, HOST_TELEMETRY once a second, LOG for text replies.
 * Input in either role: a text line ending in LF/CR, or a COBS frame of type
 * HOST_CMD whose payload is a text command.
 */
#ifndef HOST_LINK_H
#define HOST_LINK_H

#include <stddef.h>
#include <stdint.h>

void hl_init(int binary_mode);
int hl_binary(void);
void hl_print(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
void hl_send_record(uint8_t link_type, const uint8_t *payload, size_t n); /* binary mode only */
void hl_write_raw(const uint8_t *p, size_t n); /* pre-framed record */
/* Reads pending input; calls on_line for every complete command. */
void hl_poll(void (*on_line)(char *line));
uint32_t hl_tx_dropped(void);

#endif
