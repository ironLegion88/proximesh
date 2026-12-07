/* Minimal discrete-event network simulator for pm_net (host tests, 1 ms steps).
 * Nodes have IDs 1..count. Links are directional and may drop frames randomly;
 * all radio traffic is broadcast to every node with a link from the sender.
 * Deterministic: one seeded xorshift generator drives loss and node jitter. */
#ifndef PM_NET_SIM_H
#define PM_NET_SIM_H

#include <string.h>

#include "pm_net.h"

#define SIM_MAX_NODES 8
#define SIM_MAX_INFLIGHT 1024
#define SIM_LOG 256

typedef struct sim sim_t;
typedef struct { uint8_t origin; uint16_t seq; uint8_t type, hop_count, tx_node; } sim_rx;
typedef struct {
    sim_t *sim;
    int id;
    int up;
    pm_net net;
    sim_rx log[SIM_LOG];
    int nlog;
    int cmd_result, cmd_done_n; /* last cmd_done outcome */
} sim_node;
typedef struct { int to; uint32_t due; size_t len; uint8_t data[PM_MAX_FRAME]; } sim_flight;

struct sim {
    uint32_t now;
    int count;
    sim_node node[SIM_MAX_NODES + 1];
    uint8_t link[SIM_MAX_NODES + 1][SIM_MAX_NODES + 1];
    int loss_pct;
    uint32_t latency_ms, rng;
    sim_flight fl[SIM_MAX_INFLIGHT];
    uint32_t air_tx; /* radio transmissions */
    uint32_t dropped_inflight;
};

static uint32_t sim_rand(sim_t *s) {
    s->rng ^= s->rng << 13; s->rng ^= s->rng >> 17; s->rng ^= s->rng << 5;
    return s->rng;
}

static int sim_send(void *ctx, const uint8_t *f, size_t len) {
    sim_node *me = (sim_node *)ctx;
    sim_t *s = me->sim;
    if (!me->up) return -1;
    s->air_tx++;
    for (int j = 1; j <= s->count; j++) {
        if (!s->link[me->id][j] || !s->node[j].up) continue;
        if (s->loss_pct && (int)(sim_rand(s) % 100u) < s->loss_pct) continue;
        int k = 0;
        while (k < SIM_MAX_INFLIGHT && s->fl[k].len) k++;
        if (k == SIM_MAX_INFLIGHT) { s->dropped_inflight++; continue; }
        s->fl[k].to = j; s->fl[k].due = s->now + s->latency_ms; s->fl[k].len = len;
        memcpy(s->fl[k].data, f, len);
    }
    return 0;
}
static uint32_t sim_random(void *ctx) { return sim_rand(((sim_node *)ctx)->sim); }
static void sim_deliver(void *ctx, const pm_header *h, const uint8_t *p, size_t n) {
    sim_node *me = (sim_node *)ctx;
    (void)p; (void)n;
    if (me->nlog < SIM_LOG) {
        sim_rx *r = &me->log[me->nlog++];
        r->origin = h->origin; r->seq = h->seq; r->type = h->type; r->hop_count = h->hop_count; r->tx_node = h->tx_node;
    }
}
static void sim_cmd_done(void *ctx, uint16_t id, int result, uint8_t st) {
    sim_node *me = (sim_node *)ctx;
    (void)id; (void)st;
    me->cmd_result = result; me->cmd_done_n++;
}

static void sim_init(sim_t *s, int count, uint32_t seed) {
    memset(s, 0, sizeof *s);
    s->count = count; s->rng = seed ? seed : 1; s->latency_ms = 1; s->now = 1000;
    for (int i = 1; i <= count; i++) {
        sim_node *n = &s->node[i];
        pm_net_cfg c; pm_net_io io;
        pm_net_cfg_default(&c);
        c.node_id = (uint8_t)i; c.epoch = 1;
        memset(&io, 0, sizeof io);
        io.send = sim_send; io.random = sim_random; io.deliver = sim_deliver; io.cmd_done = sim_cmd_done; io.ctx = n;
        n->sim = s; n->id = i; n->up = 1;
        pm_net_init(&n->net, &c, &io, s->now);
    }
}
static void sim_link(sim_t *s, int a, int b) { s->link[a][b] = s->link[b][a] = 1; }
static void sim_unlink(sim_t *s, int a, int b) { s->link[a][b] = s->link[b][a] = 0; }
static void sim_line(sim_t *s) { for (int i = 1; i < s->count; i++) sim_link(s, i, i + 1); }

static void sim_run(sim_t *s, uint32_t ms) {
    for (uint32_t t = 0; t < ms; t++) {
        s->now++;
        for (int k = 0; k < SIM_MAX_INFLIGHT; k++) {
            sim_flight *f = &s->fl[k];
            if (!f->len || (int32_t)(s->now - f->due) < 0) continue;
            size_t len = f->len; f->len = 0;
            if (s->node[f->to].up) pm_net_rx(&s->node[f->to].net, s->now, f->data, len, -60);
        }
        for (int i = 1; i <= s->count; i++) if (s->node[i].up) pm_net_tick(&s->node[i].net, s->now);
    }
}

/* Number of times node `at` delivered message (origin, seq). */
static int sim_count(const sim_t *s, int at, uint8_t origin, uint16_t seq) {
    int c = 0;
    for (int i = 0; i < s->node[at].nlog; i++)
        if (s->node[at].log[i].origin == origin && s->node[at].log[i].seq == seq) c++;
    return c;
}
#endif
