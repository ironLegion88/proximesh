/* Host bridge helpers: IF-WIRE 4.7 envelope and HOST_TELEMETRY. */
#include <string.h>

#include "pm_net.h"

static void put32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }
static uint32_t get32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

int pm_net_bridge_pack_frame(uint32_t rx_time_us, uint16_t queue_delay_us, const uint8_t src_mac[6],
                             int8_t rssi_dbm, uint8_t channel, const uint8_t *frame, size_t frame_len,
                             uint8_t *out, size_t cap) {
    uint8_t env[PM_BRIDGE_ENV_LEN + PM_MAX_FRAME];
    if (frame_len > PM_MAX_FRAME) return PM_E_LEN;
    put32(env, rx_time_us);
    env[4] = (uint8_t)queue_delay_us; env[5] = (uint8_t)(queue_delay_us >> 8);
    memcpy(env + 6, src_mac, 6);
    env[12] = (uint8_t)rssi_dbm;
    env[13] = channel;
    env[14] = (uint8_t)frame_len;
    memcpy(env + PM_BRIDGE_ENV_LEN, frame, frame_len);
    return pm_serial_encode(PM_LINK_MESH_FRAME, 0, env, PM_BRIDGE_ENV_LEN + frame_len, out, cap);
}

int pm_net_bridge_unpack_frame(const uint8_t *p, size_t len, uint32_t *rx_time_us, uint16_t *queue_delay_us,
                               uint8_t src_mac[6], int8_t *rssi_dbm, uint8_t *channel, const uint8_t **frame) {
    if (len < PM_BRIDGE_ENV_LEN) return PM_E_SHORT;
    if (len != PM_BRIDGE_ENV_LEN + (size_t)p[14]) return PM_E_LEN;
    *rx_time_us = get32(p);
    *queue_delay_us = (uint16_t)(p[4] | p[5] << 8);
    memcpy(src_mac, p + 6, 6);
    *rssi_dbm = (int8_t)p[12];
    *channel = p[13];
    *frame = p + PM_BRIDGE_ENV_LEN;
    return p[14];
}

int pm_net_telemetry_encode(const pm_net_telemetry *t, uint8_t *out, size_t cap) {
    if (cap < PM_TELEMETRY_LEN) return PM_E_SHORT;
    out[0] = t->node_id; out[1] = t->role_bitmap; out[2] = t->channel; out[3] = t->neighbor_count;
    put32(out + 4, t->uptime_s); put32(out + 8, t->rx_frames); put32(out + 12, t->rx_dup);
    put32(out + 16, t->delivered); put32(out + 20, t->fwd_sent); put32(out + 24, t->tx_sent);
    put32(out + 28, t->radio_rx_drop);
    return (int)PM_TELEMETRY_LEN;
}

int pm_net_telemetry_decode(const uint8_t *in, size_t len, pm_net_telemetry *t) {
    if (len != PM_TELEMETRY_LEN) return PM_E_LEN;
    t->node_id = in[0]; t->role_bitmap = in[1]; t->channel = in[2]; t->neighbor_count = in[3];
    t->uptime_s = get32(in + 4); t->rx_frames = get32(in + 8); t->rx_dup = get32(in + 12);
    t->delivered = get32(in + 16); t->fwd_sent = get32(in + 20); t->tx_sent = get32(in + 24);
    t->radio_rx_drop = get32(in + 28);
    return PM_OK;
}
