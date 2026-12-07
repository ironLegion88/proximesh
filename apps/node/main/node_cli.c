/* USB CLI: configuration (stored in NVS, applied at the next boot) and mesh diagnostics. */
#include "node_cli.h"

#include <stdlib.h>
#include <string.h>

#include "esp_system.h"
#include "esp_timer.h"
#include "host_link.h"
#include "pm_espnow.h"

static node_cli_ctx s_ctx;

void node_cli_init(const node_cli_ctx *ctx) { s_ctx = *ctx; }

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

void node_cli_status(void) {
    pm_net_neighbor nb[PM_NET_MAX_NEIGHBORS];
    char list[96] = "";
    size_t n = pm_net_neighbors(s_ctx.net, now_ms(), nb, PM_NET_MAX_NEIGHBORS), off = 0;
    for (size_t i = 0; i < n && off + 6 < sizeof list; i++)
        off += (size_t)snprintf(list + off, sizeof list - off, "%s%u", i ? "," : "", (unsigned)nb[i].node_id);
    const pm_net_stats *st = pm_net_get_stats(s_ctx.net);
    hl_print("status id=%u role=%s ch=%u net=%u epoch=%u up=%lus nbrs=%u[%s] rx=%lu dup=%lu dlv=%lu fwd=%lu tx=%lu drop=%lu",
             (unsigned)s_ctx.cfg->node_id, node_role_name(s_ctx.cfg->role), (unsigned)pm_espnow_channel(),
             (unsigned)s_ctx.cfg->net_id, (unsigned)s_ctx.cfg->epoch, (unsigned long)(now_ms() / 1000), (unsigned)n, list,
             (unsigned long)st->rx_frames, (unsigned long)st->rx_dup, (unsigned long)st->delivered,
             (unsigned long)st->fwd_sent, (unsigned long)st->tx_sent, (unsigned long)pm_espnow_rx_dropped());
}

static void help(void) {
    hl_print("commands: help | status | neighbors | set node_id <1-239> | set role relay|bridge | set channel <1-13>");
    hl_print("          set net_id <1-255> | reboot | ping <node> | flood [hop_limit]");
    hl_print("settings are saved in NVS and take effect after 'reboot'; node_id %s",
             s_ctx.cfg->provisioned ? "is provisioned" : "is NOT provisioned (derived from MAC): run 'set node_id'");
}

static int parse_range(const char *s, int lo, int hi) {
    char *end;
    long v = strtol(s, &end, 10);
    return (*s && *end == 0 && v >= lo && v <= hi) ? (int)v : -1;
}

static void set_u8(const char *key, int v) {
    if (v < 0) { hl_print("error: value out of range"); return; }
    if (strcmp(key, "channel") == 0) {
        hl_print(pm_espnow_nvs_set_channel((uint8_t)v) == ESP_OK ? "ok channel=%d (reboot to apply)" : "error: nvs write failed", v);
    } else {
        hl_print(node_cfg_set_u8(key, (uint8_t)v) == ESP_OK ? "ok %s=%d (reboot to apply)" : "error: nvs write failed", key, v);
    }
}

void node_cli_handle(char *line) {
    char *tok[4] = { 0 };
    int n = 0;
    for (char *p = strtok(line, " \t"); p && n < 4; p = strtok(NULL, " \t")) tok[n++] = p;
    if (n == 0) return;
    const char *c = tok[0];
    if (!strcmp(c, "help") || !strcmp(c, "?")) help();
    else if (!strcmp(c, "status") || !strcmp(c, "show")) node_cli_status();
    else if (!strcmp(c, "reboot")) { hl_print("rebooting"); esp_restart(); }
    else if (!strcmp(c, "neighbors")) {
        pm_net_neighbor nb[PM_NET_MAX_NEIGHBORS];
        size_t k = pm_net_neighbors(s_ctx.net, now_ms(), nb, PM_NET_MAX_NEIGHBORS);
        hl_print("%u neighbours", (unsigned)k);
        for (size_t i = 0; i < k; i++)
            hl_print("  node %u role=0x%02x rssi=%d pdr=%u%% hellos=%lu age=%lums", (unsigned)nb[i].node_id,
                     (unsigned)nb[i].role_bitmap, (int)nb[i].rssi_dbm, (unsigned)nb[i].pdr_pct,
                     (unsigned long)nb[i].hello_count, (unsigned long)(now_ms() - nb[i].last_heard_ms));
    } else if (!strcmp(c, "set") && n == 3) {
        if (!strcmp(tok[1], "node_id")) set_u8("node_id", parse_range(tok[2], 1, 239));
        else if (!strcmp(tok[1], "net_id")) set_u8("net_id", parse_range(tok[2], 1, 255));
        else if (!strcmp(tok[1], "channel")) set_u8("channel", parse_range(tok[2], 1, 13));
        else if (!strcmp(tok[1], "role")) {
            if (!strcmp(tok[2], "relay")) set_u8("role", NODE_ROLE_RELAY);
            else if (!strcmp(tok[2], "bridge")) set_u8("role", NODE_ROLE_BRIDGE);
            else hl_print("error: role must be relay or bridge");
        } else hl_print("error: unknown setting");
    } else if (!strcmp(c, "ping") && n == 2) {
        int dst = parse_range(tok[1], 1, 239);
        uint8_t pl[2] = { 0, 0 };
        uint16_t id;
        pl[0] = (uint8_t)(now_ms() & 0xFF);
        if (dst < 0) hl_print("error: node 1-239");
        else {
            pm_net_opts o = { 0, 6, 5000 };
            int r = pm_net_send_cmd(s_ctx.net, now_ms(), PM_NET_T_PING, (uint8_t)dst, pl, sizeof pl, &o, &id);
            hl_print(r == 0 ? "ping %d sent id=%u" : "error: send failed (%d)", dst, r == 0 ? (unsigned)id : (unsigned)(-r));
        }
    } else if (!strcmp(c, "flood")) {
        int hl = n >= 2 ? parse_range(tok[1], 1, 16) : 4;
        uint8_t pl[2] = { 1, 0 };
        pm_net_opts o = { 0, (uint8_t)(hl < 0 ? 4 : hl), 0 };
        int r = pm_net_send(s_ctx.net, now_ms(), PM_NET_T_PING, PM_NODE_BROADCAST, pl, sizeof pl, &o);
        hl_print(r >= 0 ? "flood sent seq=%d hop_limit=%u" : "error: send failed (%d)", r, (unsigned)o.hop_limit);
    } else hl_print("error: unknown command, try 'help'");
}
