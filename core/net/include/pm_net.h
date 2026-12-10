/* pm_net: portable ProxiMesh mesh layer (C99, no dynamic allocation).
 *
 * Duplicate suppression, hop limit and expiry (IF-WIRE 4.1, 4.10), a HELLO
 * neighbour table, flooding with a policy hook, reverse-path unicast and a
 * command/ACK manager (IF-WIRE 4.6). Time and I/O are injected: the library
 * never reads a clock, touches a radio or allocates. Single-threaded: call
 * pm_net_rx / pm_net_tick / pm_net_send from one task.
 *
 * Typical use:
 *     static pm_net net;
 *     pm_net_cfg cfg; pm_net_cfg_default(&cfg);
 *     cfg.node_id = 7; cfg.role_bitmap = PM_NET_ROLE_RELAY; cfg.forward = 1;
 *     pm_net_io io = { my_send, my_random, my_deliver, NULL, my_cmd_done, ctx };
 *     pm_net_init(&net, &cfg, &io, now_ms);
 *     ...radio receive:  pm_net_rx(&net, now_ms, frame, len, rssi);
 *     ...every <= 10 ms: pm_net_tick(&net, now_ms);
 *     ...application:    pm_net_send(&net, now_ms, type, PM_NODE_BROADCAST, payload, n, NULL);
 *
 * Link filter: pm_net_set_links restricts which transmitters (header tx_node)
 * this node accepts at the link layer; the default empty list accepts all.
 *
 * Addressing: dst 255 = all nodes, 254 = coordinator role (anycast, delivered
 * to nodes whose role_bitmap has PM_NET_ROLE_COORDINATOR), 1..239 = one node.
 * All radio transmissions are broadcasts; header next_hop selects the intended
 * forwarder for unicast. Time arguments are uint32 milliseconds and may wrap.
 */
#ifndef PM_NET_H
#define PM_NET_H

#include <stddef.h>
#include <stdint.h>

#include "pm_wire.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Static capacities (compile-time, override with -D). */
#ifndef PM_NET_MAX_ORIGINS
#define PM_NET_MAX_ORIGINS 16 /* dedup entries: one per origin node */
#endif
#ifndef PM_NET_MAX_NEIGHBORS
#define PM_NET_MAX_NEIGHBORS 16
#endif
#ifndef PM_NET_MAX_ROUTES
#define PM_NET_MAX_ROUTES 16
#endif
#ifndef PM_NET_FWD_QUEUE
#define PM_NET_FWD_QUEUE 8 /* frames waiting for their forwarding jitter */
#endif
#ifndef PM_NET_MAX_PENDING
#define PM_NET_MAX_PENDING 4 /* commands awaiting ACK */
#endif
#define PM_NET_RETX_CACHE 8
#ifndef PM_NET_MAX_LINKS
#define PM_NET_MAX_LINKS 16 /* allowed-link list capacity */
#endif

/* Role bitmap carried in HELLO (bit assignment is local to this library until
 * IF-WIRE fixes one). */
#define PM_NET_ROLE_RELAY 0x01u
#define PM_NET_ROLE_BRIDGE 0x02u
#define PM_NET_ROLE_COORDINATOR 0x04u
#define PM_NET_ROLE_CAR 0x08u
#define PM_NET_ROLE_UGV_LINK 0x10u
#define PM_NET_ROLE_REFERENCE 0x20u

/* Diagnostic message type used by the node app (ping / test traffic). It is
 * outside the IF-WIRE 4.2 registry; the core forwards unknown types. */
#define PM_NET_T_PING 0x7Eu

/* Errors (negative) from send calls. */
#define PM_NET_E_ARG (-1)
#define PM_NET_E_LEN (-2)
#define PM_NET_E_BUSY (-3) /* no free command slot */
#define PM_NET_E_RADIO (-4)

/* cmd_done results */
#define PM_NET_CMD_ACKED 0
#define PM_NET_CMD_EXPIRED 1

/* ACK status written by the core when it auto-acknowledges a delivered command. */
#define PM_NET_ACK_OK 0

typedef struct {
    uint8_t node_id;     /* 1..239 */
    uint8_t net_id;      /* frames with another net_id are dropped */
    uint8_t epoch;       /* boot counter, persisted by the caller, wraps */
    uint8_t role_bitmap; /* PM_NET_ROLE_* */
    uint8_t channel;     /* reported in HELLO only */
    uint8_t forward;     /* non-zero: relay frames for other nodes */
    uint8_t battery_pct; /* reported in HELLO, 255 = unknown */
    uint8_t default_hop_limit;      /* default 4 */
    uint16_t default_lifetime_ms;   /* default 2000 */
    uint16_t hello_period_ms;       /* default 1000, +0..10% jitter */
    uint16_t neighbor_timeout_ms;   /* default 3500 */
    uint16_t fwd_jitter_ms;         /* forward delay 0..jitter, default 6 */
    uint16_t cmd_retry_ms;          /* first retransmit delay, default 150, doubles */
    uint16_t fw_version;            /* major<<8 | minor, reported in HELLO */
} pm_net_cfg;

typedef struct {
    /* Transmit one frame as a radio broadcast. Return 0 on success. Required. */
    int (*send)(void *ctx, const uint8_t *frame, size_t len);
    /* 32 random bits (sequence start, jitter). NULL = deterministic, no jitter. */
    uint32_t (*random)(void *ctx);
    /* A frame for this node (dst match, broadcast, or coordinator anycast).
     * HELLO and ACK frames are consumed internally and not delivered. */
    void (*deliver)(void *ctx, const pm_header *h, const uint8_t *payload, size_t len);
    /* Flooding policy: return non-zero to forward. NULL = forward everything.
     * Called once per frame, only when the hop limit would still allow it. */
    int (*fwd_policy)(void *ctx, const pm_header *h, const uint8_t *payload, size_t len);
    /* A command sent with pm_net_send_cmd finished: PM_NET_CMD_ACKED or _EXPIRED. */
    void (*cmd_done)(void *ctx, uint16_t cmd_id, int result, uint8_t ack_status);
    void *ctx;
} pm_net_io;

typedef struct {
    uint32_t rx_frames;     /* frames passed to pm_net_rx */
    uint32_t rx_bad;        /* decode failure or invalid header */
    uint32_t rx_wrong_net;
    uint32_t rx_own;        /* our own origin or tx_node echoed back */
    uint32_t rx_link_filtered; /* tx_node not in the allowed-link list */
    uint32_t rx_expired;    /* age >= lifetime */
    uint32_t rx_not_for_me; /* unicast aimed at another next_hop */
    uint32_t rx_dup;        /* duplicate or stale (dropped) */
    uint32_t rx_retx_passed;/* retransmitted duplicate let through for forwarding / re-ACK */
    uint32_t delivered;
    uint32_t fwd_queued;
    uint32_t fwd_sent;
    uint32_t fwd_hop_limit; /* not forwarded because the hop limit was reached */
    uint32_t fwd_policy_drop;
    uint32_t fwd_queue_full;
    uint32_t fwd_expired;   /* expired while waiting to be forwarded */
    uint32_t fwd_no_relay;  /* forwarding disabled on this node */
    uint32_t tx_sent;       /* all radio transmissions, including forwards */
    uint32_t tx_fail;
    uint32_t hello_tx;
    uint32_t hello_rx;
    uint32_t cmd_sent, cmd_retx, cmd_acked, cmd_expired;
    uint32_t acks_sent;
} pm_net_stats;

typedef struct {
    uint8_t node_id, role_bitmap, battery_pct;
    uint16_t fw_version;
    int8_t rssi_dbm;      /* last frame heard directly from this node */
    int8_t rssi_ewma_dbm; /* smoothed over received frames (alpha 1/4); -128 if no sample */
    uint32_t last_heard_ms;
    uint32_t hello_count;
    uint8_t pdr_pct;      /* HELLO delivery ratio over the last <=16 periods */
} pm_net_neighbor;

typedef struct {
    uint8_t flags;        /* class bits (PM_F_CLASS_SHIFT) and PM_F_GATED only */
    uint8_t hop_limit;    /* 0 = cfg default */
    uint16_t lifetime_ms; /* 0 = cfg default */
} pm_net_opts;

/* ---- private state (exposed only so the caller can allocate it statically) ---- */
typedef struct { uint8_t used, origin, epoch; uint16_t hi; uint64_t window; uint32_t last_ms; } pm_net_origin;
typedef struct {
    uint8_t used, node_id, role_bitmap, battery_pct;
    uint16_t fw_version, pdr_bits;
    uint8_t pdr_len, rssi_valid;
    int8_t rssi_dbm;
    int16_t rssi_x8; /* RSSI EWMA in 1/8 dB */
    uint32_t last_heard_ms, last_hello_ms, hello_count;
} pm_net_nbr;
typedef struct { uint8_t used, origin, next_hop, hops; uint32_t t_ms; } pm_net_rt;
typedef struct { uint8_t used, origin, epoch; uint16_t seq; uint32_t t_ms; } pm_net_retx;
typedef struct {
    uint8_t used;
    pm_header h;
    uint8_t payload[PM_MAX_PAYLOAD];
    uint32_t rx_ms, due_ms;
} pm_net_fwd;
typedef struct {
    uint8_t used, retx_n;
    pm_header h;
    uint8_t payload[PM_MAX_PAYLOAD];
    uint32_t created_ms, next_ms, backoff_ms;
} pm_net_pending;

typedef struct pm_net {
    pm_net_cfg cfg;
    pm_net_io io;
    pm_net_stats stats;
    uint32_t start_ms, next_hello_ms;
    uint16_t seq;
    uint8_t retx_next, link_n;
    uint8_t links[PM_NET_MAX_LINKS]; /* allowed tx_node values; link_n == 0 accepts every transmitter */
    pm_net_origin origins[PM_NET_MAX_ORIGINS];
    pm_net_nbr nbrs[PM_NET_MAX_NEIGHBORS];
    pm_net_rt routes[PM_NET_MAX_ROUTES];
    pm_net_retx retx[PM_NET_RETX_CACHE];
    pm_net_fwd fwd[PM_NET_FWD_QUEUE];
    pm_net_pending pending[PM_NET_MAX_PENDING];
} pm_net;

/* ---- API ---- */

/* Fill cfg with the documented defaults (node_id 0: caller must set it). */
void pm_net_cfg_default(pm_net_cfg *cfg);

/* Returns 0, or PM_NET_E_ARG for a bad node_id or missing send callback. */
int pm_net_init(pm_net *n, const pm_net_cfg *cfg, const pm_net_io *io, uint32_t now_ms);

/* Process one received radio frame. rssi_dbm: -128 if unknown. */
void pm_net_rx(pm_net *n, uint32_t now_ms, const uint8_t *frame, size_t len, int8_t rssi_dbm);

/* Timers: HELLO, neighbour expiry, forwarding jitter queue, command retries.
 * Call at least every 10 ms. */
void pm_net_tick(pm_net *n, uint32_t now_ms);

/* Send a message from this node. dst 255 floods; 254 anycasts to the
 * coordinator role; 1..239 is unicast (reverse-path next hop when known,
 * otherwise flooded). opts may be NULL. Returns the sequence number (>= 0) or
 * a PM_NET_E_* code. */
int pm_net_send(pm_net *n, uint32_t now_ms, uint8_t type, uint8_t dst,
                const uint8_t *payload, size_t len, const pm_net_opts *opts);

/* Like pm_net_send for a unicast command with end-to-end ACK. The receiver
 * delivers it at most once and ACKs automatically; this node retransmits
 * (same seq, IS_RETX, flooded) with doubling backoff until ACK or until the
 * lifetime expires, then calls cmd_done. *cmd_id is the sequence number. */
int pm_net_send_cmd(pm_net *n, uint32_t now_ms, uint8_t type, uint8_t dst,
                    const uint8_t *payload, size_t len, const pm_net_opts *opts,
                    uint16_t *cmd_id);

void pm_net_set_battery(pm_net *n, uint8_t pct);

/* Live neighbours (heard within neighbor_timeout_ms). Returns the number written. */
size_t pm_net_neighbors(const pm_net *n, uint32_t now_ms, pm_net_neighbor *out, size_t max);
size_t pm_net_neighbor_count(const pm_net *n, uint32_t now_ms);

/* Allowed-link list: only frames whose header tx_node (the transmitter of this
 * hop) is listed are processed; all others are dropped before any neighbour,
 * route or duplicate bookkeeping and counted in rx_link_filtered. count 0
 * (the initial state) accepts every transmitter. Neighbours and routes via
 * transmitters that are no longer allowed are removed at once. Returns 0, or
 * PM_NET_E_ARG for count > PM_NET_MAX_LINKS or an id outside 1..239. */
int pm_net_set_links(pm_net *n, const uint8_t *ids, size_t count);
/* Copies up to max ids; returns the number in the list (0 = accept all). */
size_t pm_net_get_links(const pm_net *n, uint8_t *out, size_t max);
/* Non-zero if a frame transmitted by tx_node would be accepted. */
int pm_net_link_allowed(const pm_net *n, uint8_t tx_node);

/* Text form of the list, as stored in NVS and typed on a console: "all" (or empty) for no
 * filter, otherwise comma-separated decimal node ids such as "2,3". Parsing returns the
 * number of ids written to ids (max entries at most; 0 for "all") or PM_NET_E_ARG for a
 * malformed or out-of-range item, a duplicate-free overflow, or more than max ids. Spaces
 * around items are ignored. Formatting needs PM_NET_LINKS_TEXT_MAX bytes at most and returns
 * the string length or PM_NET_E_LEN if cap is too small. */
#define PM_NET_LINKS_TEXT_MAX (PM_NET_MAX_LINKS * 4 + 1)
int pm_net_links_parse(const char *text, uint8_t *ids, size_t max);
int pm_net_links_format(const uint8_t *ids, size_t count, char *out, size_t cap);

/* Apps send a NEIGHBOR_REPORT every PM_NET_REPORT_PERIOD_MS with this hop limit, so a
 * report from any node reaches the bridge through relays. */
#define PM_NET_REPORT_PERIOD_MS 2000u
#define PM_NET_REPORT_HOP_LIMIT 4u

/* Fill a NEIGHBOR_REPORT: live neighbours first (hops 1, smoothed RSSI, PDR from the
 * HELLO window as q8 with 0 = unknown, age since last heard), then routing-table
 * entries for other reachable nodes (hops >= 2, RSSI and PDR unknown), up to
 * PM_NR_MAX entries in total. Returns the entry count. */
int pm_net_neighbor_report(const pm_net *n, uint32_t now_ms, pm_neighbor_report *out);
/* Build the report and broadcast it as a STATE-class NEIGHBOR_REPORT with the
 * given hop_limit (0 = 4) and a 2000 ms lifetime. Returns the sequence number
 * (>= 0) or a PM_NET_E_* code. */
int pm_net_send_neighbor_report(pm_net *n, uint32_t now_ms, uint8_t hop_limit);

/* Reverse-path lookup: 0 and *next_hop / *hops if dst is reachable, else -1. */
int pm_net_route(const pm_net *n, uint32_t now_ms, uint8_t dst, uint8_t *next_hop, uint8_t *hops);

const pm_net_stats *pm_net_get_stats(const pm_net *n);

/* ---- Host bridge helpers (IF-WIRE 4.7 envelope + serial framing) ---- */

#define PM_BRIDGE_ENV_LEN 15u /* rx_time_us u32, queue_delay_us u16, src_mac 6, rssi i8, channel u8, frame_len u8 */

/* Wrap one received mesh frame as a MESH_FRAME serial record. Returns the
 * number of bytes written to out (including the 0x00 delimiter) or a negative
 * PM_E_* code. out needs PM_SERIAL_WIRE_MAX(PM_BRIDGE_ENV_LEN + frame_len). */
int pm_net_bridge_pack_frame(uint32_t rx_time_us, uint16_t queue_delay_us, const uint8_t src_mac[6],
                             int8_t rssi_dbm, uint8_t channel, const uint8_t *frame, size_t frame_len,
                             uint8_t *out, size_t cap);
/* Parse a MESH_FRAME payload (the inverse of the envelope above). Returns the
 * mesh frame length and sets *frame to point into payload, or a negative code. */
int pm_net_bridge_unpack_frame(const uint8_t *payload, size_t len, uint32_t *rx_time_us,
                               uint16_t *queue_delay_us, uint8_t src_mac[6], int8_t *rssi_dbm,
                               uint8_t *channel, const uint8_t **frame);

/* HOST_TELEMETRY payload, 32 bytes little-endian:
 *   node_id u8, role_bitmap u8, channel u8, neighbor_count u8, uptime_s u32,
 *   rx_frames u32, rx_dup u32, delivered u32, fwd_sent u32, tx_sent u32,
 *   radio_rx_drop u32 */
#define PM_TELEMETRY_LEN 32u
typedef struct {
    uint8_t node_id, role_bitmap, channel, neighbor_count;
    uint32_t uptime_s, rx_frames, rx_dup, delivered, fwd_sent, tx_sent, radio_rx_drop;
} pm_net_telemetry;
int pm_net_telemetry_encode(const pm_net_telemetry *t, uint8_t *out, size_t cap);
int pm_net_telemetry_decode(const uint8_t *in, size_t len, pm_net_telemetry *t);

#ifdef __cplusplus
}
#endif
#endif
