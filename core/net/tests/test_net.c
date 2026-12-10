/* Host tests for pm_net: unit tests on one node, then scenarios on the simulator. */
#include <stdio.h>
#include <string.h>

#include "pm_net_sim.h"

static int g_checks, g_fail;
#define CHECK(c) do { g_checks++; if (!(c)) { g_fail++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

/* ---------------------------------------------------------- single-node rig */
typedef struct { int delivered, sent, policy_calls, policy_allow; uint8_t last_sent[PM_MAX_FRAME]; size_t last_len; } rig_t;
static int rig_send(void *c, const uint8_t *f, size_t l) { rig_t *r = c; if (f[4] == PM_T_HELLO) return 0; r->sent++; memcpy(r->last_sent, f, l); r->last_len = l; return 0; }
static void rig_deliver(void *c, const pm_header *h, const uint8_t *p, size_t l) { (void)h; (void)p; (void)l; ((rig_t *)c)->delivered++; }
static int rig_policy(void *c, const pm_header *h, const uint8_t *p, size_t l) { (void)h; (void)p; (void)l; rig_t *r = c; r->policy_calls++; return r->policy_allow; }

static void rig_init(pm_net *n, rig_t *r, int node, int forward, int policy) {
    pm_net_cfg c; pm_net_io io;
    pm_net_cfg_default(&c);
    c.node_id = (uint8_t)node; c.forward = (uint8_t)forward; c.fwd_jitter_ms = 0; c.epoch = 1;
    memset(&io, 0, sizeof io); memset(r, 0, sizeof *r);
    io.send = rig_send; io.deliver = rig_deliver; io.ctx = r;
    if (policy) { io.fwd_policy = rig_policy; r->policy_allow = 1; }
    pm_net_init(n, &c, &io, 0);
}

/* Inject a frame as if heard from tx_node. */
static void inject(pm_net *n, uint32_t now, uint8_t origin, uint8_t tx, uint16_t seq, uint8_t epoch, uint8_t hop,
                   uint8_t limit, uint16_t age, uint16_t life, uint8_t dst, uint8_t next_hop, uint8_t type, uint8_t flags) {
    pm_header h; uint8_t buf[PM_MAX_FRAME]; const uint8_t pl[2] = { 1, 2 };
    memset(&h, 0, sizeof h);
    h.net_id = 1; h.type = type; h.flags = flags; h.origin = origin; h.dst = dst; h.tx_node = tx; h.next_hop = next_hop;
    h.hop_count = hop; h.hop_limit = limit; h.seq = seq; h.age_ms = age; h.lifetime_ms = life; h.origin_epoch = epoch;
    int l = pm_frame_encode(&h, pl, 2, buf, sizeof buf);
    pm_net_rx(n, now, buf, (size_t)l, -50);
}
#define BCAST PM_NODE_BROADCAST
#define MSG(n, now, origin, seq, epoch) inject(n, now, origin, origin, seq, epoch, 0, 4, 0, 2000, BCAST, BCAST, 0x20, 0)

static void test_dedup_window(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 0, 0);
    MSG(&n, 10, 5, 100, 1); MSG(&n, 11, 5, 100, 1);
    CHECK(r.delivered == 1); CHECK(pm_net_get_stats(&n)->rx_dup == 1);
    MSG(&n, 12, 5, 102, 1); MSG(&n, 13, 5, 101, 1);            /* reorder: late 101 still new */
    CHECK(r.delivered == 3);
    MSG(&n, 14, 5, 101, 1); CHECK(r.delivered == 3);            /* ... but only once */
    MSG(&n, 15, 5, 102 - 64, 1); CHECK(r.delivered == 3);       /* 64 behind: stale */
    MSG(&n, 16, 5, 102 - 63, 1); CHECK(r.delivered == 4);       /* 63 behind: inside window */
    MSG(&n, 17, 5, 100, 2); CHECK(r.delivered == 5);            /* new epoch resets the window */
    MSG(&n, 18, 5, 100, 2); CHECK(r.delivered == 5);
    MSG(&n, 19, 6, 100, 1); CHECK(r.delivered == 6);            /* independent per origin */
    MSG(&n, 20, 7, 0xFFFE, 1); MSG(&n, 21, 7, 1, 1); MSG(&n, 22, 7, 0xFFFF, 1);
    CHECK(r.delivered == 9);                                    /* seq wrap and reorder across it */
    MSG(&n, 23, 7, 0xFFFF, 1); MSG(&n, 24, 7, 1, 1); CHECK(r.delivered == 9);
    MSG(&n, 31000, 5, 100, 2); CHECK(r.delivered == 10);        /* origin entry expired after 30 s */
}

static void test_dedup_table_eviction(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 0, 0);
    for (int o = 2; o < 2 + PM_NET_MAX_ORIGINS + 4; o++) MSG(&n, (uint32_t)o, (uint8_t)o, 7, 1);
    CHECK(r.delivered == PM_NET_MAX_ORIGINS + 4);               /* oldest evicted, no crash, all delivered */
}

static void test_header_checks(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 1, 0);
    inject(&n, 1, 5, 5, 1, 1, 0, 4, 100, 100, BCAST, BCAST, 0x20, 0);   /* age == lifetime */
    CHECK(r.delivered == 0); CHECK(pm_net_get_stats(&n)->rx_expired == 1);
    inject(&n, 2, 5, 5, 2, 1, 0, 4, 99, 100, BCAST, BCAST, 0x20, 0);
    CHECK(r.delivered == 1);
    { pm_header h; uint8_t b[PM_MAX_FRAME]; memset(&h, 0, sizeof h);
      h.net_id = 9; h.type = 0x20; h.origin = 5; h.dst = BCAST; h.tx_node = 5; h.next_hop = BCAST; h.hop_limit = 4; h.lifetime_ms = 100;
      int l = pm_frame_encode(&h, NULL, 0, b, sizeof b); pm_net_rx(&n, 3, b, (size_t)l, 0); }
    CHECK(pm_net_get_stats(&n)->rx_wrong_net == 1); CHECK(r.delivered == 1);
    inject(&n, 4, 5, 5, 3, 1, 0, 4, 0, 100, BCAST, 9, 0x20, 0);          /* unicast hop for node 9 */
    CHECK(pm_net_get_stats(&n)->rx_not_for_me == 1); CHECK(r.delivered == 1);
    inject(&n, 5, 1, 5, 4, 1, 0, 4, 0, 100, BCAST, BCAST, 0x20, 0);      /* our own origin echoed */
    CHECK(pm_net_get_stats(&n)->rx_own == 1);
    uint8_t junk[5] = { 1, 2, 3, 4, 5 }; pm_net_rx(&n, 6, junk, 5, 0);
    CHECK(pm_net_get_stats(&n)->rx_bad == 1);
}

static void test_hop_limit_unit(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 1, 0);
    inject(&n, 1, 5, 5, 1, 1, 0, 2, 0, 1000, BCAST, BCAST, 0x20, 0);    /* hop 0 -> 1 < 2: relayed */
    pm_net_tick(&n, 2); CHECK(r.sent == 1);
    pm_header h; const uint8_t *p; CHECK(pm_frame_decode(r.last_sent, r.last_len, &h, &p) > 0);
    CHECK(h.hop_count == 1 && h.tx_node == 1 && h.origin == 5);
    inject(&n, 3, 5, 5, 2, 1, 1, 2, 0, 1000, BCAST, BCAST, 0x20, 0);    /* hop 1 -> 2 >= 2: delivered, not relayed */
    pm_net_tick(&n, 4); CHECK(r.sent == 1 && r.delivered == 2); CHECK(pm_net_get_stats(&n)->fwd_hop_limit == 1);
}

static void test_age_accumulates_and_expires(void) {
    pm_net_cfg c; pm_net_io io; pm_net n; rig_t r;
    pm_net_cfg_default(&c); c.node_id = 1; c.fwd_jitter_ms = 50; c.epoch = 1;
    memset(&io, 0, sizeof io); memset(&r, 0, sizeof r);
    io.send = rig_send; io.ctx = &r;
    pm_net_init(&n, &c, &io, 0);
    inject(&n, 100, 5, 5, 1, 1, 0, 4, 10, 2000, BCAST, BCAST, 0x20, 0);
    pm_net_tick(&n, 100); pm_net_tick(&n, 120);   /* no random callback: no jitter, sent at first tick */
    pm_header h; const uint8_t *p; CHECK(r.sent == 1); pm_frame_decode(r.last_sent, r.last_len, &h, &p);
    CHECK(h.age_ms == 10);
    /* residence time is added: held 30 ms in the queue (fwd_jitter forced via direct field) */
    inject(&n, 200, 5, 5, 2, 1, 0, 4, 10, 40, BCAST, BCAST, 0x20, 0);
    n.fwd[0].due_ms = 230;                          /* hold the queued frame */
    pm_net_tick(&n, 229); CHECK(r.sent == 1);
    pm_net_tick(&n, 230); CHECK(r.sent == 1); CHECK(pm_net_get_stats(&n)->fwd_expired == 1); /* 10+30 >= 40 */
}

static void test_policy_and_relay_off(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 1, 1);
    r.policy_allow = 0;
    MSG(&n, 1, 5, 1, 1); pm_net_tick(&n, 2);
    CHECK(r.policy_calls == 1 && r.sent == 0); CHECK(pm_net_get_stats(&n)->fwd_policy_drop == 1);
    r.policy_allow = 1; MSG(&n, 3, 5, 2, 1); pm_net_tick(&n, 4); CHECK(r.sent == 1);
    inject(&n, 5, 5, 5, 3, 1, 3, 4, 0, 1000, BCAST, BCAST, 0x20, 0);   /* limit reached: policy not consulted */
    CHECK(r.policy_calls == 2);
    pm_net m; rig_t q; rig_init(&m, &q, 1, 0, 0);
    MSG(&m, 1, 5, 1, 1); pm_net_tick(&m, 2);
    CHECK(q.delivered == 1 && q.sent == 0); CHECK(pm_net_get_stats(&m)->fwd_no_relay == 1);
}

static void test_send_api(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 3, 1, 0);
    uint8_t pl[PM_MAX_PAYLOAD + 1] = { 0 };
    CHECK(pm_net_send(&n, 0, 0x20, BCAST, pl, 4, NULL) >= 0 && r.sent == 1);
    pm_header h; const uint8_t *p; pm_frame_decode(r.last_sent, r.last_len, &h, &p);
    CHECK(h.origin == 3 && h.tx_node == 3 && h.hop_count == 0 && h.hop_limit == 4 && h.lifetime_ms == 2000 && h.origin_epoch == 1);
    CHECK(pm_net_send(&n, 0, 0x20, BCAST, pl, PM_MAX_PAYLOAD + 1, NULL) == PM_NET_E_LEN);
    CHECK(pm_net_send(&n, 0, 0x20, 0, pl, 1, NULL) == PM_NET_E_ARG);
    CHECK(pm_net_send(&n, 0, 0x20, 240, pl, 1, NULL) == PM_NET_E_ARG);
    CHECK(pm_net_send_cmd(&n, 0, 0x20, BCAST, pl, 1, NULL, NULL) == PM_NET_E_ARG);
    pm_net_cfg c; pm_net_io io; memset(&io, 0, sizeof io); pm_net_cfg_default(&c);
    CHECK(pm_net_init(&n, &c, &io, 0) == PM_NET_E_ARG);    /* node_id 0 / no send */
}

static void test_cmd_slots_full(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 3, 1, 0); uint8_t pl[1] = { 0 };
    for (int i = 0; i < PM_NET_MAX_PENDING; i++) CHECK(pm_net_send_cmd(&n, 0, 0x20, 9, pl, 1, NULL, NULL) == 0);
    CHECK(pm_net_send_cmd(&n, 0, 0x20, 9, pl, 1, NULL, NULL) == PM_NET_E_BUSY);
}

/* ---------------------------------------------------------- simulator scenarios */

static void test_line_relay_and_hop_limit(void) {
    sim_t s; sim_init(&s, 4, 7); sim_line(&s);
    uint8_t pl[3] = { 1, 2, 3 };
    pm_net_opts o = { 0, 2, 0 };
    int seq2 = pm_net_send(&s.node[1].net, s.now, 0x20, BCAST, pl, 3, &o);
    sim_run(&s, 200);
    CHECK(sim_count(&s, 2, 1, (uint16_t)seq2) == 1);
    CHECK(sim_count(&s, 3, 1, (uint16_t)seq2) == 1);
    CHECK(sim_count(&s, 4, 1, (uint16_t)seq2) == 0);     /* hop_limit 2 stops after two hops */
    o.hop_limit = 3;
    int seq3 = pm_net_send(&s.node[1].net, s.now, 0x20, BCAST, pl, 3, &o);
    sim_run(&s, 200);
    CHECK(sim_count(&s, 4, 1, (uint16_t)seq3) == 1);
    CHECK(sim_count(&s, 1, 1, (uint16_t)seq3) == 0);     /* never delivered back to the origin */
    for (int i = 0; i < s.node[4].nlog; i++) if (s.node[4].log[i].seq == seq3) CHECK(s.node[4].log[i].hop_count == 2 && s.node[4].log[i].tx_node == 3);
}

static void test_no_duplicate_delivery(void) {
    sim_t s; sim_init(&s, 5, 11);
    sim_link(&s, 1, 2); sim_link(&s, 1, 3); sim_link(&s, 2, 4); sim_link(&s, 3, 4); sim_link(&s, 4, 5); sim_link(&s, 2, 3);
    uint8_t pl[1] = { 0 };
    int seqs[40];
    for (int k = 0; k < 40; k++) { seqs[k] = pm_net_send(&s.node[1 + (k % 2)].net, s.now, 0x20, BCAST, pl, 1, NULL); sim_run(&s, 100); }
    int bad = 0;
    for (int k = 0; k < 40; k++) for (int i = 1; i <= 5; i++) {
        int origin = 1 + (k % 2), want = (i == origin) ? 0 : 1;
        if (sim_count(&s, i, (uint8_t)origin, (uint16_t)seqs[k]) != want) bad++;
    }
    CHECK(bad == 0);
    CHECK(pm_net_get_stats(&s.node[4].net)->rx_dup > 0);   /* the diamond does produce duplicates; none reach the app */
    CHECK(s.dropped_inflight == 0);
}

static void test_neighbor_table(void) {
    sim_t s; sim_init(&s, 4, 3); sim_line(&s);
    pm_net_neighbor nb[8];
    sim_run(&s, 6000);
    size_t k = pm_net_neighbors(&s.node[2].net, s.now, nb, 8);
    CHECK(k == 2); CHECK((nb[0].node_id ^ nb[1].node_id) == (1 ^ 3) && nb[0].node_id != nb[1].node_id);
    for (size_t i = 0; i < k; i++) CHECK(nb[i].pdr_pct == 100 && nb[i].hello_count >= 4 && nb[i].role_bitmap == PM_NET_ROLE_RELAY && nb[i].rssi_dbm == -60);
    CHECK(pm_net_neighbor_count(&s.node[1].net, s.now) == 1);
    s.node[3].up = 0;
    sim_run(&s, 4000);
    CHECK(pm_net_neighbor_count(&s.node[2].net, s.now) == 1);
    CHECK(pm_net_neighbor_count(&s.node[4].net, s.now) == 0);
    s.node[3].up = 1;
    sim_run(&s, 3000);
    CHECK(pm_net_neighbor_count(&s.node[2].net, s.now) == 2);
    CHECK(pm_net_neighbor_count(&s.node[4].net, s.now) == 1);
}

static void test_pdr_with_loss(void) {
    sim_t s; sim_init(&s, 2, 5); sim_link(&s, 1, 2); s.loss_pct = 30;
    sim_run(&s, 40000);
    pm_net_neighbor nb[2];
    CHECK(pm_net_neighbors(&s.node[2].net, s.now, nb, 2) == 1);
    CHECK(nb[0].pdr_pct >= 30 && nb[0].pdr_pct <= 95);
}

static void test_command_ack_line(void) {
    sim_t s; sim_init(&s, 4, 9); sim_line(&s);
    uint8_t pl[2] = { 9, 9 }; uint16_t id;
    CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 2, NULL, &id) == 0);
    sim_run(&s, 300);
    CHECK(s.node[1].cmd_done_n == 1 && s.node[1].cmd_result == PM_NET_CMD_ACKED);
    CHECK(sim_count(&s, 4, 1, id) == 1);
    CHECK(sim_count(&s, 2, 1, id) == 0 && sim_count(&s, 3, 1, id) == 0);   /* unicast: only the destination delivers */
    uint8_t nh, hops;
    CHECK(pm_net_route(&s.node[1].net, s.now, 4, &nh, &hops) == 0 && nh == 2 && hops == 3);
    CHECK(pm_net_route(&s.node[4].net, s.now, 1, &nh, &hops) == 0 && nh == 3 && hops == 3);
    /* second command rides the learned reverse path: next_hop is set, no retransmission needed */
    uint32_t air = s.air_tx;
    CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 2, NULL, &id) == 0);
    sim_run(&s, 300);
    CHECK(s.node[1].cmd_done_n == 2 && s.node[1].cmd_result == PM_NET_CMD_ACKED);
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_retx == 0);
    CHECK(s.air_tx - air == 6);   /* 3 hops out + 3 hops back, nothing else (HELLOs aside) */
}

static void test_command_lossy_exactly_once(void) {
    sim_t s; sim_init(&s, 4, 21); sim_line(&s); s.loss_pct = 10;
    uint8_t pl[1] = { 1 }; uint16_t id[20]; int acked = 0;
    for (int k = 0; k < 20; k++) {
        CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 1, &(pm_net_opts){ 0, 6, 20000 }, &id[k]) == 0);
        sim_run(&s, 8000);
    }
    acked = (int)pm_net_get_stats(&s.node[1].net)->cmd_acked;
    CHECK(acked == 20);
    int once = 0;
    for (int k = 0; k < 20; k++) once += sim_count(&s, 4, 1, id[k]) == 1;
    CHECK(once == 20);                                     /* delivered exactly once despite retransmissions */
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_retx > 0);
}

static void test_lost_ack_reacked_not_redelivered(void) {
    sim_t s; sim_init(&s, 2, 4); sim_link(&s, 1, 2);
    uint8_t pl[1] = { 1 }; uint16_t id;
    s.link[2][1] = 0;                                      /* node 2 can hear node 1 but not answer */
    CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 2, pl, 1, NULL, &id) == 0);
    sim_run(&s, 700);
    CHECK(s.node[1].cmd_done_n == 0);
    CHECK(sim_count(&s, 2, 1, id) == 1);
    s.link[2][1] = 1;
    sim_run(&s, 1500);
    CHECK(s.node[1].cmd_done_n == 1 && s.node[1].cmd_result == PM_NET_CMD_ACKED);
    CHECK(sim_count(&s, 2, 1, id) == 1);
    CHECK(pm_net_get_stats(&s.node[2].net)->acks_sent >= 2);
}

static void test_command_expiry_and_backoff(void) {
    sim_t s; sim_init(&s, 3, 8); sim_line(&s);
    uint8_t pl[1] = { 1 }; uint16_t id;
    s.node[3].up = 0;
    uint32_t t0 = s.now;
    CHECK(pm_net_send_cmd(&s.node[1].net, t0, 0x40, 3, pl, 1, &(pm_net_opts){ 0, 0, 1000 }, &id) == 0);
    sim_run(&s, 2000);
    CHECK(s.node[1].cmd_done_n == 1 && s.node[1].cmd_result == PM_NET_CMD_EXPIRED);
    /* retries at +150, +450, +1050(>=1000 so expires first): two retransmissions with doubling gaps */
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_retx == 2);
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_expired == 1);
    CHECK(sim_count(&s, 3, 1, id) == 0);
}

static void test_recovery_diamond(void) {
    sim_t s; sim_init(&s, 4, 13);
    sim_link(&s, 1, 2); sim_link(&s, 1, 3); sim_link(&s, 2, 4); sim_link(&s, 3, 4);
    uint8_t pl[1] = { 1 }; uint16_t id;
    sim_run(&s, 3000);
    for (int k = 0; k < 3; k++) {
        CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 1, NULL, &id) == 0);
        sim_run(&s, 300);
    }
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_acked == 3);
    uint8_t nh = 0;
    pm_net_route(&s.node[1].net, s.now, 4, &nh, NULL);
    s.node[nh].up = 0;                                     /* kill the relay currently on the path */
    CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 1, &(pm_net_opts){ 0, 0, 8000 }, &id) == 0);
    sim_run(&s, 2000);
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_acked == 4);   /* repaired by the flooded retry over the other branch */
    CHECK(sim_count(&s, 4, 1, id) == 1);
    sim_run(&s, 4000);                                     /* neighbour expiry invalidates the dead route */
    uint8_t nh2 = 0;
    CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 1, NULL, &id) == 0);
    sim_run(&s, 300);
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_acked == 5);
    CHECK(pm_net_route(&s.node[1].net, s.now, 4, &nh2, NULL) == 0 && nh2 != nh);
    s.node[nh].up = 1;                                     /* the node rejoins */
    sim_run(&s, 3000);
    CHECK(pm_net_neighbor_count(&s.node[1].net, s.now) == 2);
    CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 1, NULL, &id) == 0);
    sim_run(&s, 300);
    CHECK(pm_net_get_stats(&s.node[1].net)->cmd_acked == 6);
}

static void test_recovery_line(void) {
    sim_t s; sim_init(&s, 4, 17); sim_line(&s);
    uint8_t pl[1] = { 1 }; uint16_t id;
    pm_net_opts o = { 0, 0, 12000 };
    s.node[3].up = 0;
    CHECK(pm_net_send_cmd(&s.node[1].net, s.now, 0x40, 4, pl, 1, &o, &id) == 0);
    sim_run(&s, 3000);
    CHECK(s.node[1].cmd_done_n == 0);                      /* still retrying across the gap */
    s.node[3].up = 1;
    sim_run(&s, 4000);
    CHECK(s.node[1].cmd_done_n == 1 && s.node[1].cmd_result == PM_NET_CMD_ACKED);
    CHECK(sim_count(&s, 4, 1, id) == 1);
}

static int refuse_calls;
static int pol(void *c, const pm_header *h, const uint8_t *p, size_t l) { (void)c; (void)p; (void)l; refuse_calls++; return h->type != 0x55; }
static void test_policy_in_sim(void) {
    /* Relay 2 refuses type 0x55: node 3 never sees it; other types pass. */
    sim_t s; sim_init(&s, 3, 2); sim_line(&s);
    refuse_calls = 0;
    s.node[2].net.io.fwd_policy = pol;
    uint8_t pl[1] = { 1 };
    int a = pm_net_send(&s.node[1].net, s.now, 0x55, BCAST, pl, 1, NULL);
    int b = pm_net_send(&s.node[1].net, s.now, 0x56, BCAST, pl, 1, NULL);
    sim_run(&s, 200);
    CHECK(sim_count(&s, 3, 1, (uint16_t)a) == 0 && sim_count(&s, 3, 1, (uint16_t)b) == 1);
    CHECK(refuse_calls == 2);
}

/* ---------------------------------------------------------- allowed-link lists */

static void test_link_filter_unit(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 1, 0);
    uint8_t ids[3] = { 5, 7, 5 }, got[PM_NET_MAX_LINKS];
    CHECK(pm_net_get_links(&n, got, sizeof got) == 0);                    /* default: accept all */
    CHECK(pm_net_link_allowed(&n, 6));
    MSG(&n, 10, 6, 1, 1); CHECK(r.delivered == 1);
    pm_net_tick(&n, 10); CHECK(r.sent == 1);                              /* relayed once while unfiltered */
    CHECK(pm_net_set_links(&n, ids, 3) == 0);                             /* duplicates collapse */
    CHECK(pm_net_get_links(&n, got, sizeof got) == 2 && got[0] == 5 && got[1] == 7);
    CHECK(pm_net_neighbor_count(&n, 11) == 0);                            /* unlisted neighbour 6 removed at once */
    MSG(&n, 12, 6, 2, 1); MSG(&n, 13, 8, 3, 1);
    CHECK(r.delivered == 1); CHECK(pm_net_get_stats(&n)->rx_link_filtered == 2);
    CHECK(pm_net_neighbor_count(&n, 14) == 0);                            /* filtered frames never make neighbours */
    pm_net_tick(&n, 15); CHECK(r.sent == 1);                              /* ... and are not forwarded */
    MSG(&n, 16, 5, 4, 1); CHECK(r.delivered == 2); CHECK(pm_net_neighbor_count(&n, 17) == 1);
    /* a relayed frame is judged by its transmitter, not its origin */
    inject(&n, 18, 6, 7, 5, 1, 1, 4, 0, 2000, BCAST, BCAST, 0x20, 0);
    CHECK(r.delivered == 3);
    inject(&n, 19, 5, 6, 6, 1, 1, 4, 0, 2000, BCAST, BCAST, 0x20, 0);
    CHECK(r.delivered == 3); CHECK(pm_net_get_stats(&n)->rx_link_filtered == 3);
    /* the filtered copy left no duplicate state: the same message is new when heard from an allowed transmitter */
    inject(&n, 20, 5, 7, 6, 1, 1, 4, 0, 2000, BCAST, BCAST, 0x20, 0);
    CHECK(r.delivered == 4); CHECK(pm_net_get_stats(&n)->rx_dup == 0);
    CHECK(pm_net_set_links(&n, NULL, 0) == 0 && pm_net_get_links(&n, got, sizeof got) == 0);
    MSG(&n, 21, 6, 7, 1); CHECK(r.delivered == 5);                        /* empty list accepts all again */
    CHECK(pm_net_set_links(&n, ids, PM_NET_MAX_LINKS + 1) == PM_NET_E_ARG);
    ids[1] = 0; CHECK(pm_net_set_links(&n, ids, 2) == PM_NET_E_ARG);
    ids[1] = 240; CHECK(pm_net_set_links(&n, ids, 2) == PM_NET_E_ARG);
    CHECK(pm_net_get_links(&n, got, sizeof got) == 0);                    /* a rejected list changes nothing */
}

static void test_links_text(void) {
    uint8_t ids[PM_NET_MAX_LINKS];
    char txt[PM_NET_LINKS_TEXT_MAX];
    CHECK(pm_net_links_parse("all", ids, sizeof ids) == 0);
    CHECK(pm_net_links_parse(" ALL ", ids, sizeof ids) == 0);
    CHECK(pm_net_links_parse("", ids, sizeof ids) == 0);
    CHECK(pm_net_links_parse("2,3", ids, sizeof ids) == 2 && ids[0] == 2 && ids[1] == 3);
    CHECK(pm_net_links_parse(" 2 , 30,239 ", ids, sizeof ids) == 3 && ids[1] == 30 && ids[2] == 239);
    CHECK(pm_net_links_parse("4,4,4", ids, sizeof ids) == 1);
    CHECK(pm_net_links_parse("0", ids, sizeof ids) == PM_NET_E_ARG);
    CHECK(pm_net_links_parse("240", ids, sizeof ids) == PM_NET_E_ARG);
    CHECK(pm_net_links_parse("2,,3", ids, sizeof ids) == PM_NET_E_ARG);
    CHECK(pm_net_links_parse("2,", ids, sizeof ids) == PM_NET_E_ARG);
    CHECK(pm_net_links_parse("2 3", ids, sizeof ids) == PM_NET_E_ARG);
    CHECK(pm_net_links_parse("all,2", ids, sizeof ids) == PM_NET_E_ARG);
    CHECK(pm_net_links_parse("x", ids, sizeof ids) == PM_NET_E_ARG);
    CHECK(pm_net_links_parse("1,2,3", ids, 2) == PM_NET_E_ARG);              /* more than max */
    CHECK(pm_net_links_parse("00000002", ids, sizeof ids) == PM_NET_E_ARG);   /* over-long number */
    CHECK(pm_net_links_format(ids, 0, txt, sizeof txt) == 3 && !strcmp(txt, "all"));
    ids[0] = 2; ids[1] = 30; ids[2] = 239;
    CHECK(pm_net_links_format(ids, 3, txt, sizeof txt) == 8 && !strcmp(txt, "2,30,239"));
    CHECK(pm_net_links_format(ids, 3, txt, 8) == PM_NET_E_LEN);
    CHECK(pm_net_links_format(ids, 3, txt, 9) == 8);
    for (int i = 0; i < PM_NET_MAX_LINKS; i++) ids[i] = (uint8_t)(224 + i);
    CHECK(pm_net_links_format(ids, PM_NET_MAX_LINKS, txt, sizeof txt) == PM_NET_MAX_LINKS * 4 - 1);   /* longest form fits */
}

static void test_neighbor_report_unit(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 1, 0);
    pm_neighbor_report rep;
    pm_net_neighbor nb[4];
    CHECK(pm_net_neighbor_report(&n, 0, &rep) == 0 && rep.count == 0);
    /* RSSI EWMA: first sample seeds it, later samples move it by a quarter of the difference */
    pm_header h; uint8_t buf[PM_MAX_FRAME];
    memset(&h, 0, sizeof h);
    h.net_id = 1; h.type = 0x20; h.origin = 5; h.dst = BCAST; h.tx_node = 5; h.next_hop = BCAST; h.hop_limit = 4; h.lifetime_ms = 2000;
    h.origin_epoch = 1;
    int8_t rssis[4] = { -40, -80, -80, -80 };
    for (int i = 0; i < 4; i++) {
        h.seq = (uint16_t)(10 + i);
        int l = pm_frame_encode(&h, NULL, 0, buf, sizeof buf);
        pm_net_rx(&n, (uint32_t)(100 + i), buf, (size_t)l, rssis[i]);
    }
    CHECK(pm_net_neighbors(&n, 110, nb, 4) == 1);
    CHECK(nb[0].rssi_dbm == -80 && nb[0].rssi_ewma_dbm == -63);           /* -40, -50, -57.5, -63.1 dBm */
    /* a route learned through node 5 for a node two hops away */
    inject(&n, 120, 9, 5, 1, 1, 1, 4, 0, 2000, BCAST, BCAST, 0x20, 0);
    CHECK(pm_net_neighbor_report(&n, 150, &rep) == 2 && rep.count == 2);
    CHECK(rep.entry[0].node == 5 && rep.entry[0].hops == 1 && rep.entry[0].age_ms == 150 - 120);
    CHECK(rep.entry[0].pdr_q8 == 0);                                      /* no HELLO yet: unknown */
    CHECK(rep.entry[1].node == 9 && rep.entry[1].hops == 2 && rep.entry[1].rssi_ewma_dbm == -128 && rep.entry[1].pdr_q8 == 0);
    CHECK(rep.entry[1].age_ms == 30);
    /* HELLOs every 1000 ms give a PDR of 100 % -> 255 */
    for (int i = 0; i < 3; i++) {
        pm_hello hl; uint8_t pl[24]; memset(&hl, 0, sizeof hl); hl.role_bitmap = 1;
        int pn = pm_hello_encode(&hl, pl, sizeof pl);
        memset(&h, 0, sizeof h);
        h.net_id = 1; h.type = PM_T_HELLO; h.origin = 5; h.dst = BCAST; h.tx_node = 5; h.next_hop = BCAST; h.hop_limit = 1;
        h.lifetime_ms = 2000; h.origin_epoch = 1; h.seq = (uint16_t)(100 + i);
        int l = pm_frame_encode(&h, pl, (size_t)pn, buf, sizeof buf);
        pm_net_rx(&n, (uint32_t)(1000 + 1000 * i), buf, (size_t)l, -60);
    }
    CHECK(pm_net_neighbor_report(&n, 3500, &rep) >= 1 && rep.entry[0].node == 5 && rep.entry[0].pdr_q8 == 255);
    CHECK(rep.entry[0].age_ms == 500);
    /* the route to 9 expired with its next hop: the live neighbour list alone remains */
    CHECK(pm_net_neighbor_report(&n, 7000, &rep) == 0);
    /* a sent report is a STATE-class type 0x02 broadcast with the requested hop limit */
    pm_net m; rig_t q; rig_init(&m, &q, 3, 1, 0);
    MSG(&m, 1, 5, 1, 1);
    CHECK(pm_net_send_neighbor_report(&m, 2, 0) >= 0 && q.sent == 1);
    const uint8_t *p; pm_header sh; CHECK(pm_frame_decode(q.last_sent, q.last_len, &sh, &p) > 0);
    CHECK(sh.type == PM_T_NEIGHBOR_REPORT && sh.hop_limit == 4 && sh.lifetime_ms == 2000 && sh.dst == BCAST);
    CHECK(((sh.flags >> PM_F_CLASS_SHIFT) & 3u) == 1u);
    pm_neighbor_report dec; CHECK(pm_neighbor_report_decode(p, sh.payload_len, &dec) == 0);
    CHECK(dec.count == 1 && dec.entry[0].node == 5 && dec.entry[0].hops == 1);
    CHECK(pm_net_send_neighbor_report(&m, 3, 6) >= 0);
    pm_frame_decode(q.last_sent, q.last_len, &sh, &p); CHECK(sh.hop_limit == 6);
}

static void test_neighbor_report_capacity(void) {
    pm_net n; rig_t r; rig_init(&n, &r, 1, 1, 0);
    pm_neighbor_report rep;
    for (int i = 0; i < PM_NET_MAX_NEIGHBORS; i++) MSG(&n, 10, (uint8_t)(20 + i), 1, 1);
    for (int i = 0; i < 4; i++) inject(&n, 11, (uint8_t)(60 + i), 20, 1, 1, 1, 4, 0, 2000, BCAST, BCAST, 0x20, 0);
    CHECK(pm_net_neighbor_report(&n, 12, &rep) == PM_NR_MAX);             /* neighbours fill the report; routes are dropped */
    for (int i = 0; i < rep.count; i++) CHECK(rep.entry[i].hops == 1);
    uint8_t buf[1 + PM_NR_MAX * 6];
    CHECK(pm_neighbor_report_encode(&rep, buf, sizeof buf) == 97);
}

/* ---------------------------------------------------------- ring topology by link lists */

enum { B = 1, R1 = 2, R2 = 3, C = 4, F = 5, CAR = 6, UGV = 7 };

static void ring_links(sim_t *s) {
    /* every board hears every other (full mesh); the lists emulate distance */
    for (int a = 1; a <= 7; a++) for (int b = a + 1; b <= 7; b++) sim_link(s, a, b);
    const uint8_t lb[] = { R1, R2 }, l1[] = { B, C }, l2[] = { B, F }, lc[] = { R1, F, CAR, UGV }, lf[] = { R2, C };
    CHECK(pm_net_set_links(&s->node[B].net, lb, sizeof lb) == 0);
    CHECK(pm_net_set_links(&s->node[R1].net, l1, sizeof l1) == 0);
    CHECK(pm_net_set_links(&s->node[R2].net, l2, sizeof l2) == 0);
    CHECK(pm_net_set_links(&s->node[C].net, lc, sizeof lc) == 0);
    CHECK(pm_net_set_links(&s->node[F].net, lf, sizeof lf) == 0);
    /* neither vehicle relays: the car app sets forward = 0 and the UGV firmware has no relay. An
     * unfiltered vehicle that relayed would hear every board and bridge the ring through itself. */
    s->node[CAR].net.cfg.forward = 0;
    s->node[UGV].net.cfg.forward = 0;
}

/* Advance time while the nodes send a NEIGHBOR_REPORT (hop_limit 4) every 2 s, as the apps do. */
static uint32_t g_next_report;
static void ring_run(sim_t *s, uint32_t ms) {
    for (uint32_t t = 0; t < ms; t += 50) {
        if ((int32_t)(s->now - g_next_report) >= 0) {
            for (int i = 1; i <= 7; i++) if (s->node[i].up) pm_net_send_neighbor_report(&s->node[i].net, s->now, 4);
            g_next_report = s->now + 2000;
        }
        sim_run(s, 50);
    }
}

static int route_to(sim_t *s, int from, int dst, uint8_t *nh, uint8_t *hops) {
    return pm_net_route(&s->node[from].net, s->now, (uint8_t)dst, nh, hops);
}

static int report_has(sim_t *s, int at, int node, int hops) {
    pm_neighbor_report rep;
    pm_net_neighbor_report(&s->node[at].net, s->now, &rep);
    for (int i = 0; i < rep.count; i++) if (rep.entry[i].node == node && rep.entry[i].hops == hops) return 1;
    return 0;
}

static void test_ring_links_and_reroute(void) {
    sim_t s; sim_init(&s, 7, 31); ring_links(&s);
    g_next_report = s.now;
    ring_run(&s, 8000);
    pm_net_neighbor nb[8];
    /* only listed transmitters become neighbours */
    CHECK(pm_net_neighbors(&s.node[B].net, s.now, nb, 8) == 2);
    CHECK(pm_net_neighbor_count(&s.node[R1].net, s.now) == 2 && pm_net_neighbor_count(&s.node[R2].net, s.now) == 2);
    CHECK(pm_net_neighbor_count(&s.node[C].net, s.now) == 4 && pm_net_neighbor_count(&s.node[F].net, s.now) == 2);
    CHECK(pm_net_neighbor_count(&s.node[CAR].net, s.now) == 6);           /* "all": the car hears every board */
    CHECK(pm_net_get_stats(&s.node[B].net)->rx_link_filtered > 0);
    uint8_t nh, hops;
    CHECK(route_to(&s, B, C, &nh, &hops) == 0 && nh == R1 && hops == 2);  /* B - R1 - C */
    CHECK(route_to(&s, B, F, &nh, &hops) == 0 && nh == R2 && hops == 2);  /* B - R2 - F */
    CHECK(route_to(&s, C, B, &nh, &hops) == 0 && nh == R1 && hops == 2);
    CHECK(route_to(&s, F, B, &nh, &hops) == 0 && nh == R2 && hops == 2);
    CHECK(route_to(&s, C, F, &nh, &hops) == 0 && nh == F && hops == 1);   /* ring edge */
    CHECK(route_to(&s, C, CAR, &nh, &hops) == 0 && nh == CAR && hops == 1);   /* coordinator to vehicle stays direct */
    CHECK(route_to(&s, C, UGV, &nh, &hops) == 0 && nh == UGV && hops == 1);
    CHECK(report_has(&s, B, R1, 1) && report_has(&s, B, R2, 1) && report_has(&s, B, C, 2) && report_has(&s, B, F, 2));
    CHECK(!report_has(&s, B, C, 1) && !report_has(&s, B, CAR, 1));
    /* a command from the bridge side to the coordinator follows B - R1 - C */
    uint8_t pl[1] = { 1 }; uint16_t id;
    CHECK(pm_net_send_cmd(&s.node[B].net, s.now, 0x40, C, pl, 1, NULL, &id) == 0);
    ring_run(&s, 300);
    CHECK(s.node[B].cmd_done_n == 1 && s.node[B].cmd_result == PM_NET_CMD_ACKED);
    CHECK(pm_net_get_stats(&s.node[B].net)->cmd_retx == 0);
    CHECK(sim_count(&s, R2, B, id) == 0 && sim_count(&s, C, B, id) == 1);
    /* the bridge's own report reaches the far side of the ring through the relays */
    uint32_t air = s.air_tx; (void)air;
    int seq = pm_net_send_neighbor_report(&s.node[B].net, s.now, 4);
    ring_run(&s, 300);
    CHECK(sim_count(&s, C, B, (uint16_t)seq) == 1 && sim_count(&s, F, B, (uint16_t)seq) == 1);
    CHECK(sim_count(&s, CAR, B, (uint16_t)seq) == 1);                     /* three hops: B - R1 - C - car */

    /* relay R1 fails: B's route to C moves to the other side of the ring, 3 hops */
    uint32_t t0 = s.now;
    s.node[R1].up = 0;
    uint32_t moved = 0;
    while (s.now - t0 < 12000) {
        ring_run(&s, 50);
        if (route_to(&s, B, C, &nh, &hops) == 0 && nh == R2 && hops == 3) { moved = s.now - t0; break; }
    }
    CHECK(moved > 0);
    CHECK(moved <= (uint32_t)s.node[B].net.cfg.neighbor_timeout_ms + 2000u + 100u);  /* neighbour timeout + one report period */
    CHECK(route_to(&s, F, B, &nh, &hops) == 0 && nh == R2 && hops == 2);
    CHECK(pm_net_neighbor_count(&s.node[B].net, s.now) == 1);
    CHECK(report_has(&s, B, R2, 1) && !report_has(&s, B, R1, 1) && report_has(&s, B, C, 3));
    CHECK(route_to(&s, C, B, &nh, &hops) == 0 && nh == F && hops == 3);   /* C - F - R2 - B */
    CHECK(pm_net_send_cmd(&s.node[B].net, s.now, 0x40, C, pl, 1, NULL, &id) == 0);
    ring_run(&s, 400);
    CHECK(s.node[B].cmd_done_n == 2 && s.node[B].cmd_result == PM_NET_CMD_ACKED);
    CHECK(sim_count(&s, C, B, id) == 1);

    /* R1 returns: the shorter path is taken again */
    s.node[R1].up = 1;
    ring_run(&s, 8000);
    CHECK(route_to(&s, B, C, &nh, &hops) == 0 && nh == R1 && hops == 2);
    CHECK(pm_net_neighbor_count(&s.node[B].net, s.now) == 2);

    /* R2 fails instead: F reaches B around the other side (F - C - R1 - B) */
    s.node[R2].up = 0;
    ring_run(&s, 9000);
    CHECK(route_to(&s, F, B, &nh, &hops) == 0 && nh == C && hops == 3);
    CHECK(route_to(&s, B, C, &nh, &hops) == 0 && nh == R1 && hops == 2);
}

static void test_ring_changed_at_runtime(void) {
    /* clearing the lists restores the full mesh: every board becomes a direct neighbour */
    sim_t s; sim_init(&s, 7, 37); ring_links(&s);
    g_next_report = s.now;
    ring_run(&s, 6000);
    CHECK(pm_net_neighbor_count(&s.node[B].net, s.now) == 2);
    for (int i = 1; i <= 5; i++) pm_net_set_links(&s.node[i].net, NULL, 0);
    ring_run(&s, 6000);
    CHECK(pm_net_neighbor_count(&s.node[B].net, s.now) == 6);
    uint8_t nh, hops;
    CHECK(route_to(&s, B, C, &nh, &hops) == 0 && nh == C && hops == 1);
}

static void test_bridge_helpers(void) {
    uint8_t frame[PM_MAX_FRAME], out[PM_SERIAL_WIRE_MAX(PM_BRIDGE_ENV_LEN + PM_MAX_FRAME)];
    pm_header h; memset(&h, 0, sizeof h);
    h.net_id = 1; h.type = 0x20; h.origin = 4; h.dst = BCAST; h.tx_node = 4; h.next_hop = BCAST; h.hop_limit = 4; h.lifetime_ms = 500;
    uint8_t pl[5] = { 1, 2, 3, 4, 5 };
    int fl = pm_frame_encode(&h, pl, 5, frame, sizeof frame);
    const uint8_t mac[6] = { 0x10, 0x20, 0x30, 0x40, 0x50, 0x60 };
    int n = pm_net_bridge_pack_frame(123456789u, 321, mac, -71, 6, frame, (size_t)fl, out, sizeof out);
    CHECK(n > 0 && out[n - 1] == 0);
    uint8_t lt, fg, pay[PM_SERIAL_MAX_PAYLOAD];
    int pn = pm_serial_decode(out, (size_t)n, &lt, &fg, pay, sizeof pay);
    CHECK(pn == (int)PM_BRIDGE_ENV_LEN + fl && lt == PM_LINK_MESH_FRAME);
    uint32_t t; uint16_t q; uint8_t m[6], ch; int8_t rssi; const uint8_t *f;
    int ul = pm_net_bridge_unpack_frame(pay, (size_t)pn, &t, &q, m, &rssi, &ch, &f);
    CHECK(ul == fl && t == 123456789u && q == 321 && rssi == -71 && ch == 6 && memcmp(m, mac, 6) == 0 && memcmp(f, frame, (size_t)fl) == 0);
    CHECK(pm_net_bridge_unpack_frame(pay, 5, &t, &q, m, &rssi, &ch, &f) == PM_E_SHORT);
    CHECK(pm_net_bridge_unpack_frame(pay, (size_t)pn - 1, &t, &q, m, &rssi, &ch, &f) == PM_E_LEN);
    pm_net_telemetry a = { 7, 2, 11, 3, 4000, 10, 2, 8, 5, 9, 1 }, b; uint8_t tb[PM_TELEMETRY_LEN];
    CHECK(pm_net_telemetry_encode(&a, tb, sizeof tb) == (int)PM_TELEMETRY_LEN);
    CHECK(pm_net_telemetry_decode(tb, sizeof tb, &b) == PM_OK && memcmp(&a, &b, sizeof a) == 0);
    CHECK(pm_net_telemetry_decode(tb, 5, &b) == PM_E_LEN);
}

int main(void) {
    test_dedup_window(); test_dedup_table_eviction(); test_header_checks(); test_hop_limit_unit();
    test_age_accumulates_and_expires(); test_policy_and_relay_off(); test_send_api(); test_cmd_slots_full();
    test_line_relay_and_hop_limit(); test_no_duplicate_delivery(); test_neighbor_table(); test_pdr_with_loss();
    test_command_ack_line(); test_command_lossy_exactly_once(); test_lost_ack_reacked_not_redelivered();
    test_command_expiry_and_backoff(); test_recovery_diamond(); test_recovery_line(); test_policy_in_sim();
    test_link_filter_unit(); test_links_text(); test_neighbor_report_unit(); test_neighbor_report_capacity();
    test_ring_links_and_reroute(); test_ring_changed_at_runtime();
    test_bridge_helpers();
    printf("pm_net: %d checks, %d failed\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
