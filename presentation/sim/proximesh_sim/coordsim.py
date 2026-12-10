"""Harness that runs the real zone kernels (core/coord pm_coord and pm_client) in a model world.

The harness follows the integration contract in pm_coord.h and pm_client.h:
  - a coordinator boot reads the persisted epoch and holder record, stores epoch + 1 and calls
    pm_coord_init() with both;
  - frames whose header age is at or past their lifetime are dropped before any kernel call;
  - pm_coord_tick() and pm_client_tick() run every DT_MS (10 ms);
  - after every coordinator call a pending holder record is written to the node's model
    non-volatile store and acknowledged with pm_coord_persist_done() before pm_coord_pop()
    is called, so no GRANT or CLEARANCE leaves before the record it reflects is stored;
  - vehicles move only while pm_client_run_enabled(), cross a stop line only while
    pm_client_may_enter(), and move inside a zone only while pm_client_may_move_in_zone().
Everything around the kernels (motion, radio, localisation, clocks) is a model; see each
scenario's assumptions.
"""
from __future__ import annotations

import heapq
import math
import random

from . import core
from .core import (CO_ACK, CO_ALERT, CO_CLEARANCE, CO_EVENT, CO_GRANT, CO_STATUS, CO_WAIT, EV_GRANT_EVAC,
                   EV_GRANT_NEW, EV_GRANT_RENEW, EV_OPERATOR_CLEAR, EV_OUTBOX_FULL, EV_RELEASE_ACCEPT,
                   EV_RELEASE_DECL, EV_RELEASE_IGNORED, EV_STATE, EV_INTRUSION_CLEAR, EV_DROP_DUP, EV_DROP_STALE,
                   EV_DROP_INVALID, ZS_BOOT_GRACE, ZS_FREE, ZS_GRANTED, ZS_CLEARING, ZS_UNCERTAIN, ZS_NAMES,
                   WAIT_NAMES, WHY_NAMES, ALERT_NAMES, T_ZONE_REQUEST, T_ZONE_RENEW, T_ZONE_RELEASE,
                   MODE_MULTILAT_2D, STATE_VALID, lease_epoch, lease_ctr)
from .trace import Z_FREE, Z_HELD, Z_NO_COORD, N_DOWN, N_UP, N_ALERT

DT_MS = 10            # kernel call period (pm_coord.h: every 10-20 ms)
FRAME_MS = 100        # trace sample period
EST_MS = 100          # position estimate period per vehicle
LOC_LATENCY_MS = 20   # age of an estimate when the vehicle publishes it
HOP_DELAY_MS = (2.0, 6.0)
HOP_LOSS = 0.02
HB_LOG_EVERY = 7      # log one heartbeat in seven (about 1 s) in the trace's message list
WHY_EXPIRED = 5


def mm(x):
    return int(round(x * 1000.0))


def lease_str(lease):
    return "%d:%d" % (lease_epoch(lease), lease_ctr(lease)) if lease else "none"


class Clock:
    """A node's local millisecond clock: random offset and a constant rate error within +-100 ppm."""

    def __init__(self, rng):
        self.off = rng.randrange(1 << 30)
        self.ppm = rng.randint(-100, 100)

    def local(self, t_ms):
        return (self.off + t_ms + (t_ms * self.ppm) // 1000000) & 0xFFFFFFFF


class Path:
    """Polyline with arc-length parameter s (metres)."""

    def __init__(self, pts):
        self.pts = [(float(x), float(y)) for x, y in pts]
        self.cum = [0.0]
        for (x0, y0), (x1, y1) in zip(self.pts, self.pts[1:]):
            self.cum.append(self.cum[-1] + math.hypot(x1 - x0, y1 - y0))
        self.length = self.cum[-1]

    def at(self, s):
        s = min(max(s, 0.0), self.length)
        for i in range(len(self.pts) - 1):
            if s <= self.cum[i + 1] or i == len(self.pts) - 2:
                (x0, y0), (x1, y1) = self.pts[i], self.pts[i + 1]
                seg = self.cum[i + 1] - self.cum[i]
                f = 0.0 if seg <= 0 else (s - self.cum[i]) / seg
                return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, math.atan2(y1 - y0, x1 - x0)
        x, y = self.pts[-1]
        return x, y, 0.0


class Msg:
    __slots__ = ("kind", "src", "dst", "zone", "sent", "lifetime", "hops", "body", "log", "ctype")

    def __init__(self, kind, src, dst, zone, sent, lifetime, body, hops=1, log=None, ctype=0):
        self.kind, self.src, self.dst, self.zone = kind, src, dst, zone
        self.sent, self.lifetime, self.body, self.hops, self.log, self.ctype = sent, lifetime, body, hops, log, ctype


class Radio:
    """Per-hop delay uniform in HOP_DELAY_MS and independent loss HOP_LOSS per hop."""

    def __init__(self, rng, delay=HOP_DELAY_MS, loss=HOP_LOSS):
        self.rng, self.delay, self.loss = rng, delay, loss
        self.q = []
        self.seq = 0
        self.sent = self.lost = 0

    def send(self, t, msg):
        self.sent += 1
        d = 0.0
        for _ in range(msg.hops):
            if self.rng.random() < self.loss:
                self.lost += 1
                if msg.log is not None:
                    msg.log["ok"] = False
                return False
            d += self.rng.uniform(*self.delay)
        self.seq += 1
        heapq.heappush(self.q, (t + d, self.seq, msg))
        return True

    def due(self, t):
        out = []
        while self.q and self.q[0][0] <= t:
            out.append(heapq.heappop(self.q)[2])
        return out


class CoordNode:
    """A coordinator node: one pm_coord kernel, its model non-volatile store and its power state."""

    def __init__(self, world, nid, zone, label, timing, geom, epoch0):
        self.w, self.nid, self.zone, self.label = world, nid, zone, label
        self.timing, self.geom = timing, geom
        self.node = 200 + zone                 # node ID used as frame origin
        self.clock = Clock(world.rng)
        self.nvs_epoch = epoch0                # persisted epoch
        self.nvs_rec = core.HolderRec()        # persisted holder record (holder 0 = none)
        self.k = None
        self.alive = False
        self.persists = 0
        self.boots = 0
        self.last_holder = 0                   # S3 monitor
        self.cleared = True
        self.wait_logged = {}

    def local(self, t):
        return self.clock.local(t)

    def boot(self, t):
        self.nvs_epoch = (self.nvs_epoch + 1) & 0xFFFF   # stored before init
        rec = core.HolderRec(self.nvs_rec.holder, self.nvs_rec.prev, self.nvs_rec.cur)
        self.k = core.CoordKernel(self.timing, self.geom, self.nvs_epoch, rec, self.local(t))
        self.alive = True
        self.boots += 1
        self.last_holder = rec.holder
        self.cleared = rec.holder == 0
        self.wait_logged = {}
        self.after_call(t)

    def unplug(self):
        self.alive = False
        self.k = None   # RAM state and unsent outputs are gone; the store survives

    def after_call(self, t):
        rec = self.k.persist_pending()
        if rec is not None:
            self.nvs_rec = core.HolderRec(rec.holder, rec.prev, rec.cur)
            self.persists += 1
            self.k.persist_done()
        while True:
            o = self.k.pop()
            if o is None:
                break
            self.w.on_coord_output(self, t, o)


class Mobile:
    """A vehicle or robot: pose, motion state, clock and one pm_client per zone it may use."""

    def __init__(self, world, aid, node, label, l_front, l_rear, half_width):
        self.w, self.aid, self.node, self.label = world, aid, node, label
        self.l_front, self.l_rear, self.half_width = l_front, l_rear, half_width
        self.clock = Clock(world.rng)
        self.clients = {}
        self.x = self.y = self.h = 0.0
        self.v = 0.0
        self.radio_on = True        # zone clients run and receive
        self.est_on = True          # position estimates are published
        self.drive_ok = True
        self.est_phase = world.rng.randrange(0, EST_MS, DT_MS)
        self.was_running = False
        self.state = 0

    def local(self, t):
        return self.clock.local(t)

    def footprint(self):
        """Axis-aligned bounds of the footprint (headings in the scenarios are axis-aligned)."""
        c, s = abs(math.cos(self.h)), abs(math.sin(self.h))
        hx = c * max(self.l_front, self.l_rear) + s * self.half_width
        hy = s * max(self.l_front, self.l_rear) + c * self.half_width
        return self.x - hx, self.y - hy, self.x + hx, self.y + hy

    def overlaps(self, box):
        x0, y0, x1, y1 = self.footprint()
        return x1 > box[0] and x0 < box[2] and y1 > box[1] and y0 < box[3]


class CoordWorld:
    """Base for the SIMULATED scenarios: radio, localiser, kernel glue, monitors and trace hooks."""

    sigma_valid = 0.10       # m, 1-sigma of a VALID estimate
    noise_clip = 2.45        # A1: the estimate error never exceeds k sigma (k = 2.45, as in the zone check)

    def __init__(self, seed, rec):
        self.seed = seed
        self.rng = random.Random(seed)
        self.rec = rec
        self.radio = Radio(self.rng)
        self.coords = {}      # zone -> CoordNode
        self.mobs = []
        self.mob_by_node = {}
        self.t = 0
        self.stats = {"grant_new": 0, "grant_renew": 0, "grant_evac": 0, "release_accept": 0, "expired": 0,
                      "clearance": 0, "alerts": 0, "waits": 0, "drop_stale": 0, "drop_dup": 0, "drop_invalid": 0,
                      "outbox_full": 0}
        self.violations = []  # (t, text): monitor failures; the tests require none
        self.max_in_zone = {}
        self.entries = []     # (t, aid, zone, lease_valid, may_enter)
        self.hb_count = {}

    # ---------------------------------------------------------------- setup helpers
    def add_coord(self, nid, zone, label, timing, geom, epoch0):
        node = CoordNode(self, nid, zone, label, timing, geom, epoch0)
        self.coords[zone] = node
        self.max_in_zone[zone] = 0
        return node

    def add_mobile(self, mob):
        self.mobs.append(mob)
        self.mob_by_node[mob.node] = mob
        return mob

    def zone_box(self, zone):
        g = self.coords[zone].geom
        return g.x_min_mm / 1000.0, g.y_min_mm / 1000.0, g.x_max_mm / 1000.0, g.y_max_mm / 1000.0

    def violation(self, t, text):
        self.violations.append((round(t / 1000.0, 2), text))

    def aid_of(self, node):
        m = self.mob_by_node.get(node)
        return m.aid if m else None

    def label_of(self, node):
        m = self.mob_by_node.get(node)
        return m.label if m else "node %d" % node

    # ---------------------------------------------------------------- localiser
    def localise(self, t):
        for m in self.mobs:
            if not m.est_on or (t - m.est_phase) % EST_MS:
                continue
            sig = self.sigma_valid
            ex, ey = self.rng.gauss(0.0, sig), self.rng.gauss(0.0, sig)
            r = math.hypot(ex, ey)
            if r > self.noise_clip * sig:
                f = self.noise_clip * sig / r
                ex, ey = ex * f, ey * f
            x_mm, y_mm = mm(m.x + ex), mm(m.y + ey)
            acq_local = (m.local(t) - LOC_LATENCY_MS) & 0xFFFFFFFF
            pose = core.PoseSum(MODE_MULTILAT_2D, STATE_VALID, x_mm, y_mm, 0)
            for z, cl in m.clients.items():
                cl.set_pose(pose, acq_local)
                est = core.Est(MODE_MULTILAT_2D, STATE_VALID, x_mm, y_mm, mm(sig), LOC_LATENCY_MS,
                               self.coords[z].geom.reg_version)
                self.radio.send(t, Msg("est", m.node, z, z, t, 500, est))

    # ---------------------------------------------------------------- outputs
    def log_msg(self, t, kind, path, ok=True):
        return self.rec.message(t / 1000.0, kind, path, ok)

    def status_audience(self, zone, mob):
        return True

    def on_coord_output(self, node, t, o):
        k = o.kind
        if k == CO_EVENT:
            self.on_coord_event(node, t, o.u.event)
            return
        if k == CO_ALERT:
            self.stats["alerts"] += 1
            self.rec.event(t / 1000.0, "alert", node.nid, "%s: ALERT %s (%s)" % (
                node.label, ALERT_NAMES.get(o.u.alert.code, "?"), self.label_of(o.u.alert.mobile)))
            return
        if k == CO_CLEARANCE:
            self.stats["clearance"] += 1
            node.cleared = True
        if k in (CO_GRANT, CO_WAIT):
            dst = [self.mob_by_node[o.dst]] if o.dst in self.mob_by_node else []
        else:
            dst = [m for m in self.mobs if node.zone in m.clients]
        for m in dst:
            log = None
            if k == CO_GRANT:
                log = self.log_msg(t, "grant", [node.nid, m.aid])
            elif k == CO_WAIT:
                self.stats["waits"] += 1
                log = self.log_msg(t, "wait", [node.nid, m.aid])
            elif k == CO_ACK:
                if o.u.ack.acked_origin == m.node:
                    log = self.log_msg(t, "ack", [node.nid, m.aid])
            elif k == CO_CLEARANCE:
                if self.status_audience(node.zone, m):
                    log = self.log_msg(t, "status", [node.nid, m.aid])
            elif k == CO_STATUS:
                if o.u.status.hb_seq % HB_LOG_EVERY == 0 and self.status_audience(node.zone, m):
                    log = self.log_msg(t, "status", [node.nid, m.aid])
            # one output struct per pop; receivers only read it, so destinations share it
            self.radio.send(t, Msg("c2v", node.node, m.node, node.zone, t, o.lifetime_ms, o, log=log, ctype=k))

    def on_coord_event(self, node, t, e):
        code, ts, who, zl = e.code, t / 1000.0, node.nid, node.label
        mob = self.label_of(e.mobile) if e.mobile else "-"
        if code == EV_STATE:
            a, b, why = e.a, e.b, e.value
            if a == b:
                self.rec.event(ts, "recover", who, "%s coordinator boots: epoch %d, persisted holder %s, lease %s; "
                               "BOOT_GRACE" % (zl, node.nvs_epoch, mob if e.mobile else "none", lease_str(e.lease_id)))
                return
            if a == ZS_GRANTED and b == ZS_FREE:
                self.violation(t, "S8: %s GRANTED -> FREE" % zl)
            if why == WHY_EXPIRED:
                self.stats["expired"] += 1
            kind = "expire" if why == WHY_EXPIRED else "info"
            self.rec.event(ts, kind, who, "%s: %s -> %s (%s)" % (zl, ZS_NAMES[a], ZS_NAMES[b],
                                                                 WHY_NAMES[why] if why < len(WHY_NAMES) else why))
        elif code in (EV_GRANT_NEW, EV_GRANT_EVAC):
            evac = code == EV_GRANT_EVAC
            self.stats["grant_evac" if evac else "grant_new"] += 1
            if node.last_holder and e.mobile != node.last_holder and not node.cleared:
                self.violation(t, "S3: %s granted to %s without a CLEARANCE" % (zl, mob))
            node.last_holder = e.mobile
            node.cleared = False
            node.wait_logged.pop(e.mobile, None)
            self.rec.event(ts, "grant", who, "%s: %s lease %s to %s" % (
                zl, "evacuation GRANT" if evac else "GRANT", lease_str(e.lease_id), mob))
        elif code == EV_GRANT_RENEW:
            self.stats["grant_renew"] += 1
            self.rec.event(ts, "grant", who, "%s: lease %s renewed for %s" % (zl, lease_str(e.lease_id), mob))
        elif code == EV_RELEASE_ACCEPT:
            self.stats["release_accept"] += 1
            self.rec.event(ts, "release", who, "%s: RELEASE of lease %s from %s accepted" % (
                zl, lease_str(e.lease_id), mob))
        elif code == EV_RELEASE_IGNORED:
            self.rec.event(ts, "info", who, "%s: RELEASE of lease %s from %s acknowledged, ignored (%s)" % (
                zl, lease_str(e.lease_id), mob, ZS_NAMES[e.a] if e.a < 5 else e.a))
        elif code == EV_RELEASE_DECL:
            self.rec.event(ts, "release", who, "%s: %s declares no lease" % (zl, mob))
        elif code == EV_OPERATOR_CLEAR:
            self.rec.event(ts, "info", who, "%s: operator CLEAR %s" % (zl, "accepted" if e.a else "ignored"))
        elif code == EV_INTRUSION_CLEAR:
            self.rec.event(ts, "info", who, "%s: intrusion by %s cleared" % (zl, mob))
        elif code == EV_DROP_STALE:
            self.stats["drop_stale"] += 1
        elif code == EV_DROP_DUP:
            self.stats["drop_dup"] += 1
        elif code == EV_DROP_INVALID:
            self.stats["drop_invalid"] += 1
        elif code == EV_OUTBOX_FULL:
            self.stats["outbox_full"] += 1
            self.violation(t, "%s outbox overflow" % zl)

    def flush_client(self, t, mob, zone):
        cl = mob.clients[zone]
        node = self.coords[zone]
        while True:
            o = cl.pop()
            if o is None:
                break
            kind = {T_ZONE_REQUEST: "request", T_ZONE_RENEW: "renew", T_ZONE_RELEASE: "release"}[o.type]
            log = self.log_msg(t, kind, [mob.aid, node.nid])
            self.radio.send(t, Msg("v2c", mob.node, zone, zone, t, o.lifetime_ms, o, log=log))

    # ---------------------------------------------------------------- delivery
    def deliver(self, t, m):
        age = t - m.sent
        if age >= m.lifetime:
            if m.log is not None:
                m.log["ok"] = False
            return
        rx = core.Rx(0, m.hops - 1, min(int(age), 0xFFFF))
        if m.kind == "c2v":
            mob = self.mob_by_node[m.dst]
            if not mob.radio_on:
                if m.log is not None:
                    m.log["ok"] = False
                return
            rx.src = m.src
            cl = mob.clients[m.zone]
            lt = mob.local(t)
            o = m.body
            k = o.kind
            if k == CO_STATUS:
                cl.on_status(lt, rx, o.u.status)
            elif k == CO_GRANT:
                cl.on_grant(lt, rx, o.u.grant)
            elif k == CO_WAIT:
                cl.on_wait(lt, rx, o.u.wait)
                self.on_wait_delivered(t, mob, m.zone, o.u.wait)
            elif k == CO_ACK:
                cl.on_ack(lt, rx, o.u.ack)
            elif k == CO_CLEARANCE:
                cl.on_clearance(lt, rx, o.u.clearance)
            self.flush_client(t, mob, m.zone)
            return
        node = self.coords[m.zone]
        if not node.alive:
            if m.log is not None:
                m.log["ok"] = False
            return
        rx.src = m.src
        lc = node.local(t)
        if m.kind == "est":
            e = m.body
            e.age_ms = LOC_LATENCY_MS + int(age) + 10 * (rx.hop_count + 1)   # receiver's upper bound
            node.k.on_estimate(lc, m.src, e)
        else:
            o = m.body
            if o.type == T_ZONE_REQUEST:
                node.k.on_request(lc, rx, o.u.request)
            elif o.type == T_ZONE_RENEW:
                node.k.on_renew(lc, rx, o.u.renew)
            else:
                node.k.on_release(lc, rx, o.u.release)
        node.after_call(t)

    def on_wait_delivered(self, t, mob, zone, w):
        """Logs a WAIT once per vehicle and reason, except the routine ones of a busy zone."""
        node = self.coords[zone]
        if w.reason in (0, 5):   # GRANTED_OTHER, QUEUE
            return
        if w.reason == 1 and node.alive and node.k.state != ZS_UNCERTAIN:   # OCCUPANCY_UNCERTAIN while CLEARING
            return
        last = node.wait_logged.get(mob.node)
        if last != w.reason:
            node.wait_logged[mob.node] = w.reason
            self.rec.event(t / 1000.0, "wait", mob.aid, "%s: WAIT %s to %s%s" % (
                node.label, WAIT_NAMES[w.reason] if w.reason < len(WAIT_NAMES) else w.reason, mob.label,
                " (queue %d)" % w.queue_pos if w.queue_pos else ""))

    # ---------------------------------------------------------------- monitors and frames
    def monitor(self, t):
        for z, node in self.coords.items():
            box = self.zone_box(z)
            inside = [m for m in self.mobs if m.overlaps(box)]
            n = len(inside)
            if n > self.max_in_zone[z]:
                self.max_in_zone[z] = n
            if n > 1:
                self.violation(t, "two vehicles in %s: %s" % (node.label, ", ".join(m.label for m in inside)))
            holders = [m for m in self.mobs if m.radio_on and z in m.clients and m.clients[z].lease_valid(m.local(t))]
            if len(holders) > 1:
                self.violation(t, "S1: two valid leases for %s" % node.label)

    def zone_frame(self, z, t):
        node = self.coords[z]
        if not node.alive:
            return Z_NO_COORD, self.aid_of(node.nvs_rec.holder), None
        st = node.k.state
        holder = self.aid_of(node.k.record.holder)
        lease = None
        if st == ZS_GRANTED:
            rem = (node.k.lease_end - node.local(t)) & 0xFFFFFFFF
            lease = rem if rem < 0x80000000 else 0
        if st == ZS_BOOT_GRACE:
            return Z_NO_COORD, holder, None
        if st == ZS_FREE:
            return Z_FREE, None, None
        return Z_HELD, holder, lease

    def node_frame(self, z):
        node = self.coords[z]
        if not node.alive:
            return N_DOWN
        if node.k.state == ZS_UNCERTAIN or node.k.intrusion:
            return N_ALERT
        return N_UP

    def tick_coords(self, t):
        for node in self.coords.values():
            if node.alive:
                node.k.tick(node.local(t))
                node.after_call(t)

    def deliver_due(self, t):
        for m in self.radio.due(t):
            self.deliver(t, m)


class ScaledCoordWorld(CoordWorld):
    """CoordWorld for the large scenarios: the monitor computes each footprint once per step instead of
    once per zone, which gives the same checks with many zones and mobiles."""

    def monitor(self, t):
        boxes = {z: self.zone_box(z) for z in self.coords}
        prints = [(m, m.footprint()) for m in self.mobs]
        for z, node in self.coords.items():
            b = boxes[z]
            inside = [m for m, f in prints if f[2] > b[0] and f[0] < b[2] and f[3] > b[1] and f[1] < b[3]]
            n = len(inside)
            if n > self.max_in_zone[z]:
                self.max_in_zone[z] = n
            if n > 1:
                self.violation(t, "two vehicles in %s: %s" % (node.label, ", ".join(m.label for m in inside)))
            holders = [m for m in self.mobs if m.radio_on and z in m.clients and m.clients[z].lease_valid(m.local(t))]
            if len(holders) > 1:
                self.violation(t, "S1: two valid leases for %s" % node.label)
