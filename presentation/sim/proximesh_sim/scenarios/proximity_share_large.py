"""Proximity share large (ILLUSTRATIVE): thirty handheld nodes in a hall share files under the v0.4 prototype's rule
(a fresh UWB range of at most 2 m, checked before every chunk). Many transfers run at once; some are refused, some
are delivered and some are aborted when a receiver walks away. A simple model of that rule; the prototype
firmware does not run here."""
from __future__ import annotations

import math
import random

from ..trace import Recorder, rect, A_MOVING, A_WAITING, A_IN_ZONE, A_FAULT

NAME = "proximity-share-large"
TITLE = "Proximity share large"
DURATION_S = 70.0
W, H = 30.0, 18.0
N_DEVICES = 30
N_EPISODES = 32
GATE_MM = 2000          # UWB_MAX_TRANSFER_MM
FRESH_MS = 1600         # UWB_FRESH_MS
RANGE_EVERY_MS = 250    # UWB_TX_INTERVAL_MS
CHUNK = 220             # DATA_CHUNK bytes
CHUNK_MS = 20           # assumed time per chunk incl. its link-layer ACK
SIGMA_M = 0.10
MISSING = 0.05          # share of ranges that do not arrive
LOG_EVERY = 16          # chunks per logged data message
WALK = 1.3              # m/s between spots
PILLARS = [(7.0, 4.0, 7.6, 4.6), (14.5, 9.0, 15.1, 9.6), (22.0, 5.0, 22.6, 5.6), (10.0, 13.5, 10.6, 14.1),
           (25.0, 13.0, 25.6, 13.6)]
# episode kinds and weights: delivered at 0.7-1.7 m, refused beyond 2 m, refused on a stale range (the receiver's UWB
# is blocked), aborted when the receiver walks away, and close to the 2 m limit where the range noise decides
KINDS = [("deliver", 12), ("far", 4), ("stale", 3), ("walkaway", 4), ("edge", 2)]


def pos_at(script, t):
    for (t0, x0, y0), (t1, x1, y1) in zip(script, script[1:]):
        if t0 <= t <= t1:
            f = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, (x1 != x0 or y1 != y0)
    return script[-1][1], script[-1][2], False


def in_pillar(x, y, m=0.8):
    return any(p[0] - m < x < p[2] + m and p[1] - m < y < p[3] + m for p in PILLARS)


class ProximityShareLarge:
    def __init__(self, seed, duration_s=DURATION_S):
        self.rng = random.Random(seed)
        self.rec = Recorder(NAME, TITLE, "Thirty handhelds in a hall; many transfers at once, each only within 2 m on a "
                            "fresh UWB range", "ILLUSTRATIVE", [], seed, duration_s, None)
        self.duration_ms = int(duration_s * 1000)
        self.ids = ["h%d" % (i + 1) for i in range(N_DEVICES)]
        self.label = {h: "D%d" % (i + 1) for i, h in enumerate(self.ids)}
        self.scripts = {}
        self.attempts = []       # (t ms, src, dst, KiB, kind)
        self.blocked = []        # (device, t0 ms, t1 ms)
        self._plan()
        self.state = {h: [0.0, 0.0, 0.0, A_WAITING] for h in self.ids}
        self.last_range = {}
        self.xfers = []
        self.results = []        # (outcome, why)
        self.kib_delivered = 0
        self.chunk_checks = []   # (t ms, range m, age ms) of the reading behind every chunk that was sent
        self.peak = 0
        self.cum = {"delivered": 0, "refused": 0, "aborted": 0}
        self._world()

    # ------------------------------------------------------------------ planning
    def spot(self):
        while True:
            x, y = self.rng.uniform(1.5, W - 1.5), self.rng.uniform(1.5, H - 1.5)
            if not in_pillar(x, y, 1.0):
                return x, y

    def near(self, p, lo, hi):
        for _ in range(100):
            a = self.rng.uniform(0, 2 * math.pi)
            r = self.rng.uniform(lo, hi)
            q = (p[0] + r * math.cos(a), p[1] + r * math.sin(a))
            if 0.8 < q[0] < W - 0.8 and 0.8 < q[1] < H - 0.8 and not in_pillar(*q, m=0.5):
                return q, a
        return (min(max(p[0] + lo, 0.8), W - 0.8), p[1]), 0.0

    def _plan(self):
        rng = self.rng
        start = {h: self.spot() for h in self.ids}
        free = {h: (0.0, start[h]) for h in self.ids}        # device: (time free, where)
        way = {h: [(0.0, *start[h])] for h in self.ids}
        kinds = [k for k, w in KINDS for _ in range(w)]
        times = sorted(round(rng.uniform(7.0, self.duration_ms / 1000.0 - 14.0), 2) for _ in range(N_EPISODES))
        for T in times:
            kind = rng.choice(kinds)
            for _ in range(200):
                a, b = rng.sample(self.ids, 2)
                sp = self.spot()
                if kind == "far":
                    pb, _ = self.near(sp, 2.5, 4.2)
                elif kind == "edge":
                    pb, _ = self.near(sp, 1.85, 2.15)
                elif kind == "stale":
                    pb, _ = self.near(sp, 1.0, 1.6)
                else:
                    pb, _ = self.near(sp, 0.8, 1.5)
                ok = True
                for d, p in ((a, sp), (b, pb)):
                    t_free, q = free[d]
                    if t_free + math.dist(q, p) / WALK + 1.0 > T - 2.0:
                        ok = False
                if ok:
                    break
            else:
                continue
            kib = rng.choice([16, 32, 48, 64, 96]) if kind != "walkaway" else rng.choice([96, 128, 160])
            for d, p in ((a, sp), (b, pb)):
                t_free, q = free[d]
                depart = max(t_free, T - 2.0 - math.dist(q, p) / WALK)
                way[d] += [(depart, *q), (T - 2.0, *p), (T, *p)]
            end_a = T + (kib * 1024 / CHUNK) * CHUNK_MS / 1000.0 + 1.0 if kind in ("deliver", "edge") else T + 1.5
            free[a] = (end_a, sp)
            if kind == "walkaway":
                far, _ = self.near(pb, 3.8, 5.0)
                way[b] += [(T + 2.0, *pb), (T + 3.8, *far)]
                free[b] = (T + 3.8, far)
            else:
                free[b] = (end_a, pb)
            if kind == "stale":
                self.blocked.append((b, int(round((T - 3.4) * 100)) * 10, int(round((T + 4.0) * 100)) * 10))
            self.attempts.append((int(round(T * 100)) * 10, a, b, kib, kind))
        dur = self.duration_ms / 1000.0
        for h in self.ids:
            t_free, q = free[h]
            w = way[h]
            if len(w) == 1:                                   # never in an episode: wanders slowly
                t, p = 0.0, start[h]
                while t < dur:
                    t_hold = rng.uniform(2.0, 8.0)
                    nxt = self.spot()
                    tt = max(2.0, math.dist(p, nxt) / rng.uniform(0.5, 1.1))
                    w += [(t + t_hold, *p), (t + t_hold + tt, *nxt)]
                    t, p = t + t_hold + tt, nxt
            else:
                w.append((dur + 1.0, *q))
            # keep waypoint times non-decreasing
            fixed, last = [], -1.0
            for tw, x, y in w:
                tw = max(tw, last)
                fixed.append((tw, x, y))
                last = tw
            self.scripts[h] = fixed

    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        r.world["areas"] = [{"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None},
                            {"id": "hall", "kind": "room", "poly": rect(0.3, 0.3, W - 0.3, H - 0.3), "label": "Hall"}] + [
            {"id": "pillar-%d" % (i + 1), "kind": "wall", "poly": rect(*p), "label": None} for i, p in enumerate(PILLARS)]
        r.world["paths"] = []
        for h in self.ids:
            r.add_agent(h, "handheld", self.label[h])
        r.add_series("active", "Transfers in progress")
        r.add_series("delivered", "Files delivered so far")
        r.add_series("refused", "Attempts refused so far")
        r.add_series("aborted", "Transfers aborted so far")

    # ------------------------------------------------------------------ rule
    @staticmethod
    def pair(a, b):
        return tuple(sorted((a, b)))

    def is_blocked(self, h, t):
        return any(d == h and t0 <= t < t1 for d, t0, t1 in self.blocked)

    def gate(self, a, b, t):
        """The v0.4 rule: a fresh range (younger than 1.6 s) of at most 2.00 m. Returns (ok, reason, range)."""
        lr = self.last_range.get(self.pair(a, b))
        if lr is None or t - lr[0] > FRESH_MS:
            return False, "STALE", None if lr is None else lr[1]
        if lr[1] * 1000 > GATE_MM:
            return False, "OUT_OF_RANGE", lr[1]
        return True, "OK", lr[1]

    def start(self, t, src, dst, kib, kind):
        a, b = self.label[src], self.label[dst]
        ok, why, rng_m = self.gate(src, dst, t)
        if not ok:
            txt = ("%s -> %s, %d KiB: refused, range %.2f m > 2.00 m" % (a, b, kib, rng_m)) if why == "OUT_OF_RANGE" \
                else ("%s -> %s, %d KiB: refused, no UWB range in the last %.1f s" % (a, b, kib, FRESH_MS / 1000.0))
            self.rec.event(t / 1000.0, "drop", src, txt)
            self.rec.message(t / 1000.0, "request", [src, dst], False)
            self.results.append(("refused", why))
            self.cum["refused"] += 1
            return
        n = (kib * 1024 + CHUNK - 1) // CHUNK
        self.xfers.append({"src": src, "dst": dst, "kib": kib, "n": n, "sent": 0, "t0": t, "next": t})
        self.rec.event(t / 1000.0, "info", src, "%s -> %s, %d KiB: allowed at %.2f m, %d chunks" % (a, b, kib, rng_m, n))
        self.rec.message(t / 1000.0, "request", [src, dst], True)

    def step(self, t, x):
        if t < x["next"]:
            return True
        a, b = self.label[x["src"]], self.label[x["dst"]]
        ok, why, rng_m = self.gate(x["src"], x["dst"], t)    # sender checks before each chunk, receiver on each
        if not ok:
            pct = 100.0 * x["sent"] / x["n"]
            reason = ("range %.2f m > 2.00 m" % rng_m) if why == "OUT_OF_RANGE" else "range stale"
            self.rec.event(t / 1000.0, "drop", x["dst"], "%s -> %s aborted at %.0f %% (%s); %s deletes the partial file"
                           % (a, b, pct, reason, b))
            self.rec.message(t / 1000.0, "data", [x["src"], x["dst"]], False)
            self.results.append(("aborted", why))
            self.cum["aborted"] += 1
            return False
        self.chunk_checks.append((t, rng_m, t - self.last_range[self.pair(x["src"], x["dst"])][0]))
        x["sent"] += 1
        x["next"] = t + CHUNK_MS
        if x["sent"] % LOG_EVERY == 0:
            self.rec.message(t / 1000.0, "data", [x["src"], x["dst"]], True)
        if x["sent"] >= x["n"]:
            self.rec.message(t / 1000.0, "ack", [x["dst"], x["src"]], True)
            self.rec.event(t / 1000.0, "deliver", x["dst"], "%s -> %s, %d KiB delivered in %.1f s" % (
                a, b, x["kib"], (t - x["t0"]) / 1000.0))
            self.results.append(("delivered", "OK"))
            self.cum["delivered"] += 1
            self.kib_delivered += x["kib"]
            return False
        return True

    def run(self):
        attempts = {}
        for at in self.attempts:
            attempts.setdefault(at[0], []).append(at)
        for h, t0, t1 in self.blocked:
            self.rec.event(t0 / 1000.0, "fault", h, "%s's UWB radio is blocked (no line of sight): no new ranges"
                           % self.label[h])
            self.rec.event(t1 / 1000.0, "recover", h, "%s's ranges resume" % self.label[h])
        pairs = [(a, b) for i, a in enumerate(self.ids) for b in self.ids[i + 1:]]
        for t in range(0, self.duration_ms + 1, 10):
            ts = t / 1000.0
            if t % 50 == 0:
                for h in self.ids:
                    x, y, moving = pos_at(self.scripts[h], ts)
                    st = self.state[h]
                    hd = math.atan2(y - st[1], x - st[0]) if moving and (x, y) != (st[0], st[1]) else st[2]
                    st[0], st[1], st[2] = x, y, hd
                    st[3] = A_MOVING if moving else A_WAITING
            if t % RANGE_EVERY_MS == 0:
                for a, b in pairs:
                    if self.is_blocked(a, t) or self.is_blocked(b, t) or self.rng.random() < MISSING:
                        continue
                    sa, sb = self.state[a], self.state[b]
                    d = max(0.05, math.hypot(sa[0] - sb[0], sa[1] - sb[1]) + self.rng.gauss(0.0, SIGMA_M))
                    self.last_range[self.pair(a, b)] = (t, d)
            for at in attempts.get(t, ()):
                self.start(t, *at[1:4], at[4])
            if self.xfers:
                self.xfers = [x for x in self.xfers if self.step(t, x)]
                self.peak = max(self.peak, len(self.xfers))
            if t % 100 == 0:
                busy = {x["src"] for x in self.xfers} | {x["dst"] for x in self.xfers}
                agents = {}
                for h in self.ids:
                    x, y, hd, s = self.state[h]
                    if self.is_blocked(h, t):
                        s = A_FAULT
                    elif h in busy:
                        s = A_IN_ZONE
                    agents[h] = (x, y, hd, s)
                self.rec.frame(ts, agents, {}, {}, {"active": len(self.xfers), "delivered": self.cum["delivered"],
                                                    "refused": self.cum["refused"], "aborted": self.cum["aborted"]})
        return self

    def trace(self):
        r = self.rec
        r.assume("Model", "ILLUSTRATIVE: the v0.4 sharing rule replayed on scripted walks; the prototype firmware is "
                 "not running")
        r.assume("Rule (v0.4 firmware)", "share only on a UWB range younger than %.1f s and at most %.2f m; checked "
                 "before every %d-byte chunk; a failed check aborts and the receiver deletes the partial file"
                 % (FRESH_MS / 1000.0, GATE_MM / 1000.0, CHUNK))
        r.assume("UWB", "one range per pair of the %d devices every %d ms (%d pairs), error Gaussian sigma %.2f m, %.0f %% "
                 "of ranges missing; a device marked blocked gets no ranges while it is" % (
                     N_DEVICES, RANGE_EVERY_MS, N_DEVICES * (N_DEVICES - 1) // 2, SIGMA_M, MISSING * 100))
        r.assume("Transfer", "one %d-byte chunk every %d ms per transfer (assumed; the transfers do not slow each "
                 "other down); one data message drawn per %d chunks" % (CHUNK, CHUNK_MS, LOG_EVERY))
        r.assume("People", "walks and share attempts are scripted from the seed: %d attempts between pairs of devices "
                 "that walk to a spot, face each other 0.7-1.5 m apart (or 2.5-4.2 m, or 1.85-2.15 m, by episode kind), "
                 "and disperse; walking speed %.1f m/s; devices outside an episode stand or wander" % (
                     len(self.attempts), WALK))
        r.assume("Aborts", "in the 'walk away' episodes the receiver leaves its sender 2 s after the attempt, to 3.8-5 m")
        r.assume("Display", "IN_ZONE = taking part in a transfer; FAULT = no UWB ranges")
        r.claim = "Illustrates the 2 m fresh-range sharing rule of the v0.4 prototype with many devices; not a range-accuracy or throughput claim."
        res = self.results
        r.stat("Share attempts", len(res))
        r.stat("Delivered", sum(1 for k, _ in res if k == "delivered"))
        r.stat("Refused out of range", sum(1 for k, w in res if k == "refused" and w == "OUT_OF_RANGE"))
        r.stat("Refused on a stale range", sum(1 for k, w in res if k == "refused" and w == "STALE"))
        r.stat("Aborted mid-transfer", sum(1 for k, _ in res if k == "aborted"))
        r.stat("Most transfers at once", self.peak)
        r.stat("Data delivered", "%d KiB" % self.kib_delivered)
        r.stat("Devices", N_DEVICES)
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return ProximityShareLarge(seed, duration_s).run()
