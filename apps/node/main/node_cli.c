/* USB CLI: configuration (stored in NVS, applied at the next boot) and mesh diagnostics. */
#include "node_cli.h"

#include <stdlib.h>
#include <string.h>

#include "esp_system.h"
#include "esp_timer.h"
#include "estop.h"
#include "host_link.h"
#include "pm_espnow.h"

static node_cli_ctx s_ctx;

void node_cli_init(const node_cli_ctx *ctx) { s_ctx = *ctx; }

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

/* The list in effect, in the text form stored in NVS ("all" when empty). */
static void links_text(char *out, size_t cap) {
    uint8_t ids[PM_NET_MAX_LINKS];
    size_t k = pm_net_get_links(s_ctx.net, ids, PM_NET_MAX_LINKS);
    if (pm_net_links_format(ids, k, out, cap) < 0) snprintf(out, cap, "?");
}

void node_cli_apply_stored_links(void) {
    char text[PM_ESPNOW_LINKS_MAX];
    uint8_t ids[PM_NET_MAX_LINKS];
    pm_espnow_nvs_get_links(text, sizeof text);
    int k = pm_net_links_parse(text, ids, PM_NET_MAX_LINKS);
    if (k < 0 || pm_net_set_links(s_ctx.net, ids, (size_t)k) != 0)
        hl_print("warning: stored links '%s' invalid, accepting all transmitters", text);
}

/* links [list|all]: show, or set, save and apply at once. */
static void links_cmd(const char *arg) {
    char text[PM_NET_LINKS_TEXT_MAX];
    uint8_t ids[PM_NET_MAX_LINKS];
    if (arg) {
        int k = pm_net_links_parse(arg, ids, PM_NET_MAX_LINKS);
        if (k < 0) { hl_print("error: links all | <node>[,<node>...] with nodes 1-239, at most %d", PM_NET_MAX_LINKS); return; }
        pm_net_set_links(s_ctx.net, ids, (size_t)k);
        pm_net_links_format(ids, (size_t)k, text, sizeof text);
        if (pm_espnow_nvs_set_links(text) != ESP_OK) { hl_print("error: nvs write failed (applied, not saved)"); return; }
    }
    links_text(text, sizeof text);
    hl_print("links=%s (%s)", text, text[0] == 'a' ? "every transmitter accepted" : "only these transmitters accepted");
}

void node_cli_status(void) {
    pm_net_neighbor nb[PM_NET_MAX_NEIGHBORS];
    char list[96] = "";
    size_t n = pm_net_neighbors(s_ctx.net, now_ms(), nb, PM_NET_MAX_NEIGHBORS), off = 0;
    for (size_t i = 0; i < n && off + 6 < sizeof list; i++)
        off += (size_t)snprintf(list + off, sizeof list - off, "%s%u", i ? "," : "", (unsigned)nb[i].node_id);
    const pm_net_stats *st = pm_net_get_stats(s_ctx.net);
    char links[PM_NET_LINKS_TEXT_MAX];
    links_text(links, sizeof links);
    hl_print("status id=%u role=%s ch=%u net=%u epoch=%u up=%lus links=%s nbrs=%u[%s] rx=%lu dup=%lu dlv=%lu fwd=%lu tx=%lu filt=%lu drop=%lu"
             " estop=%s",
             (unsigned)s_ctx.cfg->node_id, node_role_name(s_ctx.cfg->role), (unsigned)pm_espnow_channel(),
             (unsigned)s_ctx.cfg->net_id, (unsigned)s_ctx.cfg->epoch, (unsigned long)(now_ms() / 1000), links, (unsigned)n, list,
             (unsigned long)st->rx_frames, (unsigned long)st->rx_dup, (unsigned long)st->delivered,
             (unsigned long)st->fwd_sent, (unsigned long)st->tx_sent, (unsigned long)st->rx_link_filtered,
             (unsigned long)pm_espnow_rx_dropped(), estop_enabled() ? "on" : "off");
}

static void help(void) {
    hl_print("commands: help | status | neighbors | set node_id <1-239> | set role relay|bridge | set channel <1-13>");
    hl_print("          set net_id <1-255> | reboot | ping <node> | flood [hop_limit]");
    hl_print("          links [all|<node>,<node>,...]  accepted transmitters; saved and applied at once");
    hl_print("          tx <type> <dst> <hex payload>  (bench injection, silent unless it fails)");
    hl_print("          set estop on|off  (BOOT = emergency stop, applies now) | estop | estop fire");
    hl_print("settings are saved in NVS and take effect after 'reboot'; node_id %s",
             s_ctx.cfg->provisioned ? "is provisioned" : "is NOT provisioned (derived from MAC): run 'set node_id'");
}

static int parse_range(const char *s, int lo, int hi) {
    char *end;
    long v = strtol(s, &end, 10);
    return (*s && *end == 0 && v >= lo && v <= hi) ? (int)v : -1;
}

static int hex_nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

/* tx <type> <dst> <hex>: send one message with this node as origin, as if an application on
 * the node had produced it. Bench injection from a host (e.g. POSITION_EST without UWB). The
 * payload is not checked against the codec; receivers decode and validate it. */
static void tx_raw(const char *type_s, const char *dst_s, const char *hex) {
    char *end;
    long type = strtol(type_s, &end, 0); /* decimal or 0x.. */
    int dst = parse_range(dst_s, 1, 255);
    size_t hn = strlen(hex);
    uint8_t pl[PM_MAX_PAYLOAD];
    if (!*type_s || *end || type < 1 || type > 255 || dst < 0 || (dst > 239 && dst < 254)) {
        hl_print("error: tx <type 1-255> <dst 1-239|254|255> <hex payload>");
        return;
    }
    if (hn == 0 || hn % 2 || hn / 2 > sizeof pl) { hl_print("error: payload must be 1-%u bytes of hex", (unsigned)sizeof pl); return; }
    for (size_t i = 0; i < hn / 2; i++) {
        int hi = hex_nibble(hex[2 * i]), lo = hex_nibble(hex[2 * i + 1]);
        if (hi < 0 || lo < 0) { hl_print("error: payload is not hex"); return; }
        pl[i] = (uint8_t)(hi << 4 | lo);
    }
    int r = pm_net_send(s_ctx.net, now_ms(), (uint8_t)type, (uint8_t)dst, pl, hn / 2, NULL);
    if (r < 0) hl_print("error: send failed (%d)", r);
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
            hl_print("  node %u role=0x%02x rssi=%d ewma=%d pdr=%u%% hellos=%lu age=%lums", (unsigned)nb[i].node_id,
                     (unsigned)nb[i].role_bitmap, (int)nb[i].rssi_dbm, (int)nb[i].rssi_ewma_dbm, (unsigned)nb[i].pdr_pct,
                     (unsigned long)nb[i].hello_count, (unsigned long)(now_ms() - nb[i].last_heard_ms));
    } else if (!strcmp(c, "set") && n == 3 && !strcmp(tok[1], "estop")) {
        bool on = !strcmp(tok[2], "on");
        if (!on && strcmp(tok[2], "off")) hl_print("error: estop must be on or off");
        else if (estop_set(on) == 0) hl_print("ok estop=%s (now and after reboot)", on ? "on" : "off");
        else hl_print("error: nvs write failed; estop=%s until reboot", on ? "on" : "off");
    } else if (!strcmp(c, "estop") && n == 1) {
        char es[64];
        estop_describe(es, sizeof es);
        hl_print("estop %s%s", es, estop_enabled() ? " (BOOT or 'estop fire' sends STOP to every node)" : "");
    } else if (!strcmp(c, "estop") && n == 2 && !strcmp(tok[1], "fire")) {
        if (!estop_fire("console")) hl_print("error: estop is off ('set estop on' first)");
    } else if (!strcmp(c, "links") && n <= 2) {
        links_cmd(n == 2 ? tok[1] : NULL);
    } else if (!strcmp(c, "set") && n == 3) {
        if (!strcmp(tok[1], "links")) links_cmd(tok[2]);
        else if (!strcmp(tok[1], "node_id")) set_u8("node_id", parse_range(tok[2], 1, 239));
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
    } else if (!strcmp(c, "tx") && n == 4) {
        tx_raw(tok[1], tok[2], tok[3]);
    } else if (!strcmp(c, "flood")) {
        int hl = n >= 2 ? parse_range(tok[1], 1, 16) : 4;
        uint8_t pl[2] = { 1, 0 };
        pm_net_opts o = { 0, (uint8_t)(hl < 0 ? 4 : hl), 0 };
        int r = pm_net_send(s_ctx.net, now_ms(), PM_NET_T_PING, PM_NODE_BROADCAST, pl, sizeof pl, &o);
        hl_print(r >= 0 ? "flood sent seq=%d hop_limit=%u" : "error: send failed (%d)", r, (unsigned)o.hop_limit);
    } else hl_print("error: unknown command, try 'help'");
}
