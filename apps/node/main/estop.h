/* Emergency-stop button of a fixed node: BOOT (GPIO0) sends a COMMAND STOP to every node.
 * Off by default; NVS "estop" (namespace "proximesh") switches it on. Debounce, burst and
 * payload: logic/node_estop.h. Every firing and every copy sent is logged on the host link
 * and on UART0. Called from the main task only. */
#ifndef NODE_ESTOP_IO_H
#define NODE_ESTOP_IO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "pm_net.h"

/* After pm_net_init: configures GPIO0 and takes the NVS setting. */
void estop_init(pm_net *net, bool enabled);
/* Every main-loop pass: samples the button and sends the copies that are due. */
void estop_poll(uint32_t now_ms);
/* Switches the button on or off now and stores the setting. Returns 0, or -1 if it could not
 * be stored (it still applies until the next boot). */
int estop_set(bool on);
bool estop_enabled(void);
/* Sends a STOP exactly as a press does (console `estop fire`). False, nothing sent, while off. */
bool estop_fire(const char *source);
/* "on" / "off" and the number of firings since boot, for status lines. */
void estop_describe(char *buf, size_t cap);

#endif
