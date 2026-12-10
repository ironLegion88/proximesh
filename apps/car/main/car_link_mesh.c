/* Coordinator link over the ESP-NOW mesh (pm_net + pm_espnow) and the zone client
 * (core/coord pm_client, through logic/car_coord).
 *
 * A mesh task owns pm_net: it drains the radio queue, ticks pm_net and the client at
 * least every 10 ms and sends the client's REQUEST / RENEW / RELEASE frames to the
 * coordinator. Decoded frames feed the run_enable watchdog (safety.c) and the route
 * progress (nav.c) from that task. The control task reads the link state and reports
 * state machine events; a mutex serialises access to the client.
 * When the car is its own position estimator (uwb.h), the task also hands nav's ROUTE_1D
 * estimate to the client every CAR_POS_PERIOD_MS and broadcasts it as POSITION_EST.
 * A COMMAND STOP for every node or for the car (emergency stop) drops nSLEEP and expires
 * run_enable from this task at once, latches FAULT_ESTOP, sets STOP and disarms: the car
 * moves again only after an operator `arm` and a fresh run_enable from the coordinator.
 *
 * NVS namespace "proximesh" (shared with pm_espnow and the node app): node_id (default
 * DEMO_CAR_ID), channel (default 1), net_id (default 1), epoch (incremented at boot).
 */
#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "car_config.h"
#include "car_coord.h"
#include "car_ctl.h"
#include "car_link.h"
#include "demo_registration.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nav.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "pm_espnow.h"
#include "pm_net.h"
#include "safety.h"
#include "uwb.h"

#define ZONE_HOP_LIMIT 6 /* IF-WIRE 4.2: zone messages */
#define POS_HOP_LIMIT 4    /* POSITION_EST: STATE class, as the other position publishers */
#define POS_LIFETIME_MS 500
#define CAR_NET_FW_VERSION 0x0002u /* 0.2, reported in HELLO */

static const char *TAG = "car_link";
static SemaphoreHandle_t s_mx;
static car_coord_t s_k;
static pm_net s_net;
static bool s_up;
static uint8_t s_node_id, s_net_id, s_epoch;
static uint32_t s_rx_delay_ms;
static volatile uint32_t s_feeds, s_feed_late, s_withdrawn, s_send_fail, s_nbrs;
static volatile uint32_t s_pos_tx, s_pos_fail;
static uint8_t s_pos_seq;
static pm_stop_t s_last_stop; /* the latest STOP taken; written by the mesh task only */
static volatile uint32_t s_last_stop_ms;
static int s_links_pend = -1; /* pm_net is owned by the mesh task: a new link list waits here (under lock) */
static uint8_t s_links_pend_ids[PM_NET_MAX_LINKS];

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }
static void lock(void) { xSemaphoreTake(s_mx, portMAX_DELAY); }
static void unlock(void) { xSemaphoreGive(s_mx); }

static uint8_t nvs_u8(nvs_handle_t h, const char *key, uint8_t def) {
    uint8_t v;
    return nvs_get_u8(h, key, &v) == ESP_OK ? v : def;
}

static void load_cfg(void) {
    nvs_handle_t h;
    s_node_id = DEMO_CAR_ID;
    s_net_id = 1;
    s_epoch = 1;
    if (nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) return;
    uint8_t id = nvs_u8(h, "node_id", DEMO_CAR_ID);
    if (id >= 1 && id <= 239) s_node_id = id;
    s_net_id = nvs_u8(h, "net_id", 1);
    s_epoch = (uint8_t)(nvs_u8(h, "epoch", 0) + 1); /* receivers reset duplicate tracking on a new epoch */
    nvs_set_u8(h, "epoch", s_epoch);
    nvs_commit(h);
    nvs_close(h);
}

int car_link_cfg_set(const char *key, long v) {
    if (!strcmp(key, "channel"))
        return (v >= 1 && v <= 13 && pm_espnow_nvs_set_channel((uint8_t)v) == ESP_OK) ? 0 : -1;
    if (strcmp(key, "node_id") || v < 1 || v > 239) return -1;
    nvs_handle_t h;
    if (nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) return -1;
    esp_err_t e = nvs_set_u8(h, "node_id", (uint8_t)v);
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e == ESP_OK ? 0 : -1;
}

/* ---------------------------------------------------------------- mesh task */

static int io_send(void *ctx, const uint8_t *f, size_t n) { (void)ctx; return pm_espnow_send(f, n); }
static uint32_t io_random(void *ctx) { (void)ctx; return esp_random(); }

/* Emergency stop: drivers off and run_enable gone before anything else, then the latch. */
static void estop(const pm_stop_t *st, uint32_t now) {
    safety_expire_now();       /* nSLEEP low now; 'report' times the halt from here */
    safety_fault(FAULT_ESTOP); /* no driver enable until an arm clears it */
    g_ctl.stop_cmd = true;     /* state machine: STOPPED, or STOPPED_IN_ZONE inside the zone */
    car_disarm();
    s_last_stop = *st;
    s_last_stop_ms = now;
    ESP_LOGW(TAG, "EMERGENCY STOP from node %u (cmd %04x, reason %s, %u hops, age %u ms): drivers off, disarmed; "
             "'arm' after the coordinator resumes", (unsigned)st->origin, (unsigned)st->command_id,
             pm_stop_reason_name(st->reason), (unsigned)st->hop_count, (unsigned)st->age_ms);
}

static void io_deliver(void *ctx, const pm_header *h, const uint8_t *p, size_t n) {
    (void)ctx;
    car_coord_act_t a;
    uint32_t now = now_ms();
    lock();
    car_coord_on_frame(&s_k, now, h, s_rx_delay_ms, p, n, &a);
    unlock();
    if (a.estop == PM_STOP_NEW) {
        estop(&a.stop, now);
        return;
    }
    if (a.feed_run) {
        if (safety_feed_run_enable(CAR_T_CTL_MS, a.wire_age_ms, a.u_ms)) s_feeds++;
        else s_feed_late++; /* age + u >= T_ctl: run_enable expired instead */
    } else if (a.stop_run) {
        safety_expire_now();
        s_withdrawn++;
    }
    if (a.pos) nav_on_position(a.pos_s_m, a.pos_age_ms);
}

/* Tick the client and send what it queued. Encoding and sending happen outside the lock. */
static void flush(uint32_t now) {
    pm_client_out_t out[PM_CLIENT_OUTBOX];
    int k = 0;
    lock();
    pm_client_tick(&s_k.cl, now);
    while (k < PM_CLIENT_OUTBOX && pm_client_pop(&s_k.cl, &out[k])) k++;
    unlock();
    for (int i = 0; i < k; i++) {
        const pm_client_out_t *o = &out[i];
        uint8_t p[PM_MAX_PAYLOAD];
        int n = PM_E_KIND;
        if (o->type == PM_T_ZONE_REQUEST) n = pm_zone_request_encode(&o->u.request, p, sizeof p);
        else if (o->type == PM_T_ZONE_RENEW) n = pm_zone_renew_encode(&o->u.renew, p, sizeof p);
        else if (o->type == PM_T_ZONE_RELEASE) n = pm_zone_release_encode(&o->u.release, p, sizeof p);
        pm_net_opts opts = {0 /* CONTROL */, ZONE_HOP_LIMIT, o->lifetime_ms};
        if (n < 0 || pm_net_send(&s_net, now, o->type, o->dst, p, (size_t)n, &opts) < 0) s_send_fail++;
    }
}

/* Own ROUTE_1D estimate from nav: into the zone client (entry rule, REQUEST pose), then out as
 * POSITION_EST for the coordinator. Before the start mark nav has no estimate: LOST. */
static void publish_own(uint32_t now) {
    nav_state_t n;
    nav_get(&n);
    uint8_t st = n.est_ms ? (uint8_t)n.fusion : PM_STATE_LOST;
    if (st > PM_STATE_VALID) st = PM_STATE_LOST;
    uint32_t acq = n.est_ms && !pm_time_ge(n.est_ms, now + 1u) ? n.est_ms : now; /* never in the future */
    int32_t s_mm = (int32_t)lroundf(n.s_est_m * 1000.0f);
    float sig = n.sigma_s_m * 1000.0f;
    uint32_t sig_mm = (sig >= 0.0f && sig < 4.0e9f) ? (uint32_t)lroundf(sig) : 0xFFFFFFFFu;
    lock();
    car_coord_own_pose(&s_k, st, s_mm, acq);
    unlock();
    pm_position_est m;
    memset(&m, 0, sizeof m);
    m.count = 1;
    car_coord_pose_rec(&s_k.cfg, st, s_mm, sig_mm, (now - acq) * 1000u, s_pos_seq++, &m.rec[0]);
    uint8_t p[PM_MAX_PAYLOAD];
    int len = pm_position_est_encode(&m, p, sizeof p);
    pm_net_opts o = {1u << PM_F_CLASS_SHIFT /* STATE */, POS_HOP_LIMIT, POS_LIFETIME_MS};
    if (len < 0 || pm_net_send(&s_net, now, PM_T_POSITION_EST, PM_NODE_BROADCAST, p, (size_t)len, &o) < 0)
        s_pos_fail++;
    else
        s_pos_tx++;
}

/* Applies the allowed-link list stored in NVS. Call only where nothing else touches pm_net. */
static void links_apply_stored(void) {
    char text[PM_ESPNOW_LINKS_MAX];
    uint8_t ids[PM_NET_MAX_LINKS];
    pm_espnow_nvs_get_links(text, sizeof text);
    int k = pm_net_links_parse(text, ids, PM_NET_MAX_LINKS);
    if (k < 0 || pm_net_set_links(&s_net, ids, (size_t)k) != 0)
        ESP_LOGW(TAG, "stored links '%s' invalid, accepting all transmitters", text);
}

static void links_apply_pending(void) {
    uint8_t ids[PM_NET_MAX_LINKS];
    int k;
    lock();
    k = s_links_pend;
    if (k >= 0) memcpy(ids, s_links_pend_ids, sizeof ids);
    s_links_pend = -1;
    unlock();
    if (k >= 0) pm_net_set_links(&s_net, ids, (size_t)k);
}

static void mesh_task(void *arg) {
    (void)arg;
    bool wdt = esp_task_wdt_add(NULL) == ESP_OK; /* a hung link resets the chip; nSLEEP stays low */
    uint32_t next_nbrs = 0, next_pos = 0, next_report = now_ms() + PM_NET_REPORT_PERIOD_MS;
    pm_espnow_rx rx;
    for (;;) {
        int got = pm_espnow_recv(&rx, pdMS_TO_TICKS(2));
        for (int i = 0; got && i < PM_ESPNOW_RX_DEPTH; i++) {
            uint32_t d_us = (uint32_t)esp_timer_get_time() - rx.rx_time_us;
            s_rx_delay_ms = (d_us + 999u) / 1000u; /* radio queue delay, added to the wire age */
            pm_net_rx(&s_net, now_ms(), rx.data, rx.len, rx.rssi_dbm);
            got = pm_espnow_recv(&rx, 0);
        }
        uint32_t t = now_ms();
        links_apply_pending();
        pm_net_tick(&s_net, t);
        flush(t);
        if (pm_time_ge(t, next_report)) {
            next_report = t + PM_NET_REPORT_PERIOD_MS;
            pm_net_send_neighbor_report(&s_net, t, PM_NET_REPORT_HOP_LIMIT); /* the dashboard draws the topology from these */
        }
        if (pm_time_ge(t, next_nbrs)) {
            next_nbrs = t + 500u;
            s_nbrs = (uint32_t)pm_net_neighbor_count(&s_net, t);
        }
        if (s_k.cfg.self_pos && pm_time_ge(t, next_pos)) {
            next_pos = t + CAR_POS_PERIOD_MS;
            publish_own(t);
        }
        if (wdt) esp_task_wdt_reset();
    }
}

/* ------------------------------------------------------------------- link API */

void car_link_init(void) {
    esp_err_t e = nvs_flash_init();
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        e = nvs_flash_init();
    }
    ESP_ERROR_CHECK(e);
    load_cfg();
    s_mx = xSemaphoreCreateMutex();
    configASSERT(s_mx);
    pm_zone_timing_t t;
    pm_zone_timing_default(&t);
    car_coord_cfg_t cc = {s_node_id, DEMO_COORD_NODE_ID, DEMO_ZONE_ID, DEMO_REG_VERSION, uwb_self_estimating()};
    car_coord_init(&s_k, &t, &cc, esp_random(), now_ms());

    /* Without the mesh the car never receives run_enable and stays stopped; the CLI stays usable. */
    e = pm_espnow_init(pm_espnow_nvs_get_channel());
    if (e != ESP_OK) {
        ESP_LOGE(TAG, "ESP-NOW init failed (%s): no coordinator link", esp_err_to_name(e));
        return;
    }
    pm_net_cfg nc;
    pm_net_cfg_default(&nc);
    nc.node_id = s_node_id;
    nc.net_id = s_net_id;
    nc.epoch = s_epoch;
    nc.role_bitmap = PM_NET_ROLE_CAR;
    nc.channel = pm_espnow_channel();
    nc.forward = 0; /* mobile leaf: no other node's traffic depends on the car */
    nc.fw_version = CAR_NET_FW_VERSION;
    pm_net_io io = {io_send, io_random, io_deliver, NULL, NULL, NULL};
    if (pm_net_init(&s_net, &nc, &io, now_ms()) != 0) {
        ESP_LOGE(TAG, "pm_net init failed (node_id %u): no coordinator link", (unsigned)s_node_id);
        return;
    }
    links_apply_stored();
    s_up = xTaskCreatePinnedToCore(mesh_task, "mesh", 6144, NULL, 10, NULL, 0) == pdPASS;
    ESP_LOGI(TAG, "mesh %s: node %u net %u ch %u epoch %u, coordinator %u", s_up ? "up" : "task failed",
             (unsigned)s_node_id, (unsigned)s_net_id, (unsigned)nc.channel, (unsigned)s_epoch,
             (unsigned)DEMO_COORD_NODE_ID);
}

int car_link_links(const char *text) {
    char stored[PM_NET_LINKS_TEXT_MAX];
    uint8_t ids[PM_NET_MAX_LINKS];
    if (text) {
        int k = pm_net_links_parse(text, ids, PM_NET_MAX_LINKS);
        if (k < 0) {
            printf("error: links all | <node>[,<node>...] with nodes 1-239, at most %d\n", PM_NET_MAX_LINKS);
            return -1;
        }
        pm_net_links_format(ids, (size_t)k, stored, sizeof stored);
        if (pm_espnow_nvs_set_links(stored) != ESP_OK) {
            printf("error: nvs write failed\n");
            return -1;
        }
        if (s_up) {
            lock();
            memcpy(s_links_pend_ids, ids, sizeof ids);
            s_links_pend = k;
            unlock();
        }
    }
    pm_espnow_nvs_get_links(stored, sizeof stored);
    printf("links=%s (%s)\n", stored, stored[0] == 'a' ? "every transmitter accepted" : "only these transmitters accepted");
    return 0;
}

void car_link_poll(car_link_status_t *st) {
    car_coord_status_t cs;
    lock();
    car_coord_status(&s_k, now_ms(), &cs);
    unlock();
    st->coord_fresh = cs.coord_fresh;
    st->lease_valid = cs.lease_valid;
    st->lease_remaining_ms = cs.lease_remaining_ms;
    st->release_acked = cs.release_acked;
}

void car_link_request(float s_m, bool evacuation) {
    (void)s_m; /* the client sends its latest position estimate */
    if (evacuation) return; /* the client asks for an evacuation lease itself (RENEW with the held lease) */
    lock();
    pm_client_request(&s_k.cl, now_ms()); /* idempotent; the client retransmits and retries */
    unlock();
}

void car_link_entered(void) {
    lock();
    pm_client_entered(&s_k.cl, now_ms());
    unlock();
}

void car_link_abort(void) {
    lock();
    pm_client_abort(&s_k.cl, now_ms()); /* an unused lease is released */
    unlock();
}

void car_link_release(void) {
    lock();
    pm_client_exited(&s_k.cl, now_ms()); /* first call starts RELEASE; the client retransmits until ACK */
    unlock();
}

void car_link_report_stopped_in_zone(bool stopped) { (void)stopped; /* the client tracks it from the lease */ }

void car_link_print(void) {
    static car_coord_t k; /* snapshot, printed outside the lock */
    uint32_t now = now_ms();
    car_coord_status_t cs;
    lock();
    k = s_k;
    car_coord_status(&s_k, now, &cs);
    unlock();
    const pm_client_t *c = &k.cl;
    const pm_net_stats *ns = pm_net_get_stats(&s_net);
    printf("link: node=%u net=%u ch=%u epoch=%u up=%d nbrs=%" PRIu32 " coordinator=%u\n", (unsigned)s_node_id,
           (unsigned)s_net_id, (unsigned)pm_espnow_channel(), (unsigned)s_epoch, s_up, s_nbrs,
           (unsigned)DEMO_COORD_NODE_ID);
    if (c->have_status)
        printf("  zone: epoch=%u hb=%u state=%u holder=%u lease=%08" PRIx32 " run=%d age=%" PRIu32 " ms fresh=%d\n",
               (unsigned)c->epoch, (unsigned)c->hb_seq, (unsigned)c->zs_state, (unsigned)c->zs_holder, c->zs_lease,
               c->run_ok, now - c->status_rx_ms + c->status_age_ms, cs.coord_fresh);
    else
        printf("  zone: no ZONE_STATUS from the coordinator yet\n");
    printf("  client: phase=%s lease=%08" PRIx32 " remaining=%" PRIu32 " ms lease_valid=%d release_acked=%d\n",
           pm_client_phase_name(c->phase), c->lease_id, cs.lease_remaining_ms, cs.lease_valid, cs.release_acked);
    const char *src = k.cfg.self_pos ? "own BU03 estimate" : "received";
    if (k.have_pos)
        printf("  position (%s): s=%.3f m state=%u age=%" PRIu32 " ms fresh=%d (accepted %" PRIu32 ", dropped %" PRIu32
               ")\n", src, (double)k.pos_s_mm / 1000.0, (unsigned)k.pos_state, now - k.pos_acq_ms, cs.pos_fresh,
               k.n_pos, k.n_pos_drop);
    else
        printf("  position (%s): none (dropped %" PRIu32 ")\n", src, k.n_pos_drop);
    if (k.cfg.self_pos)
        printf("  published POSITION_EST: sent=%" PRIu32 " failed=%" PRIu32 " every %u ms\n", s_pos_tx, s_pos_fail,
               (unsigned)CAR_POS_PERIOD_MS);
    printf("  run_enable: fed=%" PRIu32 " late=%" PRIu32 " withdrawn=%" PRIu32 "; foreign=%" PRIu32 " sendfail=%" PRIu32
           " rx=%" PRIu32 " txfail=%" PRIu32 " radiodrop=%" PRIu32 "\n", s_feeds, s_feed_late, s_withdrawn,
           k.n_foreign, s_send_fail, ns->rx_frames, ns->tx_fail, pm_espnow_rx_dropped());
    if (k.stop.n_new)
        printf("  e-stop: taken=%" PRIu32 " copies=%" PRIu32 " other=%" PRIu32 "; last from node %u cmd %04x reason %s"
               " %" PRIu32 " ms ago\n", k.stop.n_new, k.stop.n_repeat, k.stop.n_other, (unsigned)s_last_stop.origin,
               (unsigned)s_last_stop.command_id, pm_stop_reason_name(s_last_stop.reason), now - s_last_stop_ms);
    else
        printf("  e-stop: none taken (other COMMANDs %" PRIu32 ")\n", k.stop.n_other);
}
