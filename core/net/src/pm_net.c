/* pm_net: portable mesh layer. See include/pm_net.h. */
#include "pm_net.h"

#include <string.h>

#define ORIGIN_EXPIRY_MS 30000u /* IF-WIRE 4.10: unheard origins expire after 30 s */
#define ROUTE_EXPIRY_MS 10000u
#define RETX_GAP_MS 100u /* retransmitted copies closer than this are flood echoes */
#define BACKOFF_MAX_MS 1600u
#define SEQ_STALE 64

static uint32_t elapsed(uint32_t now, uint32_t then) { return (uint32_t)(now - then); }

static uint32_t rnd(pm_net *n) { return n->io.random ? n->io.random(n->io.ctx) : 0u; }

static uint32_t jitter(pm_net *n, uint32_t max_inclusive) {
    return max_inclusive ? rnd(n) % (max_inclusive + 1u) : 0u;
}

void pm_net_cfg_default(pm_net_cfg *c) {
    memset(c, 0, sizeof *c);
    c->net_id = 1;
    c->role_bitmap = PM_NET_ROLE_RELAY;
    c->forward = 1;
    c->battery_pct = 255;
    c->default_hop_limit = 4;
    c->default_lifetime_ms = 2000;
    c->hello_period_ms = 1000;
    c->neighbor_timeout_ms = 3500;
    c->fwd_jitter_ms = 6;
    c->cmd_retry_ms = 150;
}

int pm_net_init(pm_net *n, const pm_net_cfg *cfg, const pm_net_io *io, uint32_t now_ms) {
    if (!n || !cfg || !io || !io->send || cfg->node_id == 0 || cfg->node_id > 239) return PM_NET_E_ARG;
    memset(n, 0, sizeof *n);
    n->cfg = *cfg;
    n->io = *io;
    if (!n->cfg.default_hop_limit) n->cfg.default_hop_limit = 4;
    if (!n->cfg.default_lifetime_ms) n->cfg.default_lifetime_ms = 2000;
    if (!n->cfg.hello_period_ms) n->cfg.hello_period_ms = 1000;
    if (!n->cfg.neighbor_timeout_ms) n->cfg.neighbor_timeout_ms = 3500;
    if (!n->cfg.cmd_retry_ms) n->cfg.cmd_retry_ms = 150;
    n->start_ms = now_ms;
    n->seq = (uint16_t)rnd(n);
    n->next_hello_ms = now_ms + jitter(n, n->cfg.hello_period_ms);
    return 0;
}

void pm_net_set_battery(pm_net *n, uint8_t pct) { n->cfg.battery_pct = pct; }
const pm_net_stats *pm_net_get_stats(const pm_net *n) { return &n->stats; }

/* ---------------------------------------------------------------- dedup */

/* Returns 1 for a new frame, 0 for a duplicate or stale one. Window bit i set
 * means seq (hi - i) was seen. A new epoch resets the window. */
static int dedup_check(pm_net *n, uint8_t origin, uint8_t epoch, uint16_t seq, uint32_t now) {
    pm_net_origin *e = NULL, *free_slot = NULL, *oldest = NULL;
    for (int i = 0; i < PM_NET_MAX_ORIGINS; i++) {
        pm_net_origin *o = &n->origins[i];
        if (o->used && elapsed(now, o->last_ms) > ORIGIN_EXPIRY_MS) o->used = 0;
        if (!o->used) { if (!free_slot) free_slot = o; continue; }
        if (o->origin == origin) e = o;
        if (!oldest || elapsed(now, o->last_ms) > elapsed(now, oldest->last_ms)) oldest = o;
    }
    if (!e) {
        e = free_slot ? free_slot : oldest;
        e->used = 1; e->origin = origin; e->epoch = epoch; e->hi = seq; e->window = 1u; e->last_ms = now;
        return 1;
    }
    e->last_ms = now;
    if (e->epoch != epoch) {
        e->epoch = epoch; e->hi = seq; e->window = 1u;
        return 1;
    }
    int16_t diff = (int16_t)(uint16_t)(seq - e->hi);
    if (diff > 0) {
        e->window = diff >= SEQ_STALE ? 0u : (e->window << diff);
        e->window |= 1u;
        e->hi = seq;
        return 1;
    }
    int back = -(int)diff;
    if (back >= SEQ_STALE) return 0;
    uint64_t bit = (uint64_t)1 << back;
    if (e->window & bit) return 0;
    e->window |= bit;
    return 1;
}

/* A retransmitted copy of a frame already seen: let it through at most once per
 * RETX_GAP_MS so relays can repair a loss downstream without flood echo storms. */
static int retx_fresh(pm_net *n, uint8_t origin, uint8_t epoch, uint16_t seq, uint32_t now) {
    for (int i = 0; i < PM_NET_RETX_CACHE; i++) {
        pm_net_retx *r = &n->retx[i];
        if (r->used && r->origin == origin && r->epoch == epoch && r->seq == seq) {
            if (elapsed(now, r->t_ms) < RETX_GAP_MS) return 0;
            r->t_ms = now;
            return 1;
        }
    }
    pm_net_retx *r = &n->retx[n->retx_next];
    n->retx_next = (uint8_t)((n->retx_next + 1) % PM_NET_RETX_CACHE);
    r->used = 1; r->origin = origin; r->epoch = epoch; r->seq = seq; r->t_ms = now;
    return 1;
}

/* ------------------------------------------------------------ neighbours */

static int nbr_live(const pm_net *n, const pm_net_nbr *b, uint32_t now) {
    return b->used && elapsed(now, b->last_heard_ms) <= n->cfg.neighbor_timeout_ms;
}

static void rssi_sample(pm_net_nbr *b, int8_t rssi) {
    int s8 = rssi * 8;
    if (rssi == -128) return;
    if (!b->rssi_valid) { b->rssi_x8 = (int16_t)s8; b->rssi_valid = 1; }
    else b->rssi_x8 = (int16_t)(b->rssi_x8 + (s8 - b->rssi_x8) / 4);
}

static int8_t rssi_ewma_dbm(const pm_net_nbr *b) {
    if (!b->rssi_valid) return -128;
    return (int8_t)((b->rssi_x8 + (b->rssi_x8 >= 0 ? 4 : -4)) / 8);
}

static pm_net_nbr *nbr_touch(pm_net *n, uint8_t node, int8_t rssi, uint32_t now) {
    pm_net_nbr *e = NULL, *slot = NULL;
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS; i++) {
        pm_net_nbr *b = &n->nbrs[i];
        if (b->used && b->node_id == node) { e = b; break; }
        if (!slot && !nbr_live(n, b, now)) slot = b;
    }
    if (!e) {
        if (!slot) { /* table full of live entries: replace the stalest */
            slot = &n->nbrs[0];
            for (int i = 1; i < PM_NET_MAX_NEIGHBORS; i++)
                if (elapsed(now, n->nbrs[i].last_heard_ms) > elapsed(now, slot->last_heard_ms)) slot = &n->nbrs[i];
        }
        memset(slot, 0, sizeof *slot);
        slot->used = 1; slot->node_id = node; slot->battery_pct = 255;
        e = slot;
    }
    e->rssi_dbm = rssi;
    rssi_sample(e, rssi);
    e->last_heard_ms = now;
    return e;
}

static void hello_update(pm_net *n, pm_net_nbr *b, const pm_hello *hl, uint32_t now) {
    uint32_t period = n->cfg.hello_period_ms;
    uint32_t gap = 1;
    if (b->hello_count) {
        gap = (elapsed(now, b->last_hello_ms) + period / 2u) / period;
        if (gap < 1) gap = 1;
    }
    if (gap > 16) gap = 16;
    b->pdr_bits = (uint16_t)((gap >= 16 ? 0u : (uint32_t)b->pdr_bits << gap) | 1u);
    b->pdr_len = (uint8_t)(b->pdr_len + gap > 16 ? 16 : b->pdr_len + gap);
    b->last_hello_ms = now;
    b->hello_count++;
    b->role_bitmap = hl->role_bitmap;
    b->fw_version = hl->fw_version;
    b->battery_pct = hl->battery_pct;
}

static uint8_t pdr_pct(const pm_net_nbr *b) {
    if (!b->pdr_len) return 0;
    uint32_t mask = b->pdr_len >= 16 ? 0xFFFFu : ((1u << b->pdr_len) - 1u);
    uint32_t bits = b->pdr_bits & mask, c = 0;
    while (bits) { c += bits & 1u; bits >>= 1; }
    return (uint8_t)(c * 100u / b->pdr_len);
}

size_t pm_net_neighbors(const pm_net *n, uint32_t now, pm_net_neighbor *out, size_t max) {
    size_t k = 0;
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS && k < max; i++) {
        const pm_net_nbr *b = &n->nbrs[i];
        if (!nbr_live(n, b, now)) continue;
        out[k].node_id = b->node_id; out[k].role_bitmap = b->role_bitmap;
        out[k].battery_pct = b->battery_pct; out[k].fw_version = b->fw_version;
        out[k].rssi_dbm = b->rssi_dbm; out[k].rssi_ewma_dbm = rssi_ewma_dbm(b);
        out[k].last_heard_ms = b->last_heard_ms;
        out[k].hello_count = b->hello_count; out[k].pdr_pct = pdr_pct(b);
        k++;
    }
    return k;
}

size_t pm_net_neighbor_count(const pm_net *n, uint32_t now) {
    size_t k = 0;
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS; i++) k += nbr_live(n, &n->nbrs[i], now);
    return k;
}

/* ------------------------------------------------------------ link filter */

int pm_net_link_allowed(const pm_net *n, uint8_t tx_node) {
    if (n->link_n == 0) return 1;
    for (unsigned i = 0; i < n->link_n; i++) if (n->links[i] == tx_node) return 1;
    return 0;
}

int pm_net_set_links(pm_net *n, const uint8_t *ids, size_t count) {
    uint8_t tmp[PM_NET_MAX_LINKS];
    size_t k = 0;
    if (count > PM_NET_MAX_LINKS || (count && !ids)) return PM_NET_E_ARG;
    for (size_t i = 0; i < count; i++) {
        int dup = 0;
        if (ids[i] == 0 || ids[i] > 239) return PM_NET_E_ARG;
        for (size_t j = 0; j < k; j++) dup |= tmp[j] == ids[i];
        if (!dup) tmp[k++] = ids[i];
    }
    memcpy(n->links, tmp, k);
    n->link_n = (uint8_t)k;
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS; i++)
        if (n->nbrs[i].used && !pm_net_link_allowed(n, n->nbrs[i].node_id)) n->nbrs[i].used = 0;
    for (int i = 0; i < PM_NET_MAX_ROUTES; i++)
        if (n->routes[i].used && !pm_net_link_allowed(n, n->routes[i].next_hop)) n->routes[i].used = 0;
    return 0;
}

int pm_net_links_parse(const char *text, uint8_t *ids, size_t max) {
    size_t k = 0;
    const char *p = text;
    while (*p == ' ' || *p == '\t') p++;
    if (*p == 0) return 0;
    if ((p[0] | 0x20) == 'a' && (p[1] | 0x20) == 'l' && (p[2] | 0x20) == 'l') {
        p += 3;
        while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
        return *p == 0 ? 0 : PM_NET_E_ARG;
    }
    for (;;) {
        unsigned v = 0, digits = 0;
        while (*p == ' ' || *p == '\t') p++;
        while (*p >= '0' && *p <= '9' && digits < 4) { v = v * 10u + (unsigned)(*p - '0'); p++; digits++; }
        if (digits == 0 || v < 1 || v > 239) return PM_NET_E_ARG;
        int dup = 0;
        for (size_t j = 0; j < k; j++) dup |= ids[j] == v;
        if (!dup) {
            if (k >= max) return PM_NET_E_ARG;
            ids[k++] = (uint8_t)v;
        }
        while (*p == ' ' || *p == '\t') p++;
        if (*p == ',') { p++; continue; }
        if (*p == 0 || *p == '\r' || *p == '\n') break;
        return PM_NET_E_ARG;
    }
    return (int)k;
}

int pm_net_links_format(const uint8_t *ids, size_t count, char *out, size_t cap) {
    size_t o = 0;
    if (count == 0) {
        if (cap < 4) return PM_NET_E_LEN;
        memcpy(out, "all", 4);
        return 3;
    }
    for (size_t i = 0; i < count; i++) {
        char t[5];
        size_t l = 0;
        unsigned v = ids[i];
        if (i) t[l++] = ',';
        if (v >= 100) t[l++] = (char)('0' + v / 100u);
        if (v >= 10) t[l++] = (char)('0' + (v / 10u) % 10u);
        t[l++] = (char)('0' + v % 10u);
        if (o + l + 1 > cap) return PM_NET_E_LEN;
        memcpy(out + o, t, l);
        o += l;
    }
    out[o] = 0;
    return (int)o;
}

size_t pm_net_get_links(const pm_net *n, uint8_t *out, size_t max) {
    for (size_t i = 0; i < n->link_n && i < max; i++) out[i] = n->links[i];
    return n->link_n;
}

/* ---------------------------------------------------------------- routes */

static void route_update(pm_net *n, uint8_t origin, uint8_t via, uint8_t hops, uint32_t now) {
    pm_net_rt *e = NULL, *slot = NULL;
    for (int i = 0; i < PM_NET_MAX_ROUTES; i++) {
        pm_net_rt *r = &n->routes[i];
        if (r->used && r->origin == origin) { e = r; break; }
        if (!slot || (slot->used && (!r->used || elapsed(now, r->t_ms) > elapsed(now, slot->t_ms)))) slot = r;
    }
    if (!e) {
        slot->used = 1; slot->origin = origin; slot->next_hop = via; slot->hops = hops; slot->t_ms = now;
        return;
    }
    int via_live = 0;
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS; i++)
        if (n->nbrs[i].used && n->nbrs[i].node_id == e->next_hop && nbr_live(n, &n->nbrs[i], now)) via_live = 1;
    if (via == e->next_hop || hops < e->hops || elapsed(now, e->t_ms) > ROUTE_EXPIRY_MS || !via_live) {
        e->next_hop = via; e->hops = hops; e->t_ms = now;
    }
}

/* A duplicate copy that took a shorter path than the stored route: switch to it. Flooding
 * delivers the first copy, which need not be the shortest, so without this the route would
 * follow the fastest path rather than the fewest hops. */
static void route_improve(pm_net *n, uint8_t origin, uint8_t via, uint8_t hops, uint32_t now) {
    for (int i = 0; i < PM_NET_MAX_ROUTES; i++) {
        pm_net_rt *r = &n->routes[i];
        if (r->used && r->origin == origin && hops < r->hops) {
            r->next_hop = via; r->hops = hops; r->t_ms = now;
            return;
        }
    }
}

int pm_net_route(const pm_net *n, uint32_t now, uint8_t dst, uint8_t *next_hop, uint8_t *hops) {
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS; i++) {
        const pm_net_nbr *b = &n->nbrs[i];
        if (b->used && b->node_id == dst && nbr_live(n, b, now)) {
            if (next_hop) *next_hop = dst;
            if (hops) *hops = 1;
            return 0;
        }
    }
    for (int i = 0; i < PM_NET_MAX_ROUTES; i++) {
        const pm_net_rt *r = &n->routes[i];
        if (!r->used || r->origin != dst || elapsed(now, r->t_ms) > ROUTE_EXPIRY_MS) continue;
        for (int j = 0; j < PM_NET_MAX_NEIGHBORS; j++) {
            const pm_net_nbr *b = &n->nbrs[j];
            if (b->used && b->node_id == r->next_hop && nbr_live(n, b, now)) {
                if (next_hop) *next_hop = r->next_hop;
                if (hops) *hops = r->hops;
                return 0;
            }
        }
    }
    return -1;
}

/* ------------------------------------------------------- neighbour report */

static uint16_t sat16(uint32_t v) { return v > 0xFFFFu ? 0xFFFFu : (uint16_t)v; }

int pm_net_neighbor_report(const pm_net *n, uint32_t now, pm_neighbor_report *out) {
    unsigned k = 0;
    memset(out, 0, sizeof *out);
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS && k < PM_NR_MAX; i++) {
        const pm_net_nbr *b = &n->nbrs[i];
        if (!nbr_live(n, b, now)) continue;
        pm_nbr_entry *e = &out->entry[k++];
        uint32_t q8 = (uint32_t)pdr_pct(b) * 255u;
        e->node = b->node_id;
        e->rssi_ewma_dbm = rssi_ewma_dbm(b);
        e->pdr_q8 = (uint8_t)((q8 + 50u) / 100u);
        if (!e->pdr_q8 && pdr_pct(b)) e->pdr_q8 = 1; /* 0 is reserved for "unknown" */
        e->age_ms = sat16(elapsed(now, b->last_heard_ms));
        e->hops = PM_NR_HOPS_DIRECT;
    }
    for (int i = 0; i < PM_NET_MAX_ROUTES && k < PM_NR_MAX; i++) {
        const pm_net_rt *r = &n->routes[i];
        uint8_t nh, hops;
        if (!r->used || r->hops < 2 || elapsed(now, r->t_ms) > ROUTE_EXPIRY_MS) continue;
        /* same validity rule as pm_net_route; a live direct neighbour is reported with hops 1 above */
        if (pm_net_route(n, now, r->origin, &nh, &hops) != 0 || hops < 2) continue;
        pm_nbr_entry *e = &out->entry[k++];
        e->node = r->origin;
        e->rssi_ewma_dbm = PM_NR_RSSI_UNKNOWN;
        e->pdr_q8 = 0;
        e->age_ms = sat16(elapsed(now, r->t_ms));
        e->hops = hops;
    }
    out->count = (uint8_t)k;
    return (int)k;
}

/* ------------------------------------------------------------------ send */

static int radio_tx(pm_net *n, const pm_header *h, const uint8_t *payload, size_t len) {
    uint8_t buf[PM_MAX_FRAME];
    int fl = pm_frame_encode(h, payload, len, buf, sizeof buf);
    if (fl < 0) return PM_NET_E_LEN;
    n->stats.tx_sent++;
    if (n->io.send(n->io.ctx, buf, (size_t)fl) != 0) { n->stats.tx_fail++; return PM_NET_E_RADIO; }
    return 0;
}

static int build_header(pm_net *n, pm_header *h, uint8_t type, uint8_t dst, size_t len,
                        const pm_net_opts *opts, uint32_t now) {
    if (len > PM_MAX_PAYLOAD) return PM_NET_E_LEN;
    if (dst == 0 || (dst > 239 && dst != PM_NODE_COORDINATOR && dst != PM_NODE_BROADCAST)) return PM_NET_E_ARG;
    memset(h, 0, sizeof *h);
    h->net_id = n->cfg.net_id;
    h->type = type;
    h->flags = opts ? (uint8_t)(opts->flags & ((3u << PM_F_CLASS_SHIFT) | PM_F_GATED)) : 0;
    h->origin = n->cfg.node_id;
    h->dst = dst;
    h->tx_node = n->cfg.node_id;
    h->next_hop = PM_NODE_BROADCAST;
    if (dst <= 239) {
        uint8_t nh;
        if (pm_net_route(n, now, dst, &nh, NULL) == 0) h->next_hop = nh;
    }
    h->hop_limit = opts && opts->hop_limit ? opts->hop_limit : n->cfg.default_hop_limit;
    h->lifetime_ms = opts && opts->lifetime_ms ? opts->lifetime_ms : n->cfg.default_lifetime_ms;
    h->seq = n->seq++;
    h->origin_epoch = n->cfg.epoch;
    return 0;
}

static int send_ex(pm_net *n, uint32_t now, uint8_t type, uint8_t dst, const uint8_t *payload, size_t len,
                   const pm_net_opts *opts, int force_flood) {
    pm_header h;
    if (len && !payload) return PM_NET_E_ARG;
    int r = build_header(n, &h, type, dst, len, opts, now);
    if (r < 0) return r;
    if (force_flood) h.next_hop = PM_NODE_BROADCAST;
    r = radio_tx(n, &h, payload, len);
    return r < 0 ? r : (int)h.seq;
}

int pm_net_send(pm_net *n, uint32_t now, uint8_t type, uint8_t dst, const uint8_t *payload, size_t len,
                const pm_net_opts *opts) {
    return send_ex(n, now, type, dst, payload, len, opts, 0);
}

int pm_net_send_cmd(pm_net *n, uint32_t now, uint8_t type, uint8_t dst, const uint8_t *payload, size_t len,
                    const pm_net_opts *opts, uint16_t *cmd_id) {
    pm_net_pending *p = NULL;
    if (len && !payload) return PM_NET_E_ARG;
    for (int i = 0; i < PM_NET_MAX_PENDING; i++) if (!n->pending[i].used) { p = &n->pending[i]; break; }
    if (!p) return PM_NET_E_BUSY;
    if (dst == PM_NODE_BROADCAST) return PM_NET_E_ARG; /* ACKs are per destination */
    int r = build_header(n, &p->h, type, dst, len, opts, now);
    if (r < 0) return r;
    p->h.flags |= PM_F_E2E_ACK_REQ;
    if (len) memcpy(p->payload, payload, len);
    p->used = 1; p->retx_n = 0;
    p->created_ms = now;
    p->backoff_ms = n->cfg.cmd_retry_ms;
    p->next_ms = now + p->backoff_ms;
    n->stats.cmd_sent++;
    if (cmd_id) *cmd_id = p->h.seq;
    radio_tx(n, &p->h, p->payload, len); /* a radio failure is repaired by the retry */
    return 0;
}

int pm_net_send_neighbor_report(pm_net *n, uint32_t now, uint8_t hop_limit) {
    pm_neighbor_report rep;
    uint8_t buf[1 + PM_NR_MAX * 6];
    pm_net_opts o = { (uint8_t)(1u << PM_F_CLASS_SHIFT), hop_limit ? hop_limit : 4, PM_NR_LIFETIME_MS };
    pm_net_neighbor_report(n, now, &rep);
    int l = pm_neighbor_report_encode(&rep, buf, sizeof buf);
    if (l < 0) return PM_NET_E_LEN;
    return send_ex(n, now, PM_T_NEIGHBOR_REPORT, PM_NODE_BROADCAST, buf, (size_t)l, &o, 0);
}

static void pending_finish(pm_net *n, pm_net_pending *p, int result, uint8_t status) {
    uint16_t id = p->h.seq;
    p->used = 0;
    if (result == PM_NET_CMD_ACKED) n->stats.cmd_acked++; else n->stats.cmd_expired++;
    if (n->io.cmd_done) n->io.cmd_done(n->io.ctx, id, result, status);
}

static void send_ack(pm_net *n, uint32_t now, const pm_header *cmd) {
    pm_ack a;
    uint8_t buf[8];
    a.acked_origin = cmd->origin; a.epoch = cmd->origin_epoch; a.acked_id = cmd->seq;
    a.acked_type = cmd->type; a.status = PM_NET_ACK_OK;
    int l = pm_ack_encode(&a, buf, sizeof buf);
    if (l < 0) return;
    /* a retransmitted command means the previous ACK may have died on a stale route: flood this one */
    if (send_ex(n, now, PM_T_ACK, cmd->origin, buf, (size_t)l, NULL, (cmd->flags & PM_F_IS_RETX) != 0) >= 0)
        n->stats.acks_sent++;
}

/* ------------------------------------------------------------------- rx */

static int for_me(const pm_net *n, const pm_header *h) {
    if (h->dst == n->cfg.node_id || h->dst == PM_NODE_BROADCAST) return 1;
    return h->dst == PM_NODE_COORDINATOR && (n->cfg.role_bitmap & PM_NET_ROLE_COORDINATOR);
}

static void consume_ack(pm_net *n, const uint8_t *payload, size_t len) {
    pm_ack a;
    if (pm_ack_decode(payload, len, &a) != 0 || a.acked_origin != n->cfg.node_id) return;
    for (int i = 0; i < PM_NET_MAX_PENDING; i++) {
        pm_net_pending *p = &n->pending[i];
        if (p->used && p->h.seq == a.acked_id && p->h.origin_epoch == a.epoch) {
            pending_finish(n, p, PM_NET_CMD_ACKED, a.status);
            return;
        }
    }
}

static void enqueue_forward(pm_net *n, uint32_t now, const pm_header *h, const uint8_t *payload) {
    if (!n->cfg.forward) { n->stats.fwd_no_relay++; return; }
    if (h->hop_count + 1 >= h->hop_limit) { n->stats.fwd_hop_limit++; return; }
    if (n->io.fwd_policy && !n->io.fwd_policy(n->io.ctx, h, payload, h->payload_len)) {
        n->stats.fwd_policy_drop++;
        return;
    }
    pm_net_fwd *f = NULL;
    for (int i = 0; i < PM_NET_FWD_QUEUE; i++) if (!n->fwd[i].used) { f = &n->fwd[i]; break; }
    if (!f) { n->stats.fwd_queue_full++; return; }
    f->used = 1;
    f->h = *h;
    memcpy(f->payload, payload, h->payload_len);
    f->h.hop_count = (uint8_t)(h->hop_count + 1);
    f->h.tx_node = n->cfg.node_id;
    f->h.next_hop = PM_NODE_BROADCAST;
    if (h->dst <= 239) { /* unicast: follow the reverse path when we know it, else flood */
        uint8_t nh;
        if (pm_net_route(n, now, h->dst, &nh, NULL) == 0) f->h.next_hop = nh;
    }
    f->rx_ms = now;
    f->due_ms = now + jitter(n, n->cfg.fwd_jitter_ms);
    n->stats.fwd_queued++;
}

void pm_net_rx(pm_net *n, uint32_t now, const uint8_t *frame, size_t len, int8_t rssi) {
    pm_header h;
    const uint8_t *payload;
    n->stats.rx_frames++;
    if (pm_frame_decode(frame, len, &h, &payload) < 0) { n->stats.rx_bad++; return; }
    if (h.net_id != n->cfg.net_id) { n->stats.rx_wrong_net++; return; }
    if (h.origin == n->cfg.node_id || h.tx_node == n->cfg.node_id) { n->stats.rx_own++; return; }
    if (h.origin > 239 || h.tx_node == 0 || h.tx_node > 239) { n->stats.rx_bad++; return; }
    if (!pm_net_link_allowed(n, h.tx_node)) { n->stats.rx_link_filtered++; return; }

    pm_net_nbr *nb = nbr_touch(n, h.tx_node, rssi, now); /* heard directly from tx_node */

    if (h.age_ms >= h.lifetime_ms) { n->stats.rx_expired++; return; }
    if (h.next_hop != PM_NODE_BROADCAST && h.next_hop != n->cfg.node_id) { n->stats.rx_not_for_me++; return; }

    int fresh = dedup_check(n, h.origin, h.origin_epoch, h.seq, now);
    int retx_pass = 0;
    if (!fresh) {
        if (h.type != PM_T_HELLO) route_improve(n, h.origin, h.tx_node, (uint8_t)(h.hop_count + 1), now);
        if ((h.flags & PM_F_IS_RETX) && retx_fresh(n, h.origin, h.origin_epoch, h.seq, now)) {
            retx_pass = 1;
            n->stats.rx_retx_passed++;
        } else {
            n->stats.rx_dup++;
            return;
        }
    }

    if (h.type == PM_T_HELLO) { /* link-local: never delivered or forwarded */
        pm_hello hl;
        if (fresh && pm_hello_decode(payload, h.payload_len, &hl) == 0) {
            hello_update(n, nb, &hl, now);
            n->stats.hello_rx++;
        }
        return;
    }
    if (fresh) route_update(n, h.origin, h.tx_node, (uint8_t)(h.hop_count + 1), now);

    int mine = for_me(n, &h);
    if (mine && h.type == PM_T_ACK && h.dst == n->cfg.node_id) {
        if (fresh) consume_ack(n, payload, h.payload_len);
        return;
    }
    if (mine && !retx_pass) {
        n->stats.delivered++;
        if (n->io.deliver) n->io.deliver(n->io.ctx, &h, payload, h.payload_len);
    }
    if (mine && (h.flags & PM_F_E2E_ACK_REQ) && h.dst != PM_NODE_BROADCAST) send_ack(n, now, &h);

    /* Forward unless this frame ended here: unicast to us or anycast taken. */
    if (h.dst == n->cfg.node_id || (h.dst == PM_NODE_COORDINATOR && mine)) return;
    enqueue_forward(n, now, &h, payload);
}

/* ------------------------------------------------------------------ tick */

static void send_hello(pm_net *n, uint32_t now) {
    pm_hello hl;
    uint8_t buf[24];
    pm_net_opts o = { 0, 1, 2000 };
    hl.role_bitmap = n->cfg.role_bitmap; hl.capabilities = 0; hl.fw_version = n->cfg.fw_version;
    hl.uptime_s = elapsed(now, n->start_ms) / 1000u;
    hl.battery_pct = n->cfg.battery_pct;
    hl.neighbor_count = (uint8_t)pm_net_neighbor_count(n, now);
    hl.tx_power_dbm = 0; hl.rate = 0; hl.channel = n->cfg.channel;
    int l = pm_hello_encode(&hl, buf, sizeof buf);
    if (l < 0) return;
    if (pm_net_send(n, now, PM_T_HELLO, PM_NODE_BROADCAST, buf, (size_t)l, &o) >= 0) n->stats.hello_tx++;
}

void pm_net_tick(pm_net *n, uint32_t now) {
    if ((int32_t)(now - n->next_hello_ms) >= 0) {
        send_hello(n, now);
        n->next_hello_ms = now + n->cfg.hello_period_ms + jitter(n, n->cfg.hello_period_ms / 10u);
    }
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS; i++)
        if (n->nbrs[i].used && !nbr_live(n, &n->nbrs[i], now)) n->nbrs[i].used = 0;

    for (int i = 0; i < PM_NET_FWD_QUEUE; i++) {
        pm_net_fwd *f = &n->fwd[i];
        if (!f->used || (int32_t)(now - f->due_ms) < 0) continue;
        f->used = 0;
        uint32_t age = f->h.age_ms + elapsed(now, f->rx_ms); /* residence time */
        if (age > 0xFFFFu) { age = 0xFFFFu; f->h.flags |= PM_F_AGE_SATURATED; }
        f->h.age_ms = (uint16_t)age;
        if (f->h.age_ms >= f->h.lifetime_ms) { n->stats.fwd_expired++; continue; }
        if (radio_tx(n, &f->h, f->payload, f->h.payload_len) == 0) n->stats.fwd_sent++;
    }

    for (int i = 0; i < PM_NET_MAX_PENDING; i++) {
        pm_net_pending *p = &n->pending[i];
        if (!p->used) continue;
        uint32_t age = elapsed(now, p->created_ms);
        if (age >= p->h.lifetime_ms) { pending_finish(n, p, PM_NET_CMD_EXPIRED, 0); continue; }
        if ((int32_t)(now - p->next_ms) < 0) continue;
        p->h.flags |= PM_F_IS_RETX;
        p->h.age_ms = (uint16_t)age;
        p->h.next_hop = PM_NODE_BROADCAST; /* retries flood: the route may be what failed */
        p->retx_n++;
        n->stats.cmd_retx++;
        radio_tx(n, &p->h, p->payload, p->h.payload_len);
        p->backoff_ms = p->backoff_ms * 2u > BACKOFF_MAX_MS ? BACKOFF_MAX_MS : p->backoff_ms * 2u;
        p->next_ms = now + p->backoff_ms;
    }
}
