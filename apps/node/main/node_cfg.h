/* Node configuration persisted in NVS (namespace "proximesh"). */
#ifndef NODE_CFG_H
#define NODE_CFG_H

#include <stdint.h>

#include "esp_err.h"

#define NODE_FW_VERSION_STR "0.2.0"
#define NODE_FW_VERSION 0x0002u /* major<<8 | minor */

typedef enum { NODE_ROLE_RELAY = 0, NODE_ROLE_BRIDGE = 1 } node_role_t;

typedef struct {
    uint8_t node_id;  /* NVS "node_id", 1..239; unset: derived from the MAC */
    uint8_t role;     /* NVS "role": 0 relay, 1 bridge */
    uint8_t channel;  /* NVS "channel", 1..13, default 1 (owned by pm_espnow) */
    uint8_t net_id;   /* NVS "net_id", default 1 */
    uint8_t epoch;    /* NVS "epoch", incremented at every boot */
    uint8_t provisioned; /* 0 if node_id came from the MAC */
    uint8_t estop;    /* NVS "estop": 1 = BOOT is an emergency-stop button (estop.h), default 0 */
} node_cfg_t;

/* Loads the configuration and bumps the boot epoch. NVS must be initialised. */
void node_cfg_load(node_cfg_t *c);
esp_err_t node_cfg_set_u8(const char *key, uint8_t value);
const char *node_role_name(uint8_t role);

#endif
