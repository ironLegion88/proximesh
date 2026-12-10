/* ProxiMesh zone coordinator (Glyph ESP32-S3, coordinator host).
 *
 * Runs the core/coord kernel for one zone on the ESP-NOW mesh (pm_net + pm_espnow).
 * The main loop receives frames, feeds decoded REQUEST / RENEW / RELEASE and
 * POSITION_EST records to the kernel, ticks it (at most a few ms apart), writes its
 * holder record to NVS before any output leaves, and sends the outputs; ZONE_STATUS
 * with run_enable goes out every H = 150 ms. Zone geometry: zone_config.h.
 *
 * USB Serial/JTAG console, one line each:
 *   D <ms> ...  decision log (received zone messages, kernel events, every message sent
 *               except ZONE_STATUS, alerts, operator actions, record writes, e-stop)
 *   S <ms> ...  status once per second
 *   E <ms> ...  errors
 * BOOT button (GPIO0) held 2 s: clears a latched emergency stop if there is one, otherwise
 * OPERATOR_CLEAR (the kernel acts on it only in UNCERTAIN).
 *
 * Emergency stop: a COMMAND STOP for every node (target 255), for this node or for the
 * coordinator anycast latches a hold (pm_coord_set_estop): every ZONE_STATUS carries
 * run_enable = 0 and no GRANT leaves; leases stay as they are. Copies of the same command
 * (origin, epoch, command_id) act once. The latch is stored in NVS and restored at boot,
 * and clears only on this board: BOOT held 2 s or `resume` on the console. No message
 * clears it.
 *
 * Console input (one line): `links` shows, `links all|<node>,<node>,...` sets the allowed-link
 * list (accepted transmitters) at once and saves it in NVS namespace "proximesh", key "links".
 * `resume` clears a latched emergency stop; `estop` prints the e-stop state.
 * Every 2 s the coordinator broadcasts a NEIGHBOR_REPORT with hop_limit 4.
 *
 * NVS namespace "pm_coord": "epoch" (u16, incremented and stored at every boot before
 * the kernel starts), "rec" (holder record, 9 bytes: holder, prev LE, cur LE) and, while
 * an e-stop is latched, "estop" (5 bytes: origin, origin_epoch, command_id LE, reason).
 * Erase them only with every mobile stopped outside the zone.
 */
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "esp_err.h"
#include "esp_random.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "pm_coord.h"
#include "pm_espnow.h"
#include "pm_net.h"
#include "pm_stop.h"
#include "pm_wire.h"
#include "zone_config.h"

#define NVS_NS "pm_coord"
#define NVS_KEY_EPOCH "epoch"
#define NVS_KEY_REC "rec"
#define NVS_KEY_ESTOP "estop"
#define REC_BLOB_LEN 9
#define ESTOP_BLOB_LEN 5
#define ESTOP_STORE_RETRY_MS 1000u
#define ZONE_HOP_LIMIT 6 /* IF-WIRE 4.2: zone messages */

static pm_coord_t s_coord;
static pm_net s_net;
static pm_zone_timing_t s_t;
static pm_zone_geom_t s_g;
static uint32_t s_rx_delay_ms;  /* radio queue delay of the frame being processed */
static uint32_t s_persist_fail;
static uint32_t s_est_rx;       /* POSITION_EST records fed to the kernel */
static uint32_t s_send_fail;
static uint32_t s_next_status_log;

/* Emergency stop latch. Only the main task touches it. */
static pm_stop_rx_t s_stop_rx;
static struct {
    bool on;
    pm_stop_t st;       /* the STOP that latched it */
    uint32_t since_ms;
    bool store_pending; /* NVS does not match `on` yet */
    uint32_t next_store_ms;
    uint32_t store_fail;
} s_es;

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

/* ------------------------------------------------------------------ NVS */

static void rec_pack(const pm_holder_rec_t *r, uint8_t b[REC_BLOB_LEN]) {
    b[0] = r->holder;
    for (int i = 0; i < 4; i++) {
        b[1 + i] = (uint8_t)(r->prev >> (8 * i));
        b[5 + i] = (uint8_t)(r->cur >> (8 * i));
    }
}

static void rec_unpack(const uint8_t b[REC_BLOB_LEN], pm_holder_rec_t *r) {
    r->holder = b[0];
    r->prev = r->cur = 0;
    for (int i = 0; i < 4; i++) {
        r->prev |= (uint32_t)b[1 + i] << (8 * i);
        r->cur |= (uint32_t)b[5 + i] << (8 * i);
    }
}

static esp_err_t store_rec(const pm_holder_rec_t *r) {
    nvs_handle_t h;
    uint8_t b[REC_BLOB_LEN];
    rec_pack(r, b);
    esp_err_t e = nvs_open(NVS_NS, NVS_READWRITE, &h);
    if (e != ESP_OK) return e;
    e = nvs_set_blob(h, NVS_KEY_REC, b, sizeof b);
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e;
}

/* Reads the last epoch and the holder record and stores epoch + 1. Anything but a clean
 * read (or a missing key on a fresh board) is an error: the caller refuses to run. */
static esp_err_t load_state(uint16_t *epoch, pm_holder_rec_t *rec, bool *have_rec) {
    nvs_handle_t h;
    uint16_t ep = 0;
    uint8_t b[REC_BLOB_LEN];
    size_t n = sizeof b;
    memset(rec, 0, sizeof *rec);
    *have_rec = false;
    esp_err_t e = nvs_open(NVS_NS, NVS_READWRITE, &h);
    if (e != ESP_OK) return e;
    e = nvs_get_u16(h, NVS_KEY_EPOCH, &ep);
    if (e == ESP_OK || e == ESP_ERR_NVS_NOT_FOUND) {
        e = nvs_get_blob(h, NVS_KEY_REC, b, &n);
        if (e == ESP_OK && n != sizeof b) e = ESP_ERR_INVALID_SIZE;
        if (e == ESP_OK) {
            rec_unpack(b, rec);
            *have_rec = true;
        } else if (e == ESP_ERR_NVS_NOT_FOUND) {
            e = ESP_OK; /* fresh board: no record */
        }
    }
    if (e == ESP_OK) {
        ep = (uint16_t)(ep + 1u);
        if (ep == 0) ep = 1;
        e = nvs_set_u16(h, NVS_KEY_EPOCH, ep);
        if (e == ESP_OK) e = nvs_commit(h);
        *epoch = ep;
    }
    nvs_close(h);
    return e;
}

static uint8_t nvs_net_id(void) {
    nvs_handle_t h;
    uint8_t v = 1; /* same default as the node app */
    if (nvs_open(PM_ESPNOW_NVS_NAMESPACE, NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_u8(h, "net_id", &v) != ESP_OK) v = 1;
        nvs_close(h);
    }
    return v;
}

/* Stores a latched stop, or erases it when cleared. */
static esp_err_t estop_store(bool on, const pm_stop_t *st) {
    nvs_handle_t h;
    esp_err_t e = nvs_open(NVS_NS, NVS_READWRITE, &h);
    if (e != ESP_OK) return e;
    if (on) {
        uint8_t b[ESTOP_BLOB_LEN] = { st->origin, st->epoch, (uint8_t)st->command_id, (uint8_t)(st->command_id >> 8),
                                      st->reason };
        e = nvs_set_blob(h, NVS_KEY_ESTOP, b, sizeof b);
    } else {
        e = nvs_erase_key(h, NVS_KEY_ESTOP);
        if (e == ESP_ERR_NVS_NOT_FOUND) e = ESP_OK;
    }
    if (e == ESP_OK) e = nvs_commit(h);
    nvs_close(h);
    return e;
}

/* A stop latched before the restart. Only a clean "not stored" means no stop: an unreadable
 * entry counts as latched (fail closed), the operator clears it on this board. */
static bool estop_load(pm_stop_t *st, esp_err_t *err) {
    nvs_handle_t h;
    uint8_t b[ESTOP_BLOB_LEN];
    size_t n = sizeof b;
    memset(st, 0, sizeof *st);
    esp_err_t e = nvs_open(NVS_NS, NVS_READONLY, &h);
    if (e == ESP_OK) {
        e = nvs_get_blob(h, NVS_KEY_ESTOP, b, &n);
        if (e == ESP_OK && n != sizeof b) e = ESP_ERR_INVALID_SIZE;
        nvs_close(h);
    }
    *err = e;
    if (e == ESP_ERR_NVS_NOT_FOUND) return false;
    if (e == ESP_OK) {
        st->origin = b[0];
        st->epoch = b[1];
        st->command_id = (uint16_t)(b[2] | (b[3] << 8));
        st->reason = b[4];
        st->target = PM_CMD_TARGET_ALL;
    }
    return true;
}

/* ---------------------------------------------------------- link list */

static void links_print(uint32_t now) {
    uint8_t ids[PM_NET_MAX_LINKS];
    char text[PM_NET_LINKS_TEXT_MAX];
    size_t k = pm_net_get_links(&s_net, ids, PM_NET_MAX_LINKS);
    if (pm_net_links_format(ids, k, text, sizeof text) < 0) snprintf(text, sizeof text, "?");
    printf("D %" PRIu32 " LINKS %s (%s)\n", now, text, k ? "only these transmitters accepted" : "every transmitter accepted");
}

/* Applies the list stored in NVS; an unreadable list is reported and ignored. */
static void links_apply_stored(uint32_t now) {
    char text[PM_ESPNOW_LINKS_MAX];
    uint8_t ids[PM_NET_MAX_LINKS];
    pm_espnow_nvs_get_links(text, sizeof text);
    int k = pm_net_links_parse(text, ids, PM_NET_MAX_LINKS);
    if (k < 0 || pm_net_set_links(&s_net, ids, (size_t)k) != 0)
        printf("E %" PRIu32 " stored links '%s' invalid, accepting all transmitters\n", now, text);
    links_print(now);
}

static void estop_clear(uint32_t now, const char *by);
static void estop_print(uint32_t now);

static void console_line(char *line, uint32_t now) {
    char *cmd = strtok(line, " \t");
    char *arg = cmd ? strtok(NULL, " \t") : NULL;
    uint8_t ids[PM_NET_MAX_LINKS];
    char text[PM_NET_LINKS_TEXT_MAX];
    if (!cmd) return;
    if (!strcmp(cmd, "resume") && !arg) {
        estop_clear(now, "console");
        return;
    }
    if (!strcmp(cmd, "estop") && !arg) {
        estop_print(now);
        return;
    }
    if (strcmp(cmd, "links") != 0) {
        printf("E %" PRIu32 " commands: links [all|<node>,<node>,...] | resume | estop\n", now);
        return;
    }
    if (arg) {
        int k = pm_net_links_parse(arg, ids, PM_NET_MAX_LINKS);
        if (k < 0) {
            printf("E %" PRIu32 " links: all or node ids 1-239 separated by commas, at most %d\n", now, PM_NET_MAX_LINKS);
            return;
        }
        pm_net_set_links(&s_net, ids, (size_t)k);
        pm_net_links_format(ids, (size_t)k, text, sizeof text);
        if (pm_espnow_nvs_set_links(text) != ESP_OK)
            printf("E %" PRIu32 " links applied but NVS write failed\n", now);
    }
    links_print(now);
}

/* Reads the console without blocking; the kernel loop must never wait on the host. */
static void console_poll(uint32_t now) {
    static char line[96];
    static size_t n;
    static bool overflow;
    uint8_t c;
    while (usb_serial_jtag_read_bytes(&c, 1, 0) == 1) {
        if (c == '\n' || c == '\r') {
            if (n && !overflow) {
                line[n] = 0;
                console_line(line, now);
            }
            n = 0;
            overflow = false;
        } else if (n < sizeof line - 1) {
            line[n++] = (char)c;
        } else {
            overflow = true;
        }
    }
}

/* --------------------------------------------------------------- output */

static const char *alert_name(uint8_t code) {
    switch (code) {
    case PM_ALERT_INTRUSION: return "INTRUSION";
    case PM_ALERT_HOLDER_LOST: return "HOLDER_LOST";
    case PM_ALERT_STUCK_IN_ZONE: return "STUCK_IN_ZONE";
    default: return "?";
    }
}

static const char *basis_name(uint8_t b) {
    switch (b) {
    case PM_CLR_RELEASE_POSITION: return "RELEASE+POSITION";
    case PM_CLR_RESTART_POSITION: return "RESTART+POSITION";
    case PM_CLR_OPERATOR: return "OPERATOR";
    default: return "?";
    }
}

static void log_status(const pm_zone_status *s, uint32_t now) {
    const pm_net_stats *st = pm_net_get_stats(&s_net);
    printf("S %" PRIu32 " epoch=%u hb=%u state=%s holder=%u lease=%08" PRIx32 " rem=%" PRIu32
           " run=%u queue=%u", now, (unsigned)s->epoch, (unsigned)s->hb_seq, pm_zone_state_name(s->zone_state),
           (unsigned)s->holder, s->lease_id, s->lease_remaining_ms, (unsigned)s->run_enable, (unsigned)s->queue_n);
    for (unsigned i = 0; i < s->health_n; i++)
        printf(" h%u=%u", (unsigned)s->health[i].node, (unsigned)s->health[i].health);
    printf(" est=%" PRIu32 " nbrs=%u rx=%" PRIu32 " dup=%" PRIu32 " txfail=%" PRIu32 " radiodrop=%" PRIu32
           " sendfail=%" PRIu32 " outdrop=%" PRIu32 " estop=%u\n", s_est_rx, (unsigned)pm_net_neighbor_count(&s_net, now),
           st->rx_frames, st->rx_dup, st->tx_fail, pm_espnow_rx_dropped(), s_send_fail, s_coord.out_dropped,
           (unsigned)s_es.on);
}

static void log_output(const pm_coord_out_t *o) {
    uint32_t t = o->t_ms;
    switch (o->kind) {
    case PM_CO_GRANT:
        printf("D %" PRIu32 " GRANT to=%u req=%08" PRIx32 " lease=%08" PRIx32 " lease_ms=%" PRIu32
               " enter_by=%u\n", t, (unsigned)o->dst, o->u.grant.req_id, o->u.grant.lease_id,
               o->u.grant.lease_ms, (unsigned)o->u.grant.enter_by_ms);
        break;
    case PM_CO_WAIT:
        printf("D %" PRIu32 " WAIT to=%u req=%08" PRIx32 " reason=%s queue=%u retry=%u\n", t,
               (unsigned)o->dst, o->u.wait.req_id, pm_wait_reason_name(o->u.wait.reason),
               (unsigned)o->u.wait.queue_pos, (unsigned)o->u.wait.retry_after_ms);
        break;
    case PM_CO_ACK:
        printf("D %" PRIu32 " ACK_RELEASE vehicle=%u lease=%04x:%04x status=%s\n", t,
               (unsigned)o->u.ack.acked_origin, (unsigned)o->u.ack.epoch, (unsigned)o->u.ack.acked_id,
               o->u.ack.status == PM_ACK_OK ? "OK" : "IGNORED");
        break;
    case PM_CO_CLEARANCE:
        printf("D %" PRIu32 " CLEARANCE lease=%08" PRIx32 " basis=%s\n", t, o->u.clearance.lease_id,
               basis_name(o->u.clearance.basis));
        break;
    case PM_CO_ALERT:
        printf("D %" PRIu32 " ALERT %s mobile=%u\n", t, alert_name(o->u.alert.code), (unsigned)o->u.alert.mobile);
        break;
    case PM_CO_EVENT:
        if (o->u.event.code == PM_EV_STATE)
            printf("D %" PRIu32 " STATE %s -> %s why=%s lease=%08" PRIx32 "\n", t, pm_zone_state_name(o->u.event.a),
                   pm_zone_state_name(o->u.event.b), pm_coord_why_name((uint8_t)o->u.event.value),
                   o->u.event.lease_id);
        else
            printf("D %" PRIu32 " %s mobile=%u lease=%08" PRIx32 " a=%u b=%u value=%" PRIu32 "\n", t,
                   pm_coord_event_name(o->u.event.code), (unsigned)o->u.event.mobile, o->u.event.lease_id,
                   (unsigned)o->u.event.a, (unsigned)o->u.event.b, o->u.event.value);
        break;
    default:
        break;
    }
}

static void send_output(const pm_coord_out_t *o, uint32_t now) {
    uint8_t p[PM_MAX_PAYLOAD];
    int n;
    uint8_t cls = 0; /* CONTROL */
    switch (o->kind) {
    case PM_CO_GRANT: n = pm_zone_grant_encode(&o->u.grant, p, sizeof p); break;
    case PM_CO_WAIT: n = pm_zone_wait_encode(&o->u.wait, p, sizeof p); break;
    case PM_CO_ACK: n = pm_ack_encode(&o->u.ack, p, sizeof p); break;
    case PM_CO_CLEARANCE: n = pm_zone_clearance_encode(&o->u.clearance, p, sizeof p); cls = 1; break;
    case PM_CO_STATUS: n = pm_zone_status_encode(&o->u.status, p, sizeof p); cls = 1; break;
    default: return; /* ALERT (not in the codec yet) and EVENT are logged only */
    }
    if (n < 0) {
        printf("E %" PRIu32 " encode kind=%u failed %d\n", now, (unsigned)o->kind, n);
        return;
    }
    pm_net_opts opts = { (uint8_t)(cls << PM_F_CLASS_SHIFT), ZONE_HOP_LIMIT, o->lifetime_ms };
    int r = pm_net_send(&s_net, now, o->type, o->dst, p, (size_t)n, &opts);
    if (r < 0 && (s_send_fail++ % 50) == 0) printf("E %" PRIu32 " send type=0x%02x failed %d\n", now, (unsigned)o->type, r);
}

/* Writes a pending holder record. Until it is stored the kernel holds every output,
 * heartbeats included, so a storage failure stops the vehicles (fail closed). */
static bool persist(uint32_t now) {
    pm_holder_rec_t r;
    if (!pm_coord_persist_pending(&s_coord, &r)) return true;
    esp_err_t e = store_rec(&r);
    if (e != ESP_OK) {
        if ((s_persist_fail++ % 100) == 0)
            printf("E %" PRIu32 " record write failed: %s (outputs held)\n", now, esp_err_to_name(e));
        return false;
    }
    pm_coord_persist_done(&s_coord);
    printf("D %" PRIu32 " RECORD holder=%u prev=%08" PRIx32 " cur=%08" PRIx32 "\n", now, (unsigned)r.holder, r.prev,
           r.cur);
    return true;
}

static void flush(uint32_t now) {
    if (!persist(now)) return;
    pm_coord_out_t o;
    while (pm_coord_pop(&s_coord, &o)) {
        if (o.kind == PM_CO_STATUS) {
            if (pm_time_ge(now, s_next_status_log)) {
                s_next_status_log = now + 1000u;
                log_status(&o.u.status, now);
            }
        } else {
            log_output(&o);
        }
        send_output(&o, now);
    }
}

/* ------------------------------------------------------- emergency stop */

/* Latches on a new STOP. The kernel queues a run_enable = 0 heartbeat at once; the main
 * loop sends it (flush) before the latch is written to NVS (estop_sync). */
static void estop_latch(uint32_t now, const pm_stop_t *st) {
    if (s_es.on) {
        printf("D %" PRIu32 " ESTOP STOP origin=%u epoch=%u cmd=%04x reason=%s hops=%u age=%u while latched\n", now,
               (unsigned)st->origin, (unsigned)st->epoch, (unsigned)st->command_id, pm_stop_reason_name(st->reason),
               (unsigned)st->hop_count, (unsigned)st->age_ms);
        return;
    }
    s_es.on = true;
    s_es.st = *st;
    s_es.since_ms = now;
    pm_coord_set_estop(&s_coord, now, true);
    printf("D %" PRIu32 " ESTOP LATCH origin=%u epoch=%u cmd=%04x reason=%s target=%u hops=%u age=%u state=%s"
           " holder=%u\n", now, (unsigned)st->origin, (unsigned)st->epoch, (unsigned)st->command_id,
           pm_stop_reason_name(st->reason), (unsigned)st->target, (unsigned)st->hop_count, (unsigned)st->age_ms,
           pm_zone_state_name(s_coord.state), (unsigned)s_coord.rec.holder);
    s_es.store_pending = true;
    s_es.next_store_ms = now;
}

static void estop_clear(uint32_t now, const char *by) {
    if (!s_es.on) {
        printf("D %" PRIu32 " ESTOP CLEAR by=%s ignored: no stop latched\n", now, by);
        return;
    }
    s_es.on = false;
    pm_coord_set_estop(&s_coord, now, false);
    printf("D %" PRIu32 " ESTOP CLEAR by=%s latched_ms=%" PRIu32 " origin=%u cmd=%04x reason=%s state=%s holder=%u\n",
           now, by, now - s_es.since_ms, (unsigned)s_es.st.origin, (unsigned)s_es.st.command_id,
           pm_stop_reason_name(s_es.st.reason), pm_zone_state_name(s_coord.state), (unsigned)s_coord.rec.holder);
    s_es.store_pending = true;
    s_es.next_store_ms = now;
}

/* Brings NVS in line with the latch, retrying once a second. A failed write of a latch
 * leaves it held until a restart; a failed erase only keeps a stale latch (fail closed). */
static void estop_sync(uint32_t now) {
    if (!s_es.store_pending || !pm_time_ge(now, s_es.next_store_ms)) return;
    bool on = s_es.on;
    esp_err_t e = estop_store(on, &s_es.st);
    if (e != ESP_OK) {
        s_es.next_store_ms = now + ESTOP_STORE_RETRY_MS;
        if ((s_es.store_fail++ % 10) == 0)
            printf("E %" PRIu32 " e-stop %s failed: %s (retrying)\n", now, on ? "store" : "erase", esp_err_to_name(e));
        return;
    }
    s_es.store_pending = false;
    printf("D %" PRIu32 " ESTOP %s\n", now, on ? "STORED" : "ERASED");
}

/* Console `estop`: one D line with the latch state and the receiver counters. */
static void estop_print(uint32_t now) {
    if (!s_es.on) {
        printf("D %" PRIu32 " ESTOP STATE off taken=%" PRIu32 " copies=%" PRIu32 " other=%" PRIu32 "\n", now,
               s_stop_rx.n_new, s_stop_rx.n_repeat, s_stop_rx.n_other);
        return;
    }
    printf("D %" PRIu32 " ESTOP STATE LATCHED latched_ms=%" PRIu32 " origin=%u cmd=%04x reason=%s stored=%u taken=%" PRIu32
           " copies=%" PRIu32 " other=%" PRIu32 " (clear: resume, or BOOT held 2 s)\n", now, now - s_es.since_ms,
           (unsigned)s_es.st.origin, (unsigned)s_es.st.command_id, pm_stop_reason_name(s_es.st.reason),
           (unsigned)!s_es.store_pending, s_stop_rx.n_new, s_stop_rx.n_repeat, s_stop_rx.n_other);
}

/* ---------------------------------------------------------------- input */

static void io_deliver(void *ctx, const pm_header *h, const uint8_t *p, size_t n) {
    (void)ctx;
    uint32_t now = now_ms();
    if (h->age_ms >= h->lifetime_ms) return; /* expired (pm_net drops these already) */
    uint32_t age = (uint32_t)h->age_ms + s_rx_delay_ms;
    pm_rx_t rx = { h->origin, h->hop_count, (uint16_t)(age > 0xFFFFu ? 0xFFFFu : age) };
    switch (h->type) {
    case PM_T_POSITION_EST: {
        pm_position_est m;
        if (pm_position_est_decode(p, n, &m) != PM_OK) return;
        for (unsigned i = 0; i < m.count; i++) {
            pm_est_t e;
            pm_est_from_pose_rec(&e, &m.rec[i], &rx);
            pm_coord_on_estimate(&s_coord, now, m.rec[i].target, &e);
            persist(now);
            s_est_rx++;
        }
        return;
    }
    case PM_T_ZONE_REQUEST: {
        pm_zone_request m;
        if (pm_zone_request_decode(p, n, &m) != PM_OK) return;
        printf("D %" PRIu32 " RX REQUEST from=%u hops=%u age=%u req=%08" PRIx32 " vehicle=%u zone=%u held=%08" PRIx32
               " pose=%u/%u s=%" PRId32 " pose_age=%u\n", now, (unsigned)rx.src, (unsigned)rx.hop_count,
               (unsigned)rx.age_ms, m.req_id, (unsigned)m.vehicle, (unsigned)m.zone, m.held_lease,
               (unsigned)m.pose.mode, (unsigned)m.pose.state, m.pose.x_mm, (unsigned)m.pose.age_ms);
        pm_coord_on_request(&s_coord, now, &rx, &m);
        break;
    }
    case PM_T_ZONE_RENEW: {
        pm_zone_renew m;
        if (pm_zone_renew_decode(p, n, &m) != PM_OK) return;
        printf("D %" PRIu32 " RX RENEW from=%u hops=%u age=%u held=%08" PRIx32 " req=%08" PRIx32 "\n", now,
               (unsigned)rx.src, (unsigned)rx.hop_count, (unsigned)rx.age_ms, m.held_lease, m.req_id);
        pm_coord_on_renew(&s_coord, now, &rx, &m);
        break;
    }
    case PM_T_ZONE_RELEASE: {
        pm_zone_release m;
        if (pm_zone_release_decode(p, n, &m) != PM_OK) return;
        printf("D %" PRIu32 " RX RELEASE from=%u hops=%u age=%u lease=%08" PRIx32 " reason=%u\n", now,
               (unsigned)rx.src, (unsigned)rx.hop_count, (unsigned)rx.age_ms, m.lease_id, (unsigned)m.reason);
        pm_coord_on_release(&s_coord, now, &rx, &m);
        break;
    }
    case PM_T_COMMAND: {
        pm_stop_t st;
        int r = pm_stop_rx_frame(&s_stop_rx, now, h, p, n, &st);
        if (r == PM_STOP_NEW)
            estop_latch(now, &st);
        else if (r == PM_STOP_REPEAT)
            printf("D %" PRIu32 " ESTOP COPY origin=%u cmd=%04x hops=%u age=%u\n", now, (unsigned)st.origin,
                   (unsigned)st.command_id, (unsigned)st.hop_count, (unsigned)st.age_ms);
        break;
    }
    default:
        return;
    }
    persist(now);
}

static int io_send(void *ctx, const uint8_t *f, size_t n) {
    (void)ctx;
    return pm_espnow_send(f, n);
}

static uint32_t io_random(void *ctx) {
    (void)ctx;
    return esp_random();
}

/* BOOT button held for ZC_CLEAR_HOLD_MS, once per press: clears a latched emergency stop
 * (not one that latched during this press), otherwise OPERATOR_CLEAR. */
static void button_poll(uint32_t now) {
    static bool down, fired;
    static uint32_t since;
    if (gpio_get_level(ZC_CLEAR_GPIO) != 0) {
        down = fired = false;
        return;
    }
    if (!down) {
        down = true;
        since = now;
        return;
    }
    if (!fired && now - since >= ZC_CLEAR_HOLD_MS) {
        fired = true;
        if (s_es.on) {
            if (pm_time_ge(s_es.since_ms, since))
                printf("D %" PRIu32 " ESTOP CLEAR by=button ignored: the stop latched during this press\n", now);
            else
                estop_clear(now, "button");
            return;
        }
        printf("D %" PRIu32 " OPERATOR_CLEAR button held %" PRIu32 " ms in %s\n", now, now - since,
               pm_zone_state_name(s_coord.state));
        pm_coord_operator_clear(&s_coord, now);
        persist(now);
    }
}

static void halt(const char *why) {
    for (;;) {
        printf("E %" PRIu32 " coordinator not started: %s\n", now_ms(), why);
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
}

/* ----------------------------------------------------------------- main */

void app_main(void) {
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        printf("E %" PRIu32 " NVS unusable (%s): erased, holder record lost\n", now_ms(), esp_err_to_name(err));
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    printf("ProxiMesh zone coordinator fw %u.%u, wire v%u, node %u, zone %u\n", (unsigned)(ZC_FW_VERSION >> 8),
           (unsigned)(ZC_FW_VERSION & 0xFF), (unsigned)PM_VERSION, (unsigned)ZC_COORD_NODE_ID, (unsigned)ZC_ZONE_ID);

    zone_config_load(&s_t, &s_g);
    int rc = pm_zone_config_check(&s_t, &s_g);
    if (rc != PM_CFG_OK) {
        halt(rc == PM_CFG_E_TIMING      ? "zone_config.h: timing constraints violated"
             : rc == PM_CFG_E_ZONE      ? "zone_config.h: empty zone span or rectangle"
             : rc == PM_CFG_E_STOP_LINE ? "zone_config.h: stop line closer than l_front + delta_max to the entry line"
                                        : "zone_config.h: bad mobile registration");
    }
    for (unsigned i = 0; i < s_g.n_mobiles; i++) {
        const pm_mobile_cfg_t *m = &s_g.mobile[i];
        printf("mobile %u kind=%s lf=%" PRId32 " lr=%" PRId32 " hw=%" PRId32 " delta_max=%" PRId32 " mm\n",
               (unsigned)m->id, m->kind == PM_MOB_ROUTE_1D ? "ROUTE_1D" : "PLANAR", m->l_front_mm, m->l_rear_mm,
               m->half_width_mm, pm_zone_delta_mm(&s_g, m, (uint32_t)m->sigma_degraded_mm, s_t.t_occ_ms));
    }
    printf("route stop=%" PRId32 " entry=%" PRId32 " exit=%" PRId32 " mm; rect x %" PRId32 "..%" PRId32 " y %" PRId32
           "..%" PRId32 " mm; reg_version %u\n", s_g.s_stop_mm, s_g.s_entry_mm, s_g.s_exit_mm, s_g.x_min_mm,
           s_g.x_max_mm, s_g.y_min_mm, s_g.y_max_mm, (unsigned)s_g.reg_version);

    uint16_t epoch = 0;
    pm_holder_rec_t rec;
    bool have_rec = false;
    err = load_state(&epoch, &rec, &have_rec);
    if (err != ESP_OK) {
        printf("E %" PRIu32 " NVS %s\n", now_ms(), esp_err_to_name(err));
        halt("epoch or holder record unreadable or not stored; erase NVS only with every mobile outside the zone");
    }

    gpio_config_t io = { .pin_bit_mask = 1ULL << ZC_CLEAR_GPIO, .mode = GPIO_MODE_INPUT,
                         .pull_up_en = GPIO_PULLUP_ENABLE, .pull_down_en = GPIO_PULLDOWN_DISABLE,
                         .intr_type = GPIO_INTR_DISABLE };
    ESP_ERROR_CHECK(gpio_config(&io));

    ESP_ERROR_CHECK(pm_espnow_init(pm_espnow_nvs_get_channel()));
    pm_net_cfg nc;
    pm_net_cfg_default(&nc);
    nc.node_id = ZC_COORD_NODE_ID;
    nc.net_id = nvs_net_id();
    nc.epoch = (uint8_t)epoch;
    nc.role_bitmap = PM_NET_ROLE_COORDINATOR | PM_NET_ROLE_RELAY;
    nc.channel = pm_espnow_channel();
    nc.forward = 1;
    nc.fw_version = ZC_FW_VERSION;
    pm_net_io nio = { io_send, io_random, io_deliver, NULL, NULL, NULL };
    if (pm_net_init(&s_net, &nc, &nio, now_ms()) != 0) halt("pm_net_init failed");
    /* Input only: the driver receives console bytes into its ring. Output stays on the default
     * non-blocking console path (printf), unchanged from the output-only build. */
    usb_serial_jtag_driver_config_t ucfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    ucfg.rx_buffer_size = 256;
    ucfg.tx_buffer_size = 256;
    if (usb_serial_jtag_driver_install(&ucfg) != ESP_OK)
        printf("E %" PRIu32 " console input unavailable: links can only be set in NVS\n", now_ms());
    links_apply_stored(now_ms());

    pm_stop_t est;
    esp_err_t est_err;
    bool est_on = estop_load(&est, &est_err);
    pm_stop_rx_init(&s_stop_rx, ZC_COORD_NODE_ID, PM_NODE_COORDINATOR);

    uint32_t t0 = now_ms();
    pm_coord_init(&s_coord, &s_t, &s_g, epoch, have_rec ? &rec : NULL, t0);
    if (est_on) { /* before the first heartbeat leaves */
        s_es.on = true;
        s_es.st = est;
        s_es.since_ms = t0;
        pm_coord_set_estop(&s_coord, t0, true);
        if (est_err != ESP_OK) s_es.store_pending = true; /* rewrite the unreadable entry */
    }
    printf("D %" PRIu32 " BOOT epoch=%u net=%u ch=%u record holder=%u prev=%08" PRIx32 " cur=%08" PRIx32
           " grace=%" PRIu32 " ms\n", t0, (unsigned)epoch, (unsigned)nc.net_id, (unsigned)nc.channel,
           (unsigned)rec.holder, rec.prev, rec.cur, s_t.t_grace_ms);
    if (est_on)
        printf("D %" PRIu32 " ESTOP RESTORED origin=%u epoch=%u cmd=%04x reason=%s%s%s\n", t0, (unsigned)est.origin,
               (unsigned)est.epoch, (unsigned)est.command_id, pm_stop_reason_name(est.reason),
               est_err == ESP_OK ? "" : " unreadable entry: ", est_err == ESP_OK ? "" : esp_err_to_name(est_err));
    s_next_status_log = t0;

    bool wdt = esp_task_wdt_add(NULL) == ESP_OK;
    uint32_t next_report = now_ms() + PM_NET_REPORT_PERIOD_MS;
    pm_espnow_rx rx;
    for (;;) {
        int got = pm_espnow_recv(&rx, pdMS_TO_TICKS(2));
        for (int i = 0; got && i < PM_ESPNOW_RX_DEPTH; i++) {
            uint32_t d_us = (uint32_t)esp_timer_get_time() - rx.rx_time_us;
            s_rx_delay_ms = (d_us + 999u) / 1000u;
            pm_net_rx(&s_net, now_ms(), rx.data, rx.len, rx.rssi_dbm);
            flush(now_ms());
            estop_sync(now_ms());
            got = pm_espnow_recv(&rx, 0);
        }
        uint32_t t = now_ms();
        pm_net_tick(&s_net, t);
        console_poll(t);
        if ((int32_t)(t - next_report) >= 0) {
            next_report = t + PM_NET_REPORT_PERIOD_MS;
            pm_net_send_neighbor_report(&s_net, t, PM_NET_REPORT_HOP_LIMIT);
        }
        button_poll(t);
        pm_coord_tick(&s_coord, t);
        flush(t);
        estop_sync(t);
        if (wdt) esp_task_wdt_reset();
    }
}
