/* Checks pm_wire against the shared vectors in protocol/vectors/*.json. */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "pm_wire.h"

static int g_fail, g_checks;
#define CHECK(c, ...) do { g_checks++; if (!(c)) { g_fail++; \
    printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

/* ---- minimal JSON tree (objects, arrays, ints, strings) ---- */
typedef struct { char type; const char *s; int slen; long long num; int keylen, child, next; const char *key; } Node;
#define MAXN 20000
static Node N[MAXN];
static int nn;
static const char *J;

static void ws(void) { while (*J == 0x20 || *J == 0x0a || *J == 0x0d || *J == 0x09) J++; }
static int parse(void) {
    int id = nn++;
    memset(&N[id], 0, sizeof N[id]);
    N[id].child = N[id].next = -1;
    ws();
    if (*J == '{' || *J == '[') {
        char open = *J++, close = open == '{' ? '}' : ']';
        int last = -1;
        N[id].type = open;
        ws();
        while (*J != close) {
            const char *ks = NULL; int kl = 0;
            if (open == '{') {
                ws(); J++; ks = J;
                while (*J != '"') J++;
                kl = (int)(J - ks); J++; ws(); J++; /* closing quote, colon */
            }
            int c = parse();
            N[c].key = ks; N[c].keylen = kl;
            if (last < 0) N[id].child = c; else N[last].next = c;
            last = c;
            ws();
            if (*J == ',') J++;
            ws();
        }
        J++;
    } else if (*J == '"') {
        N[id].type = 's'; J++; N[id].s = J;
        while (*J != '"') J++;
        N[id].slen = (int)(J - N[id].s); J++;
    } else {
        char *e;
        N[id].type = 'n'; N[id].num = strtoll(J, &e, 10); J = e;
    }
    return id;
}

static int get(int obj, const char *key) {
    for (int c = N[obj].child; c >= 0; c = N[c].next)
        if (N[c].keylen == (int)strlen(key) && !strncmp(N[c].key, key, N[c].keylen)) return c;
    return -1;
}
static int idx(int arr, int i) {
    int c = N[arr].child;
    while (i-- > 0 && c >= 0) c = N[c].next;
    return c;
}
static int count(int arr) { int k = 0; for (int c = N[arr].child; c >= 0; c = N[c].next) k++; return k; }

static char *slurp(const char *dir, const char *name) {
    char path[1024];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "rb");
    if (!f) { printf("cannot open %s\n", path); exit(2); }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    char *b = malloc((size_t)n + 1);
    if (fread(b, 1, (size_t)n, f) != (size_t)n) exit(2);
    b[n] = 0; fclose(f);
    return b;
}
static int load(const char *dir, const char *name) {
    char *t = slurp(dir, name);
    J = t; nn = 0;
    return parse();
}

static int unhex(int node, uint8_t *out, size_t cap) {
    int n = N[node].slen / 2;
    if ((size_t)n > cap) exit(3);
    for (int i = 0; i < n; i++) {
        char h[3] = {N[node].s[2 * i], N[node].s[2 * i + 1], 0};
        out[i] = (uint8_t)strtoul(h, NULL, 16);
    }
    return n;
}
static int str_is(int node, const char *s) {
    return N[node].slen == (int)strlen(s) && !strncmp(N[node].s, s, N[node].slen);
}

/* ---- field mapping: one function per message, used in both directions ---- */
typedef struct { int load; int obj; } Ctx;
static void fld(Ctx *c, const char *key, void *p, int size, int sgn) {
    int n = get(c->obj, key);
    if (n < 0) { CHECK(0, "missing key %s", key); return; }
    long long v = N[n].num;
    if (c->load) {
        switch (size) {
        case 1: *(uint8_t *)p = (uint8_t)v; break;
        case 2: *(uint16_t *)p = (uint16_t)v; break;
        default: *(uint32_t *)p = (uint32_t)v; break;
        }
    } else {
        long long got;
        switch (size) {
        case 1: got = sgn ? *(int8_t *)p : *(uint8_t *)p; break;
        case 2: got = *(uint16_t *)p; break;
        default: got = sgn ? (long long)*(int32_t *)p : (long long)*(uint32_t *)p; break;
        }
        CHECK(got == v, "field %s: got %lld want %lld", key, got, v);
    }
}
#define U8(k, m) fld(c, k, &(m), 1, 0)
#define I8(k, m) fld(c, k, &(m), 1, 1)
#define U16(k, m) fld(c, k, &(m), 2, 0)
#define U32(k, m) fld(c, k, &(m), 4, 0)
#define I32(k, m) fld(c, k, &(m), 4, 1)

static void pose(Ctx *c, pm_pose_sum *p) {
    U8("pose_mode", p->mode); U8("pose_state", p->state); I32("pose_x_mm", p->x_mm);
    I32("pose_y_mm", p->y_mm); U16("pose_age_ms", p->age_ms);
}

#define DEFMSG(T, nm, body) \
    static int nm##_fields(Ctx *c, T *m) { body return 0; } \
    static int nm##_enc(Ctx *c, uint8_t *o, size_t cap) { T m; memset(&m, 0, sizeof m); nm##_fields(c, &m); return pm_##nm##_encode(&m, o, cap); } \
    static int nm##_dec(Ctx *c, const uint8_t *i, size_t n) { T m; memset(&m, 0xA5, sizeof m); int rc = pm_##nm##_decode(i, n, &m); if (rc == 0) nm##_fields(c, &m); return rc; }

DEFMSG(pm_hello, hello,
    U8("role_bitmap", m->role_bitmap); U16("capabilities", m->capabilities);
    U16("fw_version", m->fw_version); U32("uptime_s", m->uptime_s);
    U8("battery_pct", m->battery_pct); U8("neighbor_count", m->neighbor_count);
    I8("tx_power_dbm", m->tx_power_dbm); U8("rate", m->rate); U8("channel", m->channel);)

DEFMSG(pm_zone_request, zone_request,
    U32("req_id", m->req_id); U8("vehicle", m->vehicle); U8("zone", m->zone);
    U8("entry_arm", m->entry_arm); U8("exit_arm", m->exit_arm);
    U32("eta_ms", m->eta_ms); U32("dwell_ms", m->dwell_ms);
    U32("held_lease", m->held_lease); pose(c, &m->pose);
    U16("req_expiry_ms", m->req_expiry_ms);)
DEFMSG(pm_zone_grant, zone_grant,
    U32("req_id", m->req_id); U32("lease_id", m->lease_id); U32("lease_ms", m->lease_ms);
    U16("enter_by_ms", m->enter_by_ms); U32("must_exit_by_ms", m->must_exit_by_ms);)
DEFMSG(pm_zone_wait, zone_wait,
    U32("req_id", m->req_id); U8("reason", m->reason); U8("queue_pos", m->queue_pos);
    U16("retry_after_ms", m->retry_after_ms);)
DEFMSG(pm_zone_renew, zone_renew,
    U32("held_lease", m->held_lease); U32("req_id", m->req_id); pose(c, &m->pose);)
DEFMSG(pm_zone_release, zone_release,
    U32("lease_id", m->lease_id); U8("reason", m->reason); pose(c, &m->pose);)
DEFMSG(pm_zone_clearance, zone_clearance,
    U32("lease_id", m->lease_id); U8("basis", m->basis); U32("time_ms", m->time_ms);)
DEFMSG(pm_ack, ack,
    U8("acked_origin", m->acked_origin); U8("epoch", m->epoch); U16("acked_id", m->acked_id);
    U8("acked_type", m->acked_type); U8("status", m->status);)

/* Arrays: list lengths drive the count; elements use the saved object. */
static int arr_len(Ctx *c, const char *key, uint8_t *count_field, unsigned max) {
    int a = get(c->obj, key);
    if (a < 0) { CHECK(0, "missing %s", key); return -1; }
    int n = count(a);
    if (c->load) *count_field = (uint8_t)n;
    else CHECK(*count_field == n, "%s count got %u want %d", key, *count_field, n);
    return (n > (int)max || (!c->load && *count_field > max)) ? -1 : a;
}
static int range_obs_fields(Ctx *c, pm_range_obs *m) {
    int a = arr_len(c, "records", &m->count, PM_RANGE_MAX);
    if (a < 0) return -1;
    int parent = c->obj;
    for (int i = 0; i < m->count; i++) {
        pm_range_rec *x = &m->rec[i];
        c->obj = idx(a, i);
        U16("obs_seq", x->obs_seq); U8("observer", x->observer); U8("peer", x->peer);
        U8("source", x->source); U8("quality", x->quality); I32("raw_mm", x->raw_mm);
        I32("filt_mm", x->filt_mm); U16("std_mm", x->std_mm); U32("age_us", x->age_us);
        U32("age_unc_us", x->age_unc_us); U32("origin_ts_us", x->origin_ts_us);
        U8("clock_dom", x->clock_dom);
    }
    c->obj = parent;
    return 0;
}
static int position_est_fields(Ctx *c, pm_position_est *m) {
    int a = arr_len(c, "records", &m->count, PM_POSE_MAX);
    if (a < 0) return -1;
    int parent = c->obj;
    for (int i = 0; i < m->count; i++) {
        pm_pose_rec *x = &m->rec[i];
        c->obj = idx(a, i);
        U8("target", x->target); U8("frame_id", x->frame_id); U8("mode", x->mode);
        U8("state", x->state); U8("n_refs", x->n_refs); U16("ref_bitmap", x->ref_bitmap);
        I32("x_mm", x->x_mm); I32("y_mm", x->y_mm); I32("z_mm", x->z_mm);
        U32("cov_xx", x->cov_xx); U32("cov_yy", x->cov_yy); I32("cov_xy", x->cov_xy);
        U32("age_us", x->age_us); U32("span_us", x->span_us);
        U16("age_unc_10us", x->age_unc_10us); U8("estimator_id", x->estimator_id);
        U8("est_seq", x->est_seq);
    }
    c->obj = parent;
    return 0;
}
static int neighbor_report_fields(Ctx *c, pm_neighbor_report *m) {
    int a = arr_len(c, "records", &m->count, PM_NR_MAX);
    if (a < 0) return -1;
    int parent = c->obj;
    for (int i = 0; i < m->count; i++) {
        pm_nbr_entry *x = &m->entry[i];
        c->obj = idx(a, i);
        U8("node", x->node); I8("rssi_ewma_dbm", x->rssi_ewma_dbm); U8("pdr_q8", x->pdr_q8);
        U16("age_ms", x->age_ms); U8("hops", x->hops);
    }
    c->obj = parent;
    return 0;
}
static int zone_status_fields(Ctx *c, pm_zone_status *m) {
    U16("epoch", m->epoch); U16("hb_seq", m->hb_seq); U8("zone_state", m->zone_state);
    U8("holder", m->holder); U32("lease_id", m->lease_id);
    U32("lease_remaining_ms", m->lease_remaining_ms); U8("run_enable", m->run_enable);
    int q = arr_len(c, "queue", &m->queue_n, PM_STATUS_MAX_QUEUE);
    int h = arr_len(c, "health", &m->health_n, PM_STATUS_MAX_HEALTH);
    if (q < 0 || h < 0) return -1;
    for (int i = 0; i < m->queue_n; i++) {
        int save = c->obj; (void)save;
        int e = idx(q, i);
        if (c->load) m->queue[i] = (uint8_t)N[e].num;
        else CHECK(m->queue[i] == N[e].num, "queue[%d]", i);
    }
    int parent = c->obj;
    for (int i = 0; i < m->health_n; i++) {
        c->obj = idx(h, i);
        U8("node", m->health[i].node); U8("health", m->health[i].health);
    }
    c->obj = parent;
    return 0;
}
#define ARRMSG(T, nm) \
    static int nm##_enc(Ctx *c, uint8_t *o, size_t cap) { T m; memset(&m, 0, sizeof m); if (nm##_fields(c, &m)) return PM_E_FIELD; return pm_##nm##_encode(&m, o, cap); } \
    static int nm##_dec(Ctx *c, const uint8_t *i, size_t n) { T m; memset(&m, 0xA5, sizeof m); int rc = pm_##nm##_decode(i, n, &m); if (rc == 0) nm##_fields(c, &m); return rc; }
ARRMSG(pm_range_obs, range_obs)
ARRMSG(pm_position_est, position_est)
ARRMSG(pm_zone_status, zone_status)
ARRMSG(pm_neighbor_report, neighbor_report)

/* COMMAND: args are a list of ints in the vectors. */
static int command_fields(Ctx *c, pm_command *m) {
    U16("command_id", m->command_id); U8("target", m->target); U8("opcode", m->opcode);
    int a = arr_len(c, "args", &m->args_len, PM_CMD_MAX_ARGS);
    if (a < 0) return -1;
    for (int i = 0; i < m->args_len; i++) {
        int e = idx(a, i);
        if (c->load) m->args[i] = (uint8_t)N[e].num;
        else CHECK(m->args[i] == N[e].num, "args[%d]", i);
    }
    return 0;
}
ARRMSG(pm_command, command)

static const struct { const char *name; int (*enc)(Ctx *, uint8_t *, size_t); int (*dec)(Ctx *, const uint8_t *, size_t); } MSGS[] = {
#define M(n) {#n, n##_enc, n##_dec}
    M(hello), M(range_obs), M(position_est), M(zone_request), M(zone_grant), M(zone_wait),
    M(zone_renew), M(zone_release), M(zone_clearance), M(zone_status), M(ack),
    {"NEIGHBOR_REPORT", neighbor_report_enc, neighbor_report_dec},
    {"COMMAND", command_enc, command_dec},
};

static void test_messages(const char *dir) {
    int root = load(dir, "messages.json");
    int nv = 0;
    for (int v = N[root].child; v >= 0; v = N[v].next, nv++) {
        uint8_t want[256], got[256];
        int vname = get(v, "name");
        char name[64]; snprintf(name, sizeof name, "%.*s", N[vname].slen, N[vname].s);
        int vmsg = get(v, "msg");
        int wn = unhex(get(v, "payload_hex"), want, sizeof want);
        int k;
        for (k = 0; k < (int)(sizeof MSGS / sizeof *MSGS); k++) if (str_is(vmsg, MSGS[k].name)) break;
        if (k == (int)(sizeof MSGS / sizeof *MSGS)) { CHECK(0, "%s: unknown msg", name); continue; }
        Ctx c = {1, get(v, "fields")};
        int rc = MSGS[k].enc(&c, got, sizeof got);
        CHECK(rc == wn && !memcmp(got, want, (size_t)wn), "%s: encode mismatch (rc=%d want %d)", name, rc, wn);
        c.load = 0;
        rc = MSGS[k].dec(&c, want, (size_t)wn);
        CHECK(rc == 0, "%s: decode rc=%d", name, rc);
        CHECK(MSGS[k].dec(&c, want, (size_t)wn - 1) != 0, "%s: short accepted", name);
        want[wn] = 0;
        CHECK(MSGS[k].dec(&c, want, (size_t)wn + 1) != 0, "%s: long accepted", name);
    }
    CHECK(nv >= 15, "only %d message vectors", nv);
}

static void test_neighbor_report_limits(void) {
    pm_neighbor_report m, d;
    uint8_t buf[128];
    memset(&m, 0, sizeof m);
    CHECK(PM_T_NEIGHBOR_REPORT == 0x02 && PM_NR_MAX == 16, "neighbor report constants");
    m.count = 0;
    CHECK(pm_neighbor_report_encode(&m, buf, sizeof buf) == 1 && buf[0] == 0, "empty report is one byte");
    CHECK(pm_neighbor_report_decode(buf, 1, &d) == 0 && d.count == 0, "empty report decodes");
    m.count = PM_NR_MAX;
    for (int i = 0; i < PM_NR_MAX; i++) {
        m.entry[i].node = (uint8_t)(i + 1); m.entry[i].rssi_ewma_dbm = PM_NR_RSSI_UNKNOWN;
        m.entry[i].age_ms = 65535; m.entry[i].hops = 2;
    }
    CHECK(pm_neighbor_report_encode(&m, buf, sizeof buf) == 97, "full report is 97 bytes");
    CHECK(pm_neighbor_report_encode(&m, buf, 96) == PM_E_SHORT, "short buffer refused");
    CHECK(pm_neighbor_report_decode(buf, 97, &d) == 0 && d.count == 16 &&
          d.entry[15].rssi_ewma_dbm == -128 && d.entry[15].age_ms == 65535, "full report decodes");
    m.count = PM_NR_MAX + 1;
    CHECK(pm_neighbor_report_encode(&m, buf, sizeof buf) == PM_E_FIELD, "count 17 refused on encode");
    memset(buf, 0, sizeof buf); buf[0] = 17;
    CHECK(pm_neighbor_report_decode(buf, 1 + 17 * 6, &d) == PM_E_FIELD, "count 17 refused on decode");
    CHECK(pm_neighbor_report_decode(buf, 0, &d) == PM_E_SHORT, "empty input refused");
}

static void test_frames(const char *dir) {
    int root = load(dir, "frames.json");
    for (int v = N[root].child; v >= 0; v = N[v].next) {
        uint8_t frame[256], payload[256], out[256];
        int fn = unhex(get(v, "frame_hex"), frame, sizeof frame);
        int pn = unhex(get(v, "payload_hex"), payload, sizeof payload);
        int hd = get(v, "header");
        pm_header h, d;
        Ctx cx = {1, hd}, *c = &cx;
        memset(&h, 0, sizeof h);
        U8("net_id", h.net_id); U8("type", h.type); U8("flags", h.flags); U8("origin", h.origin);
        U8("dst", h.dst); U8("tx_node", h.tx_node); U8("next_hop", h.next_hop);
        U8("hop_count", h.hop_count); U8("hop_limit", h.hop_limit); U16("seq", h.seq);
        U16("age_ms", h.age_ms); U16("lifetime_ms", h.lifetime_ms); U8("origin_epoch", h.origin_epoch);
        int rc = pm_frame_encode(&h, payload, (size_t)pn, out, sizeof out);
        CHECK(rc == fn && !memcmp(out, frame, (size_t)fn), "frame encode mismatch");
        const uint8_t *p;
        rc = pm_frame_decode(frame, (size_t)fn, &d, &p);
        CHECK(rc == fn && d.payload_len == pn && !memcmp(p, payload, (size_t)pn), "frame decode payload");
        c->load = 0;
        U8("net_id", d.net_id); U8("type", d.type); U8("flags", d.flags); U8("origin", d.origin);
        U8("dst", d.dst); U8("tx_node", d.tx_node); U8("next_hop", d.next_hop);
        U8("hop_count", d.hop_count); U8("hop_limit", d.hop_limit); U16("seq", d.seq);
        U16("age_ms", d.age_ms); U16("lifetime_ms", d.lifetime_ms); U8("origin_epoch", d.origin_epoch);
        CHECK(frame[0] == 0x58 && frame[1] == 0x50 && frame[2] == 2, "magic/version bytes");
    }
}

static void test_serial(const char *dir) {
    int root = load(dir, "serial.json");
    for (int v = N[root].child; v >= 0; v = N[v].next) {
        static uint8_t payload[1100], wire[1300], out[1300], pl2[1100];
        int pn = unhex(get(v, "payload_hex"), payload, sizeof payload);
        int wn = unhex(get(v, "wire_hex"), wire, sizeof wire);
        uint8_t lt = (uint8_t)N[get(v, "link_type")].num, fl = (uint8_t)N[get(v, "flags")].num;
        int rc = pm_serial_encode(lt, fl, payload, (size_t)pn, out, sizeof out);
        CHECK(rc == wn && !memcmp(out, wire, (size_t)wn), "serial encode mismatch");
        uint8_t lt2 = 0, fl2 = 0;
        rc = pm_serial_decode(wire, (size_t)wn, &lt2, &fl2, pl2, sizeof pl2);
        CHECK(rc == pn && lt2 == lt && fl2 == fl && !memcmp(pl2, payload, (size_t)pn), "serial decode");
    }
    CHECK(pm_crc16((const uint8_t *)"123456789", 9) == 0x29B1, "crc check value");
}

static void test_errors(const char *dir) {
    int root = load(dir, "errors.json");
    for (int v = N[root].child; v >= 0; v = N[v].next) {
        uint8_t b[512], pl[512], lt, fl; const uint8_t *p; pm_header h;
        int n = unhex(get(v, "hex"), b, sizeof b);
        int ek = get(v, "error"), rc, want;
        if (str_is(ek, "magic")) want = PM_E_MAGIC; else if (str_is(ek, "version")) want = PM_E_VERSION;
        else if (str_is(ek, "len")) want = PM_E_LEN; else if (str_is(ek, "short")) want = PM_E_SHORT;
        else if (str_is(ek, "field")) want = PM_E_FIELD; else if (str_is(ek, "crc")) want = PM_E_CRC;
        else want = PM_E_COBS;
        if (str_is(get(v, "kind"), "frame")) rc = pm_frame_decode(b, (size_t)n, &h, &p);
        else rc = pm_serial_decode(b, (size_t)n, &lt, &fl, pl, sizeof pl);
        CHECK(rc == want, "error vector: got %d want %d", rc, want);
    }
}

static void test_cobs_roundtrip(void) {
    static uint8_t in[700], enc[800], dec[700];
    for (int n = 0; n <= 600; n += (n < 10 ? 1 : 37))
        for (int fill = 0; fill < 3; fill++) {
            memset(in, fill, sizeof in);
            int e = pm_cobs_encode(in, (size_t)n, enc, sizeof enc);
            int d = e > 0 ? pm_cobs_decode(enc, (size_t)e, dec, sizeof dec) : -99;
            CHECK(d == n && !memcmp(in, dec, (size_t)n), "cobs roundtrip n=%d fill=%d", n, fill);
            int zeros = 0; for (int i = 0; i < e - 1; i++) zeros += enc[i] == 0;
            CHECK(e > 0 && zeros == 0 && enc[e - 1] == 0, "cobs has interior zero n=%d", n);
        }
}

static void test_enums(const char *dir) {
    static const struct { const char *group, *name; unsigned v; } E[] = {
        {"zone_state", "BOOT_GRACE", PM_ZS_BOOT_GRACE}, {"zone_state", "FREE", PM_ZS_FREE},
        {"zone_state", "GRANTED", PM_ZS_GRANTED}, {"zone_state", "CLEARING", PM_ZS_CLEARING},
        {"zone_state", "UNCERTAIN", PM_ZS_UNCERTAIN},
        {"wait_reason", "GRANTED_OTHER", PM_WAIT_GRANTED_OTHER},
        {"wait_reason", "OCCUPANCY_UNCERTAIN", PM_WAIT_OCCUPANCY_UNCERTAIN},
        {"wait_reason", "REQUESTER_POSE_INVALID", PM_WAIT_REQUESTER_POSE_INVALID},
        {"wait_reason", "BOOT_GRACE", PM_WAIT_BOOT_GRACE},
        {"wait_reason", "INTRUSION", PM_WAIT_INTRUSION}, {"wait_reason", "QUEUE", PM_WAIT_QUEUE},
        {"release_reason", "EXITED", PM_REL_EXITED},
        {"release_reason", "ABORTED_BEFORE_ENTRY", PM_REL_ABORTED_BEFORE_ENTRY},
        {"clearance_basis", "RELEASE_POSITION", PM_CLR_RELEASE_POSITION},
        {"clearance_basis", "RESTART_POSITION", PM_CLR_RESTART_POSITION},
        {"clearance_basis", "OPERATOR", PM_CLR_OPERATOR},
        {"health", "LOST", PM_HEALTH_LOST}, {"health", "DEGRADED", PM_HEALTH_DEGRADED},
        {"health", "VALID", PM_HEALTH_VALID},
        {"ack_status", "OK", PM_ACK_OK}, {"ack_status", "IGNORED", PM_ACK_IGNORED},
        {"command_opcode", "STOP", PM_OP_STOP},
        {"stop_reason", "EMERGENCY_BUTTON", PM_STOP_EMERGENCY_BUTTON},
        {"stop_reason", "OPERATOR", PM_STOP_OPERATOR},
    };
    int root = load(dir, "enums.json"), total = 0;
    for (int g = N[root].child; g >= 0; g = N[g].next) total += count(g);
    CHECK(total == (int)(sizeof E / sizeof E[0]), "enum count: vectors %d, header %d", total,
          (int)(sizeof E / sizeof E[0]));
    for (size_t i = 0; i < sizeof E / sizeof E[0]; i++) {
        int g = get(root, E[i].group), n = g >= 0 ? get(g, E[i].name) : -1;
        CHECK(n >= 0 && N[n].num == (long long)E[i].v, "enum %s.%s", E[i].group, E[i].name);
    }
}

/* COMMAND bounds and layout beyond the vectors. */
static void test_command(void) {
    pm_command m, d;
    uint8_t b[256];
    memset(&m, 0, sizeof m);
    m.command_id = 0x1234; m.target = PM_CMD_TARGET_ALL; m.opcode = PM_OP_STOP;
    m.args_len = 1; m.args[0] = PM_STOP_EMERGENCY_BUTTON;
    static const uint8_t stop[] = {0x34, 0x12, 0xFF, 0x01, 0x01, 0x01};
    int n = pm_command_encode(&m, b, sizeof b);
    CHECK(n == 6 && !memcmp(b, stop, 6), "STOP layout");
    CHECK(pm_command_decode(stop, 6, &d) == PM_OK && d.command_id == 0x1234 && d.target == 255 &&
          d.opcode == PM_OP_STOP && d.args_len == 1 && d.args[0] == 1, "STOP decode");
    CHECK(pm_command_encode(&m, b, 5) == PM_E_SHORT, "encode into a short buffer");
    m.args_len = PM_CMD_MAX_ARGS;
    CHECK(pm_command_encode(&m, b, sizeof b) == 5 + (int)PM_CMD_MAX_ARGS, "200 args fit");
    m.args_len = PM_CMD_MAX_ARGS + 1;
    CHECK(pm_command_encode(&m, b, sizeof b) == PM_E_FIELD, "201 args refused");
    memset(b, 0, sizeof b);
    b[4] = PM_CMD_MAX_ARGS + 1;
    CHECK(pm_command_decode(b, 5 + PM_CMD_MAX_ARGS + 1, &d) == PM_E_FIELD, "args_len 201 rejected");
    static const uint8_t trunc[] = {0x01, 0x00, 0xFF, 0x01, 0x02, 0x01};
    CHECK(pm_command_decode(trunc, sizeof trunc, &d) != PM_OK, "args shorter than args_len");
    CHECK(pm_command_decode(trunc, 4, &d) == PM_E_SHORT, "no args_len byte");
    static const uint8_t empty[] = {0x01, 0x00, 0x07, 0x01, 0x00};
    CHECK(pm_command_decode(empty, sizeof empty, &d) == PM_OK && d.args_len == 0, "STOP with no args decodes");
}

int main(int argc, char **argv) {
    const char *dir = argc > 1 ? argv[1] : "protocol/vectors";
    test_messages(dir); test_neighbor_report_limits(); test_frames(dir); test_serial(dir); test_errors(dir); test_enums(dir); test_cobs_roundtrip();
    test_command();
    printf("%d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
