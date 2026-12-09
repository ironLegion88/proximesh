"""Proximity share (ILLUSTRATIVE): handheld nodes share a file only within 2 m on a fresh UWB
range, the rule of the v0.4 prototype (firmware/ProxiMesh). A simple model of that rule; the
prototype firmware does not run here."""
from __future__ import annotations

import math
import random

from ..coordsim import Path
from ..trace import Recorder, rect, A_MOVING, A_WAITING, A_IN_ZONE, A_FAULT

NAME = "proximity-share"
TITLE = "Proximity share"
DURATION_S = 60.0
W, H = 12.0, 8.0
GATE_MM = 2000          # UWB_MAX_TRANSFER_MM
FRESH_MS = 1600         # UWB_FRESH_MS
RANGE_EVERY_MS = 250    # UWB_TX_INTERVAL_MS
CHUNK = 220             # DATA_CHUNK bytes
CHUNK_MS = 20           # assumed time per chunk incl. its link-layer ACK
SIGMA_M = 0.10
LOG_EVERY = 8           # chunks per logged data message

# (id, label, waypoints with times): the walkers' scripts, metres and seconds
SCRIPTS = {
    "h1": ("Asha", [(0, 2.0, 4.0), (8, 2.0, 4.0), (12, 5.0, 4.0), (30, 5.0, 4.0), (33, 6.0, 5.4), (46, 6.0, 5.4),
                    (49, 8.2, 5.4), (60, 8.2, 5.4)]),
    "h2": ("Ben", [(0, 6.2, 4.0), (36, 6.2, 4.0), (40, 7.6, 2.4), (60, 7.6, 2.4)]),
    "h3": ("Chen", [(0, 9.2, 6.0), (19, 9.2, 6.0), (22, 4.4, 5.2), (48, 4.4, 5.2), (51, 9.2, 6.0), (60, 9.2, 6.0)]),
}
# (start time s, sender, receiver, KiB)
ATTEMPTS = [(5.0, "h1", "h2", 32), (14.0, "h1", "h2", 32), (24.0, "h1", "h3", 16), (36.0, "h1", "h2", 96),
            (52.0, "h1", "h3", 16)]
BLOCKED = ("h3", 18.0, 47.0)   # h3's UWB radio has no line of sight to the others in this interval


def pos_at(script, t):
    pts = script[1]
    for (t0, x0, y0), (t1, x1, y1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            f = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, (x1 != x0 or y1 != y0)
    return pts[-1][1], pts[-1][2], False


class ProximityShare:
    def __init__(self, seed, duration_s=DURATION_S):
        self.rng = random.Random(seed)
        self.rec = Recorder(NAME, TITLE, "Three handhelds; files move only within 2 m on a fresh UWB range",
                            "ILLUSTRATIVE", [], seed, duration_s, None)
        self.duration_ms = int(duration_s * 1000)
        self.ids = list(SCRIPTS)
        self.state = {h: [0.0, 0.0, 0.0, A_WAITING] for h in self.ids}
        self.last_range = {}       # pair -> (t_ms, metres)
        self.xfer = None
        self.results = []
        self._world()

    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        r.world["areas"] = [
            {"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None},
            {"id": "lab", "kind": "room", "poly": rect(0.3, 0.3, 11.7, 7.7), "label": "Lab"},
            {"id": "pillar", "kind": "wall", "poly": rect(8.2, 6.2, 8.8, 7.7), "label": "Pillar"},
        ]
        r.world["paths"] = [{"id": h, "pts": [[x, y] for _, x, y in SCRIPTS[h][1]]} for h in self.ids]
        for h in self.ids:
            r.add_agent(h, "handheld", SCRIPTS[h][0])
        r.add_series("range_12", "UWB range Asha-Ben (m, last reading)")
        r.add_series("range_13", "UWB range Asha-Chen (m, last reading)")
        r.add_series("progress", "Transfer progress (%)")

    @staticmethod
    def pair(a, b):
        return tuple(sorted((a, b)))

    def true_dist(self, a, b):
        return math.hypot(self.state[a][0] - self.state[b][0], self.state[a][1] - self.state[b][1])

    def blocked(self, h, t):
        return h == BLOCKED[0] and BLOCKED[1] * 1000 <= t < BLOCKED[2] * 1000

    def gate(self, a, b, t):
        """The v0.4 rule: a fresh range (younger than 1.6 s) of at most 2.00 m. Returns (ok, reason, range)."""
        lr = self.last_range.get(self.pair(a, b))
        if lr is None or t - lr[0] > FRESH_MS:
            return False, "STALE", None if lr is None else lr[1]
        if lr[1] * 1000 > GATE_MM:
            return False, "OUT_OF_RANGE", lr[1]
        return True, "OK", lr[1]

    def run(self):
        attempts = {int(a[0] * 1000): a for a in ATTEMPTS}
        if BLOCKED:
            self.rec.event(BLOCKED[1], "fault", BLOCKED[0], "%s's UWB radio is blocked (no line of sight): no new ranges"
                           % SCRIPTS[BLOCKED[0]][0])
            self.rec.event(BLOCKED[2], "recover", BLOCKED[0], "%s's ranges resume" % SCRIPTS[BLOCKED[0]][0])
        for t in range(0, self.duration_ms + 1, 10):
            ts = t / 1000.0
            for h in self.ids:
                x, y, moving = pos_at(SCRIPTS[h], ts)
                st = self.state[h]
                hd = math.atan2(y - st[1], x - st[0]) if moving and (x, y) != (st[0], st[1]) else st[2]
                st[0], st[1], st[2] = x, y, hd
                st[3] = A_MOVING if moving else A_WAITING
            if t % RANGE_EVERY_MS == 0:
                for i, a in enumerate(self.ids):
                    for b in self.ids[i + 1:]:
                        if self.blocked(a, t) or self.blocked(b, t) or self.rng.random() < 0.05:
                            continue
                        d = max(0.05, self.true_dist(a, b) + self.rng.gauss(0.0, SIGMA_M))
                        self.last_range[self.pair(a, b)] = (t, d)
            if t in attempts:
                self.start(t, *attempts[t][1:])
            if self.xfer is not None:
                self.step(t)
            if t % 100 == 0:
                agents = {}
                for h in self.ids:
                    x, y, hd, s = self.state[h]
                    if self.blocked(h, t):
                        s = A_FAULT
                    elif self.xfer and h in (self.xfer["src"], self.xfer["dst"]):
                        s = A_IN_ZONE
                    agents[h] = (x, y, hd, s)
                r12 = self.last_range.get(("h1", "h2"), (0, 0.0))[1]
                r13 = self.last_range.get(("h1", "h3"), (0, 0.0))[1]
                prog = 100.0 * self.xfer["sent"] / self.xfer["n"] if self.xfer else 0.0
                self.rec.frame(ts, agents, {}, {}, {"range_12": r12, "range_13": r13, "progress": prog})
        return self

    def start(self, t, src, dst, kib):
        a, b = SCRIPTS[src][0], SCRIPTS[dst][0]
        ok, why, rng_m = self.gate(src, dst, t)
        if not ok:
            txt = ("%s -> %s, %d KiB: refused, %s" % (a, b, kib, "range %.2f m > 2.00 m" % rng_m)) if why == "OUT_OF_RANGE" \
                else ("%s -> %s, %d KiB: refused, no UWB range in the last %.1f s" % (a, b, kib, FRESH_MS / 1000.0))
            self.rec.event(t / 1000.0, "drop", src, txt)
            self.rec.message(t / 1000.0, "request", [src, dst], False)
            self.results.append(("refused", why))
            return
        n = (kib * 1024 + CHUNK - 1) // CHUNK
        self.xfer = {"src": src, "dst": dst, "kib": kib, "n": n, "sent": 0, "t0": t, "next": t}
        self.rec.event(t / 1000.0, "info", src, "%s -> %s, %d KiB: allowed at %.2f m, %d chunks" % (a, b, kib, rng_m, n))
        self.rec.message(t / 1000.0, "request", [src, dst], True)

    def step(self, t):
        x = self.xfer
        if t < x["next"]:
            return
        a, b = SCRIPTS[x["src"]][0], SCRIPTS[x["dst"]][0]
        ok, why, rng_m = self.gate(x["src"], x["dst"], t)   # sender checks before each chunk, receiver on each
        if not ok:
            pct = 100.0 * x["sent"] / x["n"]
            reason = ("range %.2f m > 2.00 m" % rng_m) if why == "OUT_OF_RANGE" else "range stale"
            self.rec.event(t / 1000.0, "drop", x["dst"], "%s -> %s aborted at %.0f %% (%s); %s deletes the partial file"
                           % (a, b, pct, reason, b))
            self.rec.message(t / 1000.0, "data", [x["src"], x["dst"]], False)
            self.results.append(("aborted", why))
            self.xfer = None
            return
        x["sent"] += 1
        x["next"] = t + CHUNK_MS
        if x["sent"] % LOG_EVERY == 0:
            self.rec.message(t / 1000.0, "data", [x["src"], x["dst"]], True)
        if x["sent"] >= x["n"]:
            self.rec.message(t / 1000.0, "ack", [x["dst"], x["src"]], True)
            self.rec.event(t / 1000.0, "deliver", x["dst"], "%s -> %s, %d KiB delivered in %.1f s" % (
                a, b, x["kib"], (t - x["t0"]) / 1000.0))
            self.results.append(("delivered", "OK"))
            self.xfer = None

    def trace(self):
        r = self.rec
        r.assume("Model", "ILLUSTRATIVE: the v0.4 sharing rule replayed on scripted walks; the prototype firmware is "
                 "not running")
        r.assume("Rule (v0.4 firmware)", "share only on a UWB range younger than %.1f s and at most %.2f m; checked "
                 "before every %d-byte chunk; a failed check aborts and the receiver deletes the partial file"
                 % (FRESH_MS / 1000.0, GATE_MM / 1000.0, CHUNK))
        r.assume("UWB", "one range per pair every %d ms, error Gaussian sigma %.2f m, 5 %% of ranges missing; %s "
                 "gets no ranges from %.0f s to %.0f s" % (RANGE_EVERY_MS, SIGMA_M, SCRIPTS[BLOCKED[0]][0],
                                                           BLOCKED[1], BLOCKED[2]))
        r.assume("Transfer", "one %d-byte chunk every %d ms (assumed); one data message drawn per %d chunks"
                 % (CHUNK, CHUNK_MS, LOG_EVERY))
        r.assume("People", "walks and share attempts are scripted")
        r.assume("Display", "IN_ZONE = taking part in a transfer; FAULT = no UWB ranges")
        r.claim = "Illustrates the 2 m fresh-range sharing rule of the v0.4 prototype; not a range-accuracy or throughput claim."
        r.stat("Share attempts", len(self.results))
        r.stat("Delivered", sum(1 for k, _ in self.results if k == "delivered"))
        r.stat("Refused out of range", sum(1 for k, w in self.results if k == "refused" and w == "OUT_OF_RANGE"))
        r.stat("Refused on a stale range", sum(1 for k, w in self.results if k == "refused" and w == "STALE"))
        r.stat("Aborted mid-transfer", sum(1 for k, _ in self.results if k == "aborted"))
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return ProximityShare(seed, duration_s).run()
