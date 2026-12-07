#include "host_link.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "driver/usb_serial_jtag.h"
#include "pm_wire.h"

#define LINE_MAX_LEN 480 /* fits "tx <type> <dst> <hex>" with the largest mesh payload */
#define RX_BUF 1100 /* a COBS frame carrying the largest serial payload plus overhead */

static int s_binary;
static uint32_t s_dropped;
static uint8_t s_rx[RX_BUF];
static size_t s_rxn;
static int s_overflow;

void hl_init(int binary_mode) {
    usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    cfg.tx_buffer_size = 4096;
    cfg.rx_buffer_size = 1024;
    usb_serial_jtag_driver_install(&cfg);
    s_binary = binary_mode;
}

int hl_binary(void) { return s_binary; }
uint32_t hl_tx_dropped(void) { return s_dropped; }

static void write_all(const uint8_t *p, size_t n) {
    if (usb_serial_jtag_write_bytes(p, n, 0) != (int)n) s_dropped++; /* no host or buffer full: drop */
}

void hl_write_raw(const uint8_t *p, size_t n) { write_all(p, n); }

void hl_send_record(uint8_t link_type, const uint8_t *payload, size_t n) {
    uint8_t out[PM_SERIAL_WIRE_MAX(PM_SERIAL_MAX_PAYLOAD)];
    if (n > PM_SERIAL_MAX_PAYLOAD) return;
    int l = pm_serial_encode(link_type, 0, payload, n, out, sizeof out);
    if (l > 0) write_all(out, (size_t)l);
}

void hl_print(const char *fmt, ...) {
    char buf[200];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof buf - 2, fmt, ap);
    va_end(ap);
    if (n <= 0) return;
    if (n > (int)sizeof buf - 3) n = (int)sizeof buf - 3;
    if (s_binary) {
        hl_send_record(PM_LINK_LOG, (const uint8_t *)buf, (size_t)n);
    } else {
        buf[n++] = '\r';
        buf[n++] = '\n';
        write_all((const uint8_t *)buf, (size_t)n);
    }
}

static int printable(const uint8_t *p, size_t n) {
    for (size_t i = 0; i < n; i++) if (p[i] < 0x20 || p[i] > 0x7E) return 0;
    return n > 0;
}

static void handle_text(const uint8_t *p, size_t n, void (*on_line)(char *)) {
    char line[LINE_MAX_LEN + 1];
    if (n > LINE_MAX_LEN) n = LINE_MAX_LEN;
    memcpy(line, p, n);
    line[n] = 0;
    on_line(line);
}

void hl_poll(void (*on_line)(char *line)) {
    uint8_t chunk[64];
    int got;
    while ((got = usb_serial_jtag_read_bytes(chunk, sizeof chunk, 0)) > 0) {
        for (int i = 0; i < got; i++) {
            uint8_t b = chunk[i];
            if (b == 0x00) { /* end of a COBS frame */
                if (!s_overflow && s_rxn > 0) {
                    uint8_t lt, fl, pay[PM_SERIAL_MAX_PAYLOAD];
                    int pn = pm_serial_decode(s_rx, s_rxn, &lt, &fl, pay, sizeof pay);
                    if (pn >= 0 && lt == PM_LINK_HOST_CMD) handle_text(pay, (size_t)pn, on_line);
                }
                s_rxn = 0; s_overflow = 0;
            } else if (b == '\n' || b == '\r') {
                if (s_overflow) { s_rxn = 0; s_overflow = 0; }
                else if (printable(s_rx, s_rxn)) { handle_text(s_rx, s_rxn, on_line); s_rxn = 0; }
                else if (s_rxn == 0) { /* blank line */ }
                else if (s_rxn < RX_BUF) s_rx[s_rxn++] = b; /* binary frame byte that looks like LF */
            } else if (s_rxn < RX_BUF) {
                s_rx[s_rxn++] = b;
            } else {
                s_overflow = 1;
            }
        }
    }
}
