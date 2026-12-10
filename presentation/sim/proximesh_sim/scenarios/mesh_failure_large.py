"""Mesh failure large (ILLUSTRATIVE): about 120 fixed nodes on a large floor send telemetry over many hops to a
bridge. Relays fail one after another; one failure partitions the mesh, and it heals when that node comes back.
A simple model; no ProxiMesh code runs here."""
from __future__ import annotations

import math
import random
from collections import deque

from ..trace import Recorder, rect, N_DOWN, N_UP, N_ALERT

NAME = "mesh-failure-large"
TITLE = "Mesh failure large"
DURATION_S = 130.0
W, H = 96.0, 54.0
RANGE_M = 10.0
MIN_SPACING = 4.5
N_HALL = 59                  # nodes per hall, besides the bridge and the waist relay
HALL_X = ((1.5, 41.0), (55.0, 94.5))
HOP_DELAY_MS = (2.0, 6.0)
HOP_LOSS = 0.02
RETRIES = 2                  # link-layer retries per hop
PERIOD_MS = 4000             # telemetry period per node
HELLO_MS = 1000
MISSED_HELLOS = 3
MAX_PATH = 30
CAP_LOAD = 45              # a hall's victim carries at most this many nodes, so only the waist partitions the mesh
WAIST = (48.0, 27.0)
BRIDGE = (2.0, 51.0)
# (time s, hall or WAIST, action): a hall's victim is its live relay that carries the most nodes then
EVENTS = [(25.0, "hall-1", "fail"), (45.0, "hall-2", "fail"), (62.0, "hall-1", "fail"), (80.0, "WAIST", "fail"),
          (108.0, "WAIST", "restore")]


def layout(rng):
    """Two halls joined at a waist. Each hall is a Poisson-disc sample (min spacing MIN_SPACING) that must be
    connected under RANGE_M; the only link between the halls is the waist relay."""
    while True:
        nodes = {"B": BRIDGE, "W": WAIST}
        for h, (x0, x1) in enumerate(HALL_X):
            pts = []
            if h == 0:
                pts.append(BRIDGE)
            # two anchors facing the waist, so the waist relay has a neighbour on each side
            pts.append((39.5, 25.0) if h == 0 else (56.5, 29.0))
            tries = 0
            while len(pts) < N_HALL + (1 if h == 0 else 0) + 1 and tries < 20000:
                tries += 1
                p = (rng.uniform(x0, x1), rng.uniform(1.5, H - 1.5))
                if all(math.dist(p, q) >= MIN_SPACING for q in pts):
                    pts.append(p)
            for i, p in enumerate(pts):
                if h == 0 and i == 0:
                    continue
                nodes["N%d_%d" % (h + 1, i)] = (round(p[0], 2), round(p[1], 2))
        ids = list(nodes)
        nbr = {a: [b for b in ids if b != a and math.dist(nodes[a], nodes[b]) <= RANGE_M] for a in ids}
        seen, q = {"B"}, deque(["B"])
        while q:
            u = q.popleft()
            for v in nbr[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        left = [n for n in ids if nodes[n][0] < 44.0]
        right = [n for n in ids if nodes[n][0] > 52.0]
        cross = [(a, b) for a in left for b in right if math.dist(nodes[a], nodes[b]) <= RANGE_M]
        if len(seen) == len(ids) and not cross:
            return nodes, nbr


class MeshFailureLarge:
    def __init__(self, seed, duration_s=DURATION_S):
        self.rng = random.Random(seed)
        self.rec = Recorder(NAME, TITLE, "About 120 fixed nodes on a large floor, telemetry to one bridge; relays "
                            "fail, one failure splits the mesh and heals when it returns", "ILLUSTRATIVE", [], seed,
                            duration_s, None)
        self.duration_ms = int(duration_s * 1000)
        pos, self.nbr = layout(self.rng)
        self.pos = pos
        self.ids = list(pos)
        self.alive = {n: True for n in self.ids}
        self.next_hop, self.hops = {}, {}
        self.known_dead = set()
        self.pending = {}         # node -> (time, "dead" | "alive") when its neighbours notice the change
        self.sent = self.delivered = 0
        self.window = deque()     # (t, delivered, hops)
        self.phase = {n: self.rng.randrange(0, PERIOD_MS, 10) for n in self.ids if n != "B"}
        self.kind = {}
        self._routes(0, log=False)
        load = {n: self.subtree(n) for n in self.ids}
        for n in self.ids:
            self.kind[n] = "bridge" if n == "B" else ("relay" if (load[n] >= 4 or n == "W") else "sensor")
        self.label = {}
        nr = ns = 0
        for n in self.ids:
            if n == "B":
                self.label[n] = "BRIDGE"
            elif n == "W":
                self.label[n] = "WAIST"
            elif self.kind[n] == "relay":
                nr += 1
                self.label[n] = "R%d" % nr
            else:
                ns += 1
                self.label[n] = "S%d" % ns
        self.failed = []
        self.partition_start = self.partition_end = None
        self._world()

    def dist(self, a, b):
        return math.dist(self.pos[a], self.pos[b])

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
            cut = [n for n in self.ids if n not in dist and self.alive[n]]
            self.rec.event(t / 1000.0, "recover", "B", "Routes recomputed: %d nodes changed next hop; mean path %.1f "
                           "hops; %d nodes have no route to the bridge" % (len(changed), self.mean_hops(), len(cut)))

    def subtree(self, n):
        """Number of nodes whose route to the bridge passes through n (excluding n)."""
        k = 0
        for m in self.ids:
            node, i = m, 0
            while node != "B" and i < MAX_PATH:
                node = self.next_hop.get(node)
                if node == n:
                    k += 1
                    break
                i += 1
        return k

    def load(self, n):
        return self.subtree(n)

    def mean_hops(self):
        hs = [self.hops[n] for n in self.ids if n != "B" and self.alive[n] and n in self.hops]
        return sum(hs) / len(hs) if hs else 0.0

    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        r.world["areas"] = [
            {"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None},
            {"id": "hall-1", "kind": "room", "poly": rect(0.5, 0.5, 43.0, H - 0.5), "label": "Hall 1 (bridge)"},
            {"id": "hall-2", "kind": "room", "poly": rect(53.0, 0.5, W - 0.5, H - 0.5), "label": "Hall 2"},
            {"id": "link", "kind": "room", "poly": rect(43.0, 22.0, 53.0, 32.0), "label": "Link"},
            {"id": "wall-1a", "kind": "wall", "poly": rect(43.0, 0.5, 43.4, 22.0), "label": None},
            {"id": "wall-1b", "kind": "wall", "poly": rect(43.0, 32.0, 43.4, H - 0.5), "label": None},
            {"id": "wall-2a", "kind": "wall", "poly": rect(52.6, 0.5, 53.0, 22.0), "label": None},
            {"id": "wall-2b", "kind": "wall", "poly": rect(52.6, 32.0, 53.0, H - 0.5), "label": None},
        ]
        r.world["nodes"] = [{"id": n, "kind": self.kind[n], "x": self.pos[n][0], "y": self.pos[n][1],
                             "label": self.label[n]} for n in self.ids]
        for n in self.ids:
            r.add_node_track(n)
        r.add_series("delivery", "Delivery ratio, last 5 s")
        r.add_series("hops", "Mean hops of delivered packets, last 5 s")
        r.add_series("broken", "Nodes with no working route")

    def send(self, t, src):
        self.sent += 1
        path, node, ok, d = [src], src, True, 0.0
        while node != "B":
            nh = self.next_hop.get(node)
            if nh is None:
                # no route: the node transmits to its nearest neighbour, which has none either and discards it
                alive = [m for m in self.nbr[node] if self.alive[m]]
                if alive:
                    path.append(min(alive, key=lambda m: (self.dist(node, m), m)))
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
            if len(path) > MAX_PATH:
                ok = False
                break
        if len(path) >= 2:
            self.rec.message(t / 1000.0, "data", path, ok)
        if ok:
            self.delivered += 1
        self.window.append((t, ok, len(path) - 1))

    def _broken(self, n):
        node, k = n, 0
        while node != "B" and k < MAX_PATH:
            node = self.next_hop.get(node)
            if node is None or not self.alive[node]:
                return True
            k += 1
        return False

    def pick_victim(self, which):
        if which == "WAIST":
            return "W"
        side = 0 if which == "hall-1" else 1
        cand = [n for n in self.ids if self.kind[n] == "relay" and self.alive[n] and n != "W"
                and (self.pos[n][0] < 44.0) == (side == 0)]
        loads = {n: self.load(n) for n in cand}
        # a regional relay: the busiest one that is not the sole way into a hall's far side (those are cut vertices
        # and would be a second partition)
        ok = [n for n in cand if loads[n] <= CAP_LOAD] or cand
        return max(ok, key=lambda n: (loads[n], n))

    def run(self):
        sched = {int(ft * 1000): (w, a) for ft, w, a in EVENTS}
        for t in range(0, self.duration_ms + 1, 10):
            if t in sched:
                which, action = sched[t]
                n = self.pick_victim(which)
                if action == "fail":
                    users = self.load(n)
                    self.failed.append((n, t / 1000.0))
                    self.alive[n] = False
                    self.pending[n] = (t + MISSED_HELLOS * HELLO_MS + self.rng.randrange(0, HELLO_MS, 10), "dead")
                    self.rec.event(t / 1000.0, "fault", n, "%s fails; %d nodes still route through it" % (
                        self.label[n], users))
                else:
                    self.alive[n] = True
                    self.pending[n] = (t + self.rng.randrange(0, HELLO_MS, 10), "alive")
                    self.rec.event(t / 1000.0, "recover", n, "%s powers up again" % self.label[n])
            for n, (td, what) in list(self.pending.items()):
                if t >= td:
                    del self.pending[n]
                    if what == "dead":
                        self.known_dead.add(n)
                        self.rec.event(t / 1000.0, "info", n, "Neighbours miss %d HELLOs from %s and drop it" % (
                            MISSED_HELLOS, self.label[n]))
                    else:
                        self.known_dead.discard(n)
                        self.rec.event(t / 1000.0, "info", n, "Neighbours hear HELLO from %s again" % self.label[n])
                    self._routes(t)
                    cut = len([m for m in self.ids if m not in self.hops and self.alive[m]])
                    if cut and self.partition_start is None and cut > 5:
                        self.partition_start = t / 1000.0
                        self.rec.event(t / 1000.0, "alert", "B", "Mesh partitioned: %d live nodes have no route to the "
                                       "bridge" % cut)
                    elif not cut and self.partition_start is not None and self.partition_end is None:
                        self.partition_end = t / 1000.0
                        self.rec.event(t / 1000.0, "recover", "B", "Partition healed: every live node has a route "
                                       "to the bridge again")
            for n, ph in self.phase.items():
                if self.alive[n] and t % PERIOD_MS == ph:
                    self.send(t, n)
            while self.window and self.window[0][0] < t - 5000:
                self.window.popleft()
            if t % 100 == 0:
                w = list(self.window)
                ratio = sum(1 for x in w if x[1]) / len(w) if w else 1.0
                hs = [x[2] for x in w if x[1]]
                nodes, broken = {}, 0
                for n in self.ids:
                    b = self.alive[n] and n != "B" and self._broken(n)
                    broken += b
                    nodes[n] = N_DOWN if not self.alive[n] else (N_ALERT if b else N_UP)
                self.rec.frame(t / 1000.0, {}, {}, nodes, {"delivery": ratio, "hops": sum(hs) / len(hs) if hs else 0.0,
                                                           "broken": broken})
        return self

    def trace(self):
        r = self.rec
        n_rel = sum(1 for n in self.ids if self.kind[n] == "relay")
        r.assume("Model", "ILLUSTRATIVE: a hop-count routing sketch, not the ProxiMesh mesh code")
        r.assume("Floor", "%d nodes on a %.0f m x %.0f m floor: two halls joined by one %.0f m link with a single relay "
                 "(WAIST); %d relays (nodes that carry at least 4 others at the start), the rest sensors; the bridge is "
                 "in the south-west corner" % (len(self.ids), W, H, 10, n_rel))
        r.assume("Radio", "link if within %.1f m (no wall model beyond the layout); %.0f-%.0f ms per hop, %.0f %% loss "
                 "per attempt, %d retries per hop" % (RANGE_M, HOP_DELAY_MS[0], HOP_DELAY_MS[1], HOP_LOSS * 100, RETRIES))
        r.assume("Traffic", "every node except the bridge sends one telemetry packet every %.0f s to the bridge"
                 % (PERIOD_MS / 1000))
        r.assume("Routing", "shortest hop count to the bridge; a dead neighbour is noticed after %d missed HELLOs "
                 "(every %.0f s) plus up to 1 s, a returning one after up to 1 s, then routes are recomputed at once; "
                 "a node with no route sends once to its nearest neighbour, which discards the packet" % (
                     MISSED_HELLOS, HELLO_MS / 1000))
        r.assume("Faults", ", ".join("%s fails at %.0f s" % (self.label[n], ft) for n, ft in self.failed) +
                 "; the waist relay powers up again at %.0f s; the others stay down. The relay failed in a hall is "
                 "the live relay of that hall carrying the most nodes at that moment among those carrying at most %d, so the "
                 "waist is the only single point of failure that splits the mesh" % (EVENTS[-1][0], CAP_LOAD))
        r.assume("Display", "node ALERT = alive but without a working route (through a failed relay, or no route); "
                 "the delivery ratio counts every packet sent, including those of nodes cut off")
        r.claim = "Illustrates a larger mesh routing around failed relays, splitting and healing; not a capacity, delivery or timing prediction."
        dv = r.series_cols["delivery"]
        r.stat("Packets sent", self.sent)
        r.stat("Delivered", self.delivered)
        r.stat("Delivery ratio", "%.1f %%" % (100.0 * self.delivered / max(1, self.sent)))
        r.stat("Lowest 5 s delivery ratio", "%.2f" % min(dv))
        if self.partition_start is not None:
            end = self.partition_end
            r.stat("Partitioned for", ("%.0f s" % (end - self.partition_start)) if end is not None else "to the end")
        r.stat("Mean hops at the end", "%.1f" % self.mean_hops())
        r.stat("Most hops to the bridge", max(self.hops.values()) if self.hops else 0)
        r.stat("Relays failed", len(self.failed))
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return MeshFailureLarge(seed, duration_s).run()
