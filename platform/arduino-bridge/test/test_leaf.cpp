// Host tests for the leaf client logic: duplicate window, ring queue, frame validation (net, own, dst,
// hop, expiry), the run_enable clock and frame building.
#include <stdio.h>
#include <string.h>

#include "pm_leaf_core.h"
#include "pm_ring.h"

static int g_fail, g_checks;
#define CHECK(c) do { g_checks++; if (!(c)) { g_fail++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

using namespace pm;

// ---------------------------------------------------------------- dedup
static void test_dedup() {
  Dedup d;
  d.reset();
  CHECK(d.check(5, 1, 100, 0) == DEDUP_NEW);
  CHECK(d.check(5, 1, 100, 1) == DEDUP_DUPLICATE);
  CHECK(d.check(5, 1, 101, 2) == DEDUP_NEW);
  CHECK(d.check(5, 1, 99, 3) == DEDUP_NEW);        // late, not yet seen
  CHECK(d.check(5, 1, 99, 4) == DEDUP_DUPLICATE);
  CHECK(d.check(5, 1, 101, 5) == DEDUP_DUPLICATE);
  CHECK(d.check(5, 1, 164, 6) == DEDUP_NEW);       // jump of 63: 101 is now 63 behind, still inside
  CHECK(d.check(5, 1, 101, 7) == DEDUP_DUPLICATE);
  CHECK(d.check(5, 1, 100, 8) == DEDUP_STALE);     // 64 behind the highest: outside the window
  CHECK(d.check(5, 1, 90, 9) == DEDUP_STALE);
  CHECK(d.check(5, 1, 300, 10) == DEDUP_NEW);      // jump >= 64 clears the window
  CHECK(d.check(5, 1, 164, 11) == DEDUP_STALE);
  // new epoch resets
  CHECK(d.check(5, 2, 10, 12) == DEDUP_NEW);
  CHECK(d.check(5, 2, 10, 13) == DEDUP_DUPLICATE);
  // other origin independent
  CHECK(d.check(6, 2, 10, 14) == DEDUP_NEW);
  // seq wrap
  CHECK(d.check(7, 0, 65534, 0) == DEDUP_NEW);
  CHECK(d.check(7, 0, 1, 1) == DEDUP_NEW);
  CHECK(d.check(7, 0, 65535, 2) == DEDUP_NEW);
  CHECK(d.check(7, 0, 65535, 3) == DEDUP_DUPLICATE);
  // idle expiry after 30 s: the origin is forgotten
  CHECK(d.check(8, 0, 50, 0) == DEDUP_NEW);
  CHECK(d.check(8, 0, 50, 29000) == DEDUP_DUPLICATE);
  CHECK(d.check(8, 0, 50, 29000 + 30001) == DEDUP_NEW);
  // millisecond counter wrap
  CHECK(d.check(9, 0, 1, 0xFFFFFF00u) == DEDUP_NEW);
  CHECK(d.check(9, 0, 1, 0x00000100u) == DEDUP_DUPLICATE);
  // table pressure: 20 origins, the table keeps working
  Dedup e;
  e.reset();
  for (uint8_t o = 1; o <= 20; o++) CHECK(e.check(o, 0, 1, o) == DEDUP_NEW);
  CHECK(e.check(20, 0, 1, 30) == DEDUP_DUPLICATE);
}

// ---------------------------------------------------------------- ring
static void test_ring() {
  Ring<4> r;
  uint8_t mac[6] = {1, 2, 3, 4, 5, 6}, b[250];
  memset(b, 7, sizeof b);
  CHECK(r.peek() == nullptr);
  CHECK(r.push(mac, b, 20, 111));
  CHECK(r.push(mac, b, 250, 112));
  CHECK(r.push(mac, b, 5, 113));
  CHECK(!r.push(mac, b, 5, 114));  // 3 usable of 4
  CHECK(r.dropped() == 1);
  CHECK(!r.push(mac, b, 251, 1));
  CHECK(!r.push(mac, b, 0, 1));
  CHECK(r.oversize() == 2);
  const RxSlot* s = r.peek();
  CHECK(s && s->len == 20 && s->rx_ms == 111 && s->mac[5] == 6);
  r.pop();
  s = r.peek();
  CHECK(s && s->len == 250);
  r.pop();
  r.pop();
  CHECK(r.peek() == nullptr);
  CHECK(r.push(mac, b, 5, 1));  // wraps around
}

// ---------------------------------------------------------------- core helpers
struct Wire {
  uint8_t buf[PM_MAX_FRAME];
  size_t len;
};

static pm_header hdr(uint8_t type, uint8_t origin, uint16_t seq) {
  pm_header h;
  memset(&h, 0, sizeof h);
  h.net_id = 1;
  h.type = type;
  h.origin = origin;
  h.dst = PM_NODE_BROADCAST;
  h.tx_node = origin;
  h.next_hop = PM_NODE_BROADCAST;
  h.hop_limit = 6;
  h.seq = seq;
  h.lifetime_ms = 500;
  h.origin_epoch = 3;
  return h;
}

static Wire status_frame(const pm_header& h, uint16_t epoch, uint16_t hb, uint8_t run_enable) {
  pm_zone_status s;
  memset(&s, 0, sizeof s);
  s.epoch = epoch;
  s.hb_seq = hb;
  s.zone_state = 1;
  s.holder = 7;
  s.lease_id = 0x00010002u;
  s.lease_remaining_ms = 4000;
  s.run_enable = run_enable;
  s.queue_n = 1;
  s.queue[0] = 9;
  uint8_t pl[PM_MAX_PAYLOAD];
  int n = pm_zone_status_encode(&s, pl, sizeof pl);
  Wire w;
  int r = pm_frame_encode(&h, pl, (size_t)n, w.buf, sizeof w.buf);
  w.len = r > 0 ? (size_t)r : 0;
  return w;
}

static Wire grant_frame(const pm_header& h, uint32_t req, uint32_t lease) {
  pm_zone_grant g = {req, lease, 8000, 3000, 7000};
  uint8_t pl[PM_MAX_PAYLOAD];
  int n = pm_zone_grant_encode(&g, pl, sizeof pl);
  Wire w;
  int r = pm_frame_encode(&h, pl, (size_t)n, w.buf, sizeof w.buf);
  w.len = r > 0 ? (size_t)r : 0;
  return w;
}

static LeafConfig cfg() {
  LeafConfig c;
  c.net_id = 1;
  c.node_id = 20;
  c.origin_epoch = 9;
  c.seq_start = 65534;
  return c;
}

static RxVerdict feed(LeafCore& c, const Wire& w, uint32_t t) { return c.onFrame(w.buf, w.len, t); }

// ---------------------------------------------------------------- validation
static void test_validation() {
  LeafCore c;
  c.begin(cfg(), 0);
  pm_header h = hdr(PM_T_ZONE_STATUS, 254, 1);

  CHECK(c.onFrame(nullptr, 0, 0) == RX_BAD_FRAME);
  uint8_t junk[30] = {0};
  CHECK(c.onFrame(junk, sizeof junk, 0) == RX_BAD_FRAME);

  Wire w = status_frame(h, 1, 1, 1);
  CHECK(w.len > 0);
  CHECK(c.onFrame(w.buf, w.len - 1, 0) == RX_BAD_FRAME);  // truncated

  pm_header bad = h;
  bad.net_id = 2;
  CHECK(feed(c, status_frame(bad, 1, 1, 1), 0) == RX_WRONG_NET);
  bad = h;
  bad.origin = 20;
  CHECK(feed(c, status_frame(bad, 1, 1, 1), 0) == RX_OWN);
  bad = h;
  bad.dst = 21;
  CHECK(feed(c, status_frame(bad, 1, 1, 1), 0) == RX_NOT_FOR_US);
  bad.dst = PM_NODE_COORDINATOR;
  CHECK(feed(c, status_frame(bad, 1, 1, 1), 0) == RX_NOT_FOR_US);

  // hop: hop_count must be below hop_limit
  bad = h;
  bad.hop_limit = 3;
  bad.hop_count = 3;
  CHECK(feed(c, status_frame(bad, 1, 1, 1), 0) == RX_HOP_LIMIT);
  bad.hop_count = 2;
  CHECK(feed(c, status_frame(bad, 1, 1, 1), 0) == RX_ACCEPTED);

  // expiry: age_ms >= lifetime_ms, and a saturated age
  LeafCore d;
  d.begin(cfg(), 0);
  bad = h;
  bad.age_ms = 500;
  CHECK(feed(d, status_frame(bad, 1, 1, 1), 0) == RX_EXPIRED);
  bad.age_ms = 499;
  bad.seq = 2;
  CHECK(feed(d, status_frame(bad, 1, 2, 1), 0) == RX_ACCEPTED);
  bad = h;
  bad.seq = 3;
  bad.flags |= PM_F_AGE_SATURATED;
  CHECK(feed(d, status_frame(bad, 1, 3, 1), 0) == RX_EXPIRED);
  CHECK(d.counters().verdict[RX_EXPIRED] == 2);

  // an expired copy does not poison the duplicate window: the same seq fresh is still accepted
  LeafCore e;
  e.begin(cfg(), 0);
  bad = h;
  bad.age_ms = 600;
  CHECK(feed(e, status_frame(bad, 1, 1, 1), 0) == RX_EXPIRED);
  CHECK(feed(e, status_frame(h, 1, 1, 1), 5) == RX_ACCEPTED);

  // duplicates and a bad payload
  LeafCore f;
  f.begin(cfg(), 0);
  CHECK(feed(f, status_frame(h, 1, 1, 1), 0) == RX_ACCEPTED);
  CHECK(feed(f, status_frame(h, 1, 1, 1), 1) == RX_DUPLICATE);
  pm_header sh = hdr(PM_T_ZONE_STATUS, 254, 50);
  uint8_t pl[4] = {1, 2, 3, 4};
  Wire w2;
  w2.len = (size_t)pm_frame_encode(&sh, pl, sizeof pl, w2.buf, sizeof w2.buf);
  CHECK(feed(f, w2, 2) == RX_BAD_PAYLOAD);
  CHECK(feed(f, w2, 3) == RX_BAD_PAYLOAD);  // still not recorded as seen

  // a type the leaf does not use
  pm_header oh = hdr(PM_T_ZONE_CLEARANCE, 254, 60);
  pm_zone_clearance cl = {1, 1, 5};
  uint8_t cp[PM_MAX_PAYLOAD];
  int cn = pm_zone_clearance_encode(&cl, cp, sizeof cp);
  Wire w3;
  w3.len = (size_t)pm_frame_encode(&oh, cp, (size_t)cn, w3.buf, sizeof w3.buf);
  CHECK(feed(f, w3, 4) == RX_IGNORED);
}

// ---------------------------------------------------------------- run_enable clock
static void test_run_enable() {
  LeafCore c;
  c.begin(cfg(), 0);
  CHECK(!c.runEnabled(0));  // fail-closed before any status
  CHECK(!c.hasPermit());

  pm_header h = hdr(PM_T_ZONE_STATUS, 254, 1);
  h.age_ms = 20;
  CHECK(feed(c, status_frame(h, 1, 1, 1), 1000) == RX_ACCEPTED);
  // expiry = 1000 + 500 - 20
  CHECK(c.permitUntilMs() == 1480);
  CHECK(c.runEnabled(1000));
  CHECK(c.runEnabled(1479));
  CHECK(!c.runEnabled(1480));
  CHECK(c.hasStatus() && c.status().holder == 7 && c.status().queue[0] == 9);

  // hop uncertainty: 2 hops = 20 ms more
  h.seq = 2;
  h.hop_count = 2;
  CHECK(feed(c, status_frame(h, 1, 2, 1), 2000) == RX_ACCEPTED);
  CHECK(c.permitUntilMs() == 2000 + 500 - 20 - 20);

  // a frame lifetime shorter than T_ctl shortens the window
  h = hdr(PM_T_ZONE_STATUS, 254, 3);
  h.lifetime_ms = 300;
  h.age_ms = 50;
  CHECK(feed(c, status_frame(h, 1, 3, 1), 3000) == RX_ACCEPTED);
  CHECK(c.permitUntilMs() == 3250);

  // age consumes the whole window: no permission
  h = hdr(PM_T_ZONE_STATUS, 254, 4);
  h.lifetime_ms = 600;
  h.age_ms = 500;
  CHECK(feed(c, status_frame(h, 1, 4, 1), 4000) == RX_ACCEPTED);  // age < lifetime so the frame is valid
  CHECK(!c.runEnabled(4000));

  // run_enable = 0 withdraws permission immediately
  h = hdr(PM_T_ZONE_STATUS, 254, 5);
  CHECK(feed(c, status_frame(h, 1, 5, 1), 5000) == RX_ACCEPTED);
  CHECK(c.runEnabled(5001));
  h.seq = 6;
  CHECK(feed(c, status_frame(h, 1, 6, 0), 5010) == RX_ACCEPTED);
  CHECK(!c.runEnabled(5011));

  // reordering: a late status with a lower hb_seq cannot grant, but a late "0" still withdraws
  h = hdr(PM_T_ZONE_STATUS, 254, 20);
  CHECK(feed(c, status_frame(h, 1, 20, 0), 6000) == RX_ACCEPTED);
  h.seq = 19;
  CHECK(feed(c, status_frame(h, 1, 19, 1), 6001) == RX_ACCEPTED);
  CHECK(!c.runEnabled(6002));
  h.seq = 21;
  CHECK(feed(c, status_frame(h, 1, 21, 1), 6003) == RX_ACCEPTED);
  CHECK(c.runEnabled(6004));
  h.seq = 18;
  CHECK(feed(c, status_frame(h, 1, 18, 0), 6005) == RX_ACCEPTED);
  CHECK(!c.runEnabled(6006));
  // a new epoch (coordinator restart) is accepted whatever its hb_seq
  h.seq = 22;
  CHECK(feed(c, status_frame(h, 2, 1, 1), 6100) == RX_ACCEPTED);
  CHECK(c.runEnabled(6101));
  CHECK(c.status().epoch == 2);

  // millisecond counter wrap
  LeafCore w;
  w.begin(cfg(), 0);
  h = hdr(PM_T_ZONE_STATUS, 254, 1);
  CHECK(feed(w, status_frame(h, 1, 1, 1), 0xFFFFFF00u) == RX_ACCEPTED);
  CHECK(w.runEnabled(0xFFFFFFF0u));
  CHECK(w.runEnabled(0x00000050u));   // 0x150 ms after receipt, still inside 500
  CHECK(!w.runEnabled(0x00000200u));  // 0x300 = 768 ms after receipt

  // a commanded hold overrides a valid permission and elapses
  LeafCore k;
  k.begin(cfg(), 0);
  h = hdr(PM_T_ZONE_STATUS, 254, 1);
  feed(k, status_frame(h, 1, 1, 1), 100);
  CHECK(k.motionPermitted(101));
  k.commandHold(110, 200);
  CHECK(!k.motionPermitted(111));
  CHECK(k.runEnabled(111));
  CHECK(!k.motionPermitted(309));
  h.seq = 2;
  feed(k, status_frame(h, 1, 2, 1), 310);
  CHECK(k.motionPermitted(311));  // hold elapsed
  k.commandHold(311, 1000);
  k.clearHold();
  CHECK(k.motionPermitted(312));
}

// ---------------------------------------------------------------- coordinator filter and GRANT
static void test_coordinator_and_grant() {
  LeafConfig cf = cfg();
  cf.coordinator_id = 254;
  LeafCore c;
  c.begin(cf, 0);
  pm_header h = hdr(PM_T_ZONE_STATUS, 99, 1);
  CHECK(feed(c, status_frame(h, 1, 1, 1), 0) == RX_WRONG_ORIGIN);
  CHECK(!c.runEnabled(1));
  h = hdr(PM_T_ZONE_STATUS, 254, 1);
  CHECK(feed(c, status_frame(h, 1, 1, 1), 0) == RX_ACCEPTED);
  CHECK(c.runEnabled(1));

  // GRANT: refused with no outstanding request, then accepted once, never revived
  pm_header g = hdr(PM_T_ZONE_GRANT_WAIT, 254, 10);
  g.dst = 20;
  CHECK(feed(c, grant_frame(g, 77, 0x10001), 10) == RX_UNEXPECTED);
  g.seq = 11;
  c.expectGrant(77, 5);
  CHECK(feed(c, grant_frame(g, 78, 0x10001), 11) == RX_UNEXPECTED);  // wrong req_id
  g.seq = 12;
  CHECK(feed(c, grant_frame(g, 77, 0x10001), 12) == RX_ACCEPTED);
  CHECK(c.grant().valid && c.grant().lease_id == 0x10001 && c.grant().lease_start_ms == 5 &&
        c.grant().lease_ms == 8000);
  CHECK(feed(c, grant_frame(g, 77, 0x10001), 13) == RX_DUPLICATE);
  g.seq = 13;
  CHECK(feed(c, grant_frame(g, 77, 0x10002), 14) == RX_UNEXPECTED);  // outstanding request already answered
  // a GRANT never grants motion permission
  LeafCore m;
  m.begin(cfg(), 0);
  m.expectGrant(77, 0);
  g.seq = 1;
  feed(m, grant_frame(g, 77, 0x10001), 1);
  CHECK(!m.runEnabled(2));

  // GRANT for another node and WAIT frames
  g.seq = 14;
  g.dst = 21;
  c.expectGrant(80, 20);
  CHECK(feed(c, grant_frame(g, 80, 1), 20) == RX_NOT_FOR_US);
  pm_header wh = hdr(PM_T_ZONE_GRANT_WAIT, 254, 40);
  pm_zone_wait ww = {80, 1, 2, 300};
  uint8_t pl[PM_MAX_PAYLOAD];
  int n = pm_zone_wait_encode(&ww, pl, sizeof pl);
  Wire w;
  w.len = (size_t)pm_frame_encode(&wh, pl, (size_t)n, w.buf, sizeof w.buf);
  CHECK(feed(c, w, 21) == RX_IGNORED);
}

// ---------------------------------------------------------------- building
static void test_build() {
  LeafCore c;
  c.begin(cfg(), 0);
  pm_hello hm;
  memset(&hm, 0, sizeof hm);
  hm.role_bitmap = 0x04;
  hm.fw_version = 0x0102;
  hm.uptime_s = 12;
  hm.battery_pct = 80;
  hm.channel = 6;
  uint8_t out[PM_MAX_FRAME];
  int n = c.buildHello(hm, out, sizeof out);
  CHECK(n > 0);
  pm_header h;
  const uint8_t* pl = nullptr;
  CHECK(pm_frame_decode(out, (size_t)n, &h, &pl) == n);
  CHECK(h.type == PM_T_HELLO && h.origin == 20 && h.tx_node == 20 && h.dst == PM_NODE_BROADCAST);
  CHECK(h.hop_count == 0 && h.hop_limit == 1 && h.lifetime_ms == 2000 && h.age_ms == 0);
  CHECK(h.seq == 65534 && h.origin_epoch == 9 && h.net_id == 1);
  pm_hello back;
  CHECK(pm_hello_decode(pl, h.payload_len, &back) == PM_OK && back.channel == 6 && back.uptime_s == 12);

  pm_pose_rec p;
  memset(&p, 0, sizeof p);
  p.target = 20;
  p.frame_id = 1;
  p.mode = PM_MODE_SURROGATE;
  p.state = PM_STATE_DEGRADED;
  p.x_mm = -1200;
  p.y_mm = 3400;
  n = c.buildPose(p, out, sizeof out);
  CHECK(n > 0);
  CHECK(pm_frame_decode(out, (size_t)n, &h, &pl) == n);
  CHECK(h.type == PM_T_POSITION_EST && h.seq == 65535 && ((h.flags >> PM_F_CLASS_SHIFT) & 3) == 1);
  pm_position_est pe;
  CHECK(pm_position_est_decode(pl, h.payload_len, &pe) == PM_OK && pe.count == 1 && pe.rec[0].x_mm == -1200);

  pm_zone_request zr;
  memset(&zr, 0, sizeof zr);
  zr.req_id = 4242;
  zr.vehicle = 20;
  zr.eta_ms = 1000;
  n = c.buildZoneRequest(zr, out, sizeof out);
  CHECK(n > 0);
  CHECK(pm_frame_decode(out, (size_t)n, &h, &pl) == n);
  CHECK(h.type == PM_T_ZONE_REQUEST && h.dst == PM_NODE_COORDINATOR && h.seq == 0);  // seq wrapped
  CHECK(c.counters().tx_built == 3);

  // too small a buffer fails and does not consume a sequence number
  CHECK(c.buildHello(hm, out, 10) < 0);
  CHECK(c.counters().tx_built == 3);

  // our own frames loop back as RX_OWN
  c.buildHello(hm, out, sizeof out);
  CHECK(c.onFrame(out, (size_t)c.buildHello(hm, out, sizeof out), 0) == RX_OWN);
}

int main() {
  test_dedup();
  test_ring();
  test_validation();
  test_run_enable();
  test_coordinator_and_grant();
  test_build();
  printf("%d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
