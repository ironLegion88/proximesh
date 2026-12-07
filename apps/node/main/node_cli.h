#ifndef NODE_CLI_H
#define NODE_CLI_H

#include "node_cfg.h"
#include "pm_net.h"

typedef struct {
    const node_cfg_t *cfg;
    pm_net *net;
} node_cli_ctx;

void node_cli_init(const node_cli_ctx *ctx);
void node_cli_handle(char *line);
/* One-line status (also printed periodically). */
void node_cli_status(void);

#endif
