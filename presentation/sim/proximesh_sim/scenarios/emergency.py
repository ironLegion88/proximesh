"""Emergency (ILLUSTRATIVE): a sensor detects a hazard, an alert floods the mesh hop by hop, and
vehicles and people near the hazard react. A simple model; no ProxiMesh code runs here."""
from __future__ import annotations

import heapq
import math
import random

from ..coordsim import Path
from ..trace import Recorder, rect, pts, N_UP, N_ALERT, A_MOVING, A_WAITING, A_STOPPED, A_DONE

NAME = "emergency"
TITLE = "Emergency alert"
DURATION_S = 60.0
DETECT_S = 20.0
W, H = 24.0, 14.0
HAZARD = (17.0, 3.0, 21.5, 6.5)
KEEP_OUT_M = 2.0
RANGE_M = 6.5
BACKOFF_MS = (150, 350)   # rebroadcast backoff; chosen long enough to see the flood
HOP_DELAY_MS = (2.0, 6.0)
LINK_LOSS = 0.02
REACT_R = 10.0            # agents within this distance of the hazard act on the alert


def grid_nodes():
    out = []
    k = 1
    for y in (1.0, 5.0, 9.0, 13.0):
        for x in (2.5, 8.0, 13.5, 19.0, 23.0):
            if (x, y) == (19.0, 5.0):
                continue           # inside the hazard area: the gas sensor S sits next to it
            out.append(("M%d" % k, "relay", x, y))
            k += 1
    out.append(("S", "sensor", 21.0, 7.5))
    out.append(("B", "bridge", 1.0, 11.0))
    return out


def box_dist(x, y, box):
    dx = max(box[0] - x, 0.0, x - box[2])
    dy = max(box[1] - y, 0.0, y - box[3])
    return math.hypot(dx, dy)


class Agent:
    def __init__(self, aid, kind, label, path, speed, start_s=0.0):
        self.aid, self.kind, self.label = aid, kind, label
        self.path, self.speed, self.s = Path(path), speed, start_s
        self.state = A_MOVING
        self.alert_t = None
        self.reaction = None
        self.stop_at = None
        self.x, self.y, self.h = self.path.at(self.s)

    def reroute(self, way):
        self.path, self.s = Path([(self.x, self.y)] + way), 0.0


class Emergency:
    def __init__(self, seed, duration_s=DURATION_S):
        self.rng = random.Random(seed)
        self.rec = Recorder(NAME, TITLE, "A gas sensor raises an alert; it floods the mesh and nearby vehicles react",
                            "ILLUSTRATIVE", [], seed, duration_s, None)
        self.duration_ms = int(duration_s * 1000)
        self.nodes = grid_nodes()
        self.pos = {n: (x, y) for n, _, x, y in self.nodes}
        self.ids = [n for n, _, _, _ in self.nodes]
        self.nbr = {a: [b for b in self.ids if b != a and math.dist(self.pos[a], self.pos[b]) <= RANGE_M]
                    for a in self.ids}
        self.alert_at = {}
        self.q = []
        self.agents = [
            Agent("c1", "car", "Forklift", [(-2.0, 4.75), (26.0, 4.75)], 0.8),
            Agent("r1", "robot", "R1", [(19.0, 21.0), (19.0, -1.0)], 0.6),
            Agent("p1", "person", "Worker", [(20.5, 1.8), (20.5, 1.8)], 0.0),
            Agent("r2", "robot", "R2", [(2.5, 10.5), (9.0, 10.5), (9.0, 13.0), (2.5, 13.0), (2.5, 10.5)] * 4, 0.7),
        ]
        self._world()

    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        hx0, hy0, hx1, hy1 = HAZARD
        r.world["areas"] = [
            {"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None},
            {"id": "aisle-main", "kind": "road", "poly": rect(0, 4.0, W, 5.5), "label": "Main aisle"},
            {"id": "hazard", "kind": "hazard", "poly": rect(*HAZARD), "label": "Gas leak (from %.0f s)" % DETECT_S},
            {"id": "keep-out", "kind": "hazard", "poly": rect(hx0 - KEEP_OUT_M, hy0 - KEEP_OUT_M, hx1 + KEEP_OUT_M,
                                                               hy1 + KEEP_OUT_M), "label": "Keep-out margin"},
            {"id": "assembly", "kind": "room", "poly": rect(0.2, 0.2, 2.6, 2.4), "label": "Assembly point"},
        ]
        r.world["paths"] = [{"id": "forklift", "pts": pts([(0, 4.75), (24, 4.75)])},
                            {"id": "r1", "pts": pts([(19.0, 14.0), (19.0, 0.0)])},
                            {"id": "r2", "pts": pts([(2.5, 10.5), (9.0, 10.5), (9.0, 13.0), (2.5, 13.0), (2.5, 10.5)])}]
        r.world["nodes"] = [{"id": n, "kind": k, "x": x, "y": y, "label": "GAS" if n == "S" else
                             ("BRIDGE" if n == "B" else n)} for n, k, x, y in self.nodes]
        for a in self.agents:
            r.add_agent(a.aid, a.kind, a.label)
        for n in self.ids:
            r.add_node_track(n)
        r.add_series("alerted", "Nodes that have the alert")
        r.add_series("near", "People and vehicles within 2 m of the hazard")

    def flood_step(self, t):
        while self.q and self.q[0][0] <= t:
            ta, _, src, dst = heapq.heappop(self.q)
            if dst in self.alert_at:
                continue
            self.alert_at[dst] = ta
            if len(self.alert_at) == len(self.ids):
                self.rec.event(ta / 1000.0, "info", dst, "Every node has the alert, %.2f s after detection"
                               % ((ta - DETECT_S * 1000) / 1000.0))
            if dst == "B":
                self.rec.event(ta / 1000.0, "deliver", "B", "Alert reaches the bridge and the dashboard after %d hops"
                               % self.hops[dst])
            self.rebroadcast(ta, dst)

    def rebroadcast(self, ta, src):
        send = ta + self.rng.uniform(*BACKOFF_MS)
        for v in self.nbr[src]:
            ok = self.rng.random() >= LINK_LOSS
            if v not in self.alert_at:
                self.rec.message(send / 1000.0, "alert", [src, v], ok)
            if ok:
                self.hops.setdefault(v, self.hops[src] + 1)
                self.seq += 1
                heapq.heappush(self.q, (send + self.rng.uniform(*HOP_DELAY_MS), self.seq, src, v))

    def hear(self, a, t):
        """An agent's own node hears the first rebroadcast within radio range."""
        best = None
        for n, ta in self.alert_at.items():
            if math.dist(self.pos[n], (a.x, a.y)) <= RANGE_M and ta + BACKOFF_MS[0] <= t:
                if best is None or ta < best[1]:
                    best = (n, ta)
        return best

    def react(self, a, t, via):
        d = box_dist(a.x, a.y, HAZARD)
        self.rec.message(t / 1000.0, "alert", [via, a.aid], True)
        ts = t / 1000.0
        if a.aid == "c1":
            a.stop_at = max(a.s + 0.3, HAZARD[0] - KEEP_OUT_M - (a.x - a.s) - 0.5)
            a.reaction = "stop"
            self.rec.event(ts, "info", a.aid, "Forklift gets the alert %.1f m from the hazard: brakes short of the "
                           "keep-out margin" % d)
        elif a.aid == "r1":
            xo = HAZARD[0] - KEEP_OUT_M - 0.5
            a.reroute([(xo, a.y), (xo, -1.0)])
            a.reaction = "detour"
            self.rec.event(ts, "info", a.aid, "R1 gets the alert %.1f m from the hazard: detours west of the "
                           "keep-out margin" % d)
        elif a.aid == "p1":
            a.reroute([(14.0, 1.8), (1.4, 1.3)])
            a.speed = 1.2
            a.reaction = "evacuate"
            self.rec.event(ts, "info", a.aid, "Worker's handheld buzzes %.1f m from the hazard: walks to the assembly "
                           "point" % d)
        else:
            a.reaction = "continue"
            self.rec.event(ts, "info", a.aid, "%s gets the alert %.1f m from the hazard: outside %.0f m, carries on"
                           % (a.label, d, REACT_R))

    def run(self):
        dt = 0.01
        self.seq = 0
        self.hops = {}
        self.near_after = None
        for step in range(self.duration_ms // 10 + 1):
            t = step * 10
            if t == int(DETECT_S * 1000):
                self.alert_at["S"] = t
                self.hops["S"] = 0
                self.rec.event(t / 1000.0, "alert", "S", "Gas sensor detects a leak and broadcasts an ALERT")
                self.rebroadcast(t - BACKOFF_MS[0], "S")
            self.flood_step(t)
            for a in self.agents:
                if a.alert_t is None and self.alert_at:
                    heard = self.hear(a, t)
                    if heard:
                        a.alert_t = t
                        self.react(a, t, heard[0])
                v = a.speed
                if a.reaction == "stop":
                    rem = a.stop_at - a.s
                    v = min(a.speed, math.sqrt(2 * 1.5 * max(0.0, rem)))
                    if rem <= 0.01:
                        v = 0.0
                a.s = min(a.path.length, a.s + v * dt)
                a.x, a.y, h = a.path.at(a.s)
                if v > 0:
                    a.h = h
                if a.reaction == "stop" and v == 0.0:
                    a.state = A_STOPPED
                elif a.reaction == "evacuate" and a.s >= a.path.length - 1e-6:
                    a.state = A_DONE
                elif a.speed == 0.0:
                    a.state = A_WAITING
                else:
                    a.state = A_MOVING
            if t % 100 == 0:
                agents = {a.aid: (a.x, a.y, a.h, a.state) for a in self.agents}
                nodes = {n: (N_ALERT if n in self.alert_at and self.alert_at[n] <= t else N_UP) for n in self.ids}
                near = sum(1 for a in self.agents if t >= DETECT_S * 1000 and box_dist(a.x, a.y, HAZARD) < KEEP_OUT_M)
                if t == int((DETECT_S + 10) * 1000):
                    self.near_after = near
                self.rec.frame(t / 1000.0, agents, {}, nodes,
                               {"alerted": sum(1 for n in self.ids if n in self.alert_at and self.alert_at[n] <= t),
                                "near": near})
        return self

    def trace(self):
        r = self.rec
        r.assume("Model", "ILLUSTRATIVE: a flooding sketch with scripted reactions, not ProxiMesh firmware")
        r.assume("Radio", "link if within %.1f m; %.0f-%.0f ms per hop, %.0f %% loss per link, no retries for broadcasts"
                 % (RANGE_M, HOP_DELAY_MS[0], HOP_DELAY_MS[1], LINK_LOSS * 100))
        r.assume("Flood", "each node rebroadcasts the alert once, after a random %d-%d ms backoff (long enough to "
                 "watch the flood; a real backoff may be much shorter)" % BACKOFF_MS)
        r.assume("Reactions", "vehicles and people carry a node and act on the first alert they hear: within %.0f m of "
                 "the hazard the forklift stops %.0f m short of it, robot R1 detours, the worker walks to the assembly "
                 "point; further away they carry on" % (REACT_R, KEEP_OUT_M))
        r.assume("Speeds", "forklift 0.8 m/s braking at 1.5 m/s2, robots 0.6-0.7 m/s, worker 1.2 m/s")
        r.assume("Hazard", "detected at %.0f s; drawn from the start because areas have no time" % DETECT_S)
        r.claim = "Illustrates an alert spreading hop by hop and vehicles reacting; not a latency or safety prediction."
        done = [n for n in self.ids if n in self.alert_at]
        last = max(self.alert_at.values()) if self.alert_at else None
        r.stat("Nodes alerted", "%d of %d" % (len(done), len(self.ids)))
        if last is not None:
            r.stat("Flood finished after", "%.2f s (model)" % ((last - DETECT_S * 1000) / 1000.0))
        r.stat("Most hops to a node", max(self.hops.values()) if self.hops else 0)
        r.stat("People or vehicles within 2 m of the hazard 10 s after detection", self.near_after)
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return Emergency(seed, duration_s).run()
