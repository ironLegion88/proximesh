"""Mesh failure (ILLUSTRATIVE): 20 fixed nodes send telemetry over several hops to a bridge; two
relays fail and the routes recover. A simple model; no ProxiMesh code runs here."""
from __future__ import annotations

import math
import random
from collections import deque

from ..trace import Recorder, rect, N_DOWN, N_UP, N_ALERT

NAME = "mesh-failure"
TITLE = "Mesh failure"
DURATION_S = 90.0
RANGE_M = 5.5
HOP_DELAY_MS = (2.0, 6.0)
HOP_LOSS = 0.02
RETRIES = 2                 # link-layer retries per hop
PERIOD_MS = 2000            # telemetry period per sensor
HELLO_MS = 1000
MISSED_HELLOS = 3
FAILS = [("R2", 30.0), (None, 55.0)]   # None: the live relay that carries the most nodes then
W, H = 24.0, 14.0
NODES = [
    ("B", "bridge", 1.5, 12.5), ("R1", "relay", 5.5, 9.5), ("R2", "relay", 10.0, 6.5), ("R3", "relay", 4.0, 4.5),
    ("R4", "relay", 7.0, 13.0), ("R5", "relay", 15.0, 5.5), ("R6", "relay", 12.5, 12.5),
    ("S1", "sensor", 2.0, 8.0), ("S2", "sensor", 2.0, 2.0), ("S3", "sensor", 8.5, 2.0), ("S4", "sensor", 9.0, 10.0),
    ("S5", "sensor", 13.0, 2.0), ("S6", "sensor", 15.5, 9.5), ("S7", "sensor", 21.5, 2.5), ("S8", "sensor", 22.0, 8.0),
    ("S9", "sensor", 18.0, 12.5), ("S10", "sensor", 18.0, 2.0), ("S11", "sensor", 19.5, 6.5),
    ("S12", "sensor", 21.5, 12.0), ("S13", "sensor", 6.0, 6.0),
]


class MeshFailure:
    def __init__(self, seed, duration_s=DURATION_S):
        self.rng = random.Random(seed)
        self.rec = Recorder(NAME, TITLE, "20 fixed nodes, telemetry to a bridge, two relays fail", "ILLUSTRATIVE", [],
                            seed, duration_s, None)
        self.duration_ms = int(duration_s * 1000)
        self.pos = {n: (x, y) for n, _, x, y in NODES}
        self.kind = {n: k for n, k, _, _ in NODES}
        self.ids = [n for n, _, _, _ in NODES]
        self.alive = {n: True for n in self.ids}
        self.nbr = {n: [m for m in self.ids if m != n and self.dist(n, m) <= RANGE_M] for n in self.ids}
        self.next_hop = {}
        self.hops = {}
        self.known_dead = set()
        self.detect = {}          # node -> time its neighbours notice it is gone
        self.sent = self.delivered = 0
        self.window = deque()     # (t, delivered, hops)
        self.phase = {n: self.rng.randrange(0, PERIOD_MS, 10) for n in self.ids if n != "B"}
        self._routes(0, log=False)
        self._world()

    def dist(self, a, b):
        (x0, y0), (x1, y1) = self.pos[a], self.pos[b]
        return math.hypot(x1 - x0, y1 - y0)

    def _routes(self, t, log=True):
        """Shortest hop-count routes to the bridge over links not known to be dead (BFS)."""
        dist, nh = {"B": 0}, {}
        q = deque(["B"])
        while q:
            u = q.popleft()
            for v in sorted(self.nbr[u], key=lambda v: (self.dist(u, v), v)):
                if v in dist or v in self.known_dead or u in self.known_dead:
                    continue
                dist[v] = dist[u] + 1
                nh[v] = u
                q.append(v)
        changed = [n for n in self.ids if n != "B" and nh.get(n) != self.next_hop.get(n)]
        self.next_hop, self.hops = nh, dist
        if log and changed:
            self.rec.event(t / 1000.0, "recover", "B", "Routes recomputed: %d nodes changed next hop; mean path %.1f hops"
                           % (len(changed), self.mean_hops()))

    def mean_hops(self):
        hs = [self.hops[n] for n in self.ids if n != "B" and self.alive[n] and n in self.hops]
        return sum(hs) / len(hs) if hs else 0.0

    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        r.world["areas"] = [
            {"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None},
            {"id": "office", "kind": "room", "poly": rect(0, 0, 8, 7), "label": "Office"},
            {"id": "plant", "kind": "room", "poly": rect(8, 0, 24, 7), "label": "Plant floor"},
            {"id": "store", "kind": "room", "poly": rect(0, 7, 24, 14), "label": "Store"},
            {"id": "wall-1", "kind": "wall", "poly": rect(7.9, 0, 8.1, 5.5), "label": None},
            {"id": "wall-2", "kind": "wall", "poly": rect(0, 6.9, 5.0, 7.1), "label": None},
            {"id": "wall-3", "kind": "wall", "poly": rect(9.0, 6.9, 24, 7.1), "label": None},
        ]
        r.world["nodes"] = [{"id": n, "kind": k, "x": x, "y": y, "label": "BRIDGE" if n == "B" else n}
                            for n, k, x, y in NODES]
        for n in self.ids:
            r.add_node_track(n)
        r.add_series("delivery", "Delivery ratio, last 5 s")
        r.add_series("hops", "Mean hops of delivered packets, last 5 s")
        r.add_series("broken", "Nodes routing through a failed relay")

    def send(self, t, src):
        self.sent += 1
        path, node, ok, d = [src], src, True, 0.0
        while node != "B":
            nh = self.next_hop.get(node)
            if nh is None:
                ok = False
                break
            path.append(nh)
            if not self.alive[nh]:
                ok = False
                break
            got = False
            for _ in range(RETRIES + 1):
                d += self.rng.uniform(*HOP_DELAY_MS)
                if self.rng.random() >= HOP_LOSS:
                    got = True
                    break
            if not got:
                ok = False
                break
            node = nh
            if len(path) > 12:
                ok = False
                break
        self.rec.message(t / 1000.0, "data", path, ok)
        if ok:
            self.delivered += 1
        self.window.append((t, ok, len(path) - 1))

    def run(self):
        fails = {int(ft * 1000): n for n, ft in FAILS}
        self.failed = []
        for t in range(0, self.duration_ms + 1, 10):
            if t in fails:
                n = fails[t] or max((r for r in self.ids if self.kind[r] == "relay" and self.alive[r]),
                                    key=lambda r: (self.load(r), r))
                self.failed.append((n, t / 1000.0))
                self.alive[n] = False
                users = self.load(n)
                self.detect[n] = t + MISSED_HELLOS * HELLO_MS + self.rng.randrange(0, HELLO_MS, 10)
                self.rec.event(t / 1000.0, "fault", n, "Relay %s fails; %d nodes still route through it" % (n, users))
            for n, td in list(self.detect.items()):
                if t >= td:
                    del self.detect[n]
                    self.known_dead.add(n)
                    self.rec.event(t / 1000.0, "info", n, "Neighbours miss %d HELLOs from %s and drop it" % (MISSED_HELLOS, n))
                    self._routes(t)
            for n, ph in self.phase.items():
                if self.alive[n] and t % PERIOD_MS == ph:
                    self.send(t, n)
            while self.window and self.window[0][0] < t - 5000:
                self.window.popleft()
            if t % 100 == 0:
                w = list(self.window)
                ratio = sum(1 for x in w if x[1]) / len(w) if w else 1.0
                hs = [x[2] for x in w if x[1]]
                broken = sum(1 for m in self.ids if m != "B" and self.alive[m] and self._broken(m))
                nodes = {}
                for n in self.ids:
                    nodes[n] = N_DOWN if not self.alive[n] else (N_ALERT if self._broken(n) else N_UP)
                self.rec.frame(t / 1000.0, {}, {}, nodes, {"delivery": ratio, "hops": sum(hs) / len(hs) if hs else 0.0,
                                                           "broken": broken})
        return self

    def load(self, r):
        """Nodes whose current route to the bridge passes through relay r."""
        k = 0
        for n in self.ids:
            node, i = n, 0
            while node != "B" and i < 15:
                node = self.next_hop.get(node)
                if node == r:
                    k += 1
                    break
                i += 1
        return k

    def _broken(self, n):
        node, k = n, 0
        while node != "B" and k < 15:
            node = self.next_hop.get(node)
            if node is None or not self.alive[node]:
                return True
            k += 1
        return False

    def trace(self):
        r = self.rec
        r.assume("Model", "ILLUSTRATIVE: a hop-count routing sketch, not the ProxiMesh mesh code")
        r.assume("Radio", "link if within %.1f m; %.0f-%.0f ms per hop, %.0f %% loss per attempt, %d retries per hop"
                 % (RANGE_M, HOP_DELAY_MS[0], HOP_DELAY_MS[1], HOP_LOSS * 100, RETRIES))
        r.assume("Traffic", "every sensor and relay sends one telemetry packet every %.0f s to the bridge" % (PERIOD_MS / 1000))
        r.assume("Routing", "shortest hop count to the bridge; a dead neighbour is noticed after %d missed HELLOs "
                 "(every %.0f s) plus up to 1 s, then routes are recomputed at once" % (MISSED_HELLOS, HELLO_MS / 1000))
        r.assume("Faults", ", ".join("%s fails at %.0f s" % f for f in self.failed) +
                 " (the second is the relay carrying the most nodes at that moment); neither comes back")
        r.assume("Display", "node ALERT = alive but its route runs through a failed relay")
        r.claim = "Illustrates how routes heal around failed relays; not a capacity, delivery or timing prediction."
        r.stat("Packets sent", self.sent)
        r.stat("Delivered", self.delivered)
        r.stat("Delivery ratio", "%.1f %%" % (100.0 * self.delivered / max(1, self.sent)))
        r.stat("Mean hops at the end", "%.1f" % self.mean_hops())
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return MeshFailure(seed, duration_s).run()
