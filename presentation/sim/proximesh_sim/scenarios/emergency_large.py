"""Emergency large (ILLUSTRATIVE): an 80-node factory floor, two hazards at once. Each hazard's alert floods the
mesh hop by hop; forklifts stop, robots detour and workers walk to assembly points. A simple model; no
ProxiMesh code runs here."""
from __future__ import annotations

import heapq
import math
import random

from ..coordsim import Path
from ..trace import Recorder, rect, pts, N_UP, N_ALERT, A_MOVING, A_WAITING, A_STOPPED, A_DONE

NAME = "emergency-large"
TITLE = "Emergency large"
DURATION_S = 90.0
W, H = 64.0, 40.0
COLS, ROWS = 10, 8
RANGE_M = 8.0
BACKOFF_MS = (150, 350)   # rebroadcast backoff; chosen long enough to see the flood
HOP_DELAY_MS = (2.0, 6.0)
LINK_LOSS = 0.02
KEEP_OUT_M = 2.0
DETOUR_M = 0.6            # a detour runs this far outside the keep-out margin
HEAR_RANGE_M = RANGE_M
REACT_DELAY_S = (0.6, 1.4)
HAZARDS = [
    {"id": "A", "name": "Gas leak", "box": (13.0, 14.0, 19.0, 19.0), "detect_s": 20.0},
    {"id": "B", "name": "Fire", "box": (44.0, 22.0, 50.0, 27.0), "detect_s": 23.0},
]
ASSEMBLY = [("AP1", (2.4, 2.2)), ("AP2", (61.6, 37.8))]


def box_dist(x, y, box):
    dx = max(box[0] - x, 0.0, x - box[2])
    dy = max(box[1] - y, 0.0, y - box[3])
    return math.hypot(dx, dy)


def grow(box, m):
    return (box[0] - m, box[1] - m, box[2] + m, box[3] + m)


def inside(x, y, box):
    return box[0] < x < box[2] and box[1] < y < box[3]


def first_hit(path, s0, box):
    """First interval [s_in, s_out] of path at or after s0 whose points lie inside box (s_out is the path length
    when it ends inside); None when there is none."""
    s, step, s_in = s0, 0.1, None
    while s <= path.length + 1e-9:
        x, y, _ = path.at(s)
        if inside(x, y, box):
            if s_in is None:
                s_in = s
        elif s_in is not None:
            return s_in, s
        s += step
    return (s_in, path.length) if s_in is not None else None


def slice_path(path, s_a, s_b):
    """Waypoints of the path from arc length s_a to s_b."""
    out = [path.at(s_a)[:2]]
    for (x, y), c in zip(path.pts, path.cum):
        if s_a + 1e-6 < c < s_b - 1e-6:
            out.append((x, y))
    out.append(path.at(s_b)[:2])
    return out


def perim(p, box):
    """Position of the point nearest to p along the perimeter of box, clockwise from the top-left corner."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    x, y = min(max(p[0], x0), x1), min(max(p[1], y0), y1)
    d = [(abs(y - y0), 0), (abs(x - x1), 1), (abs(y - y1), 2), (abs(x - x0), 3)]
    _, e = min(d)
    if e == 0:
        return x - x0
    if e == 1:
        return w + (y - y0)
    if e == 2:
        return w + h + (x1 - x)
    return 2 * w + h + (y1 - y)


def around(p_in, p_out, box):
    """Corners of box on the shorter way from p_in to p_out along its perimeter."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    L = 2 * (w + h)
    corners = [((x0, y0), 0.0), ((x1, y0), w), ((x1, y1), w + h), ((x0, y1), 2 * w + h)]
    a, b = perim(p_in, box), perim(p_out, box)
    cw = (b - a) % L
    if cw <= L - cw:
        cs = sorted(((c, (pos - a) % L) for c, pos in corners if 0 < (pos - a) % L < cw), key=lambda q: q[1])
    else:
        ccw = L - cw
        cs = sorted(((c, (a - pos) % L) for c, pos in corners if 0 < (a - pos) % L < ccw), key=lambda q: q[1])
    return [c for c, _ in cs]


class Agent:
    def __init__(self, aid, kind, label, path, speed, start_s=0.0):
        self.aid, self.kind, self.label = aid, kind, label
        self.path, self.speed, self.s = Path(path), speed, start_s
        self.state = A_MOVING
        self.reacted = {}
        self.pending = []         # (time ms, hazard index, via node)
        self.reaction = None
        self.stop_at = None
        self.x, self.y, self.h = self.path.at(self.s)
        if speed == 0.0:
            self.state = A_WAITING

    def set_path(self, way):
        self.path, self.s = Path(way), 0.0


class EmergencyLarge:
    def __init__(self, seed, duration_s=DURATION_S):
        self.rng = random.Random(seed)
        self.rec = Recorder(NAME, TITLE, "An 80-node factory floor, a gas leak and a fire at once; both alerts flood the "
                            "mesh and vehicles and people react", "ILLUSTRATIVE", [], seed, duration_s, None)
        self.duration_ms = int(duration_s * 1000)
        self._nodes()
        self.alert_at = [dict() for _ in HAZARDS]
        self.hops = [dict() for _ in HAZARDS]
        self.q = []
        self.seq = 0
        self.agents = []
        self._agents()
        self.near_after = None
        self.react_count = {"stop": 0, "detour": 0, "evacuate": 0, "continue": 0}
        self._world()

    # ------------------------------------------------------------------ layout
    def _nodes(self):
        rng = self.rng
        dx, dy = (W - 6.4) / (COLS - 1), (H - 5.0) / (ROWS - 1)
        grid = [(3.2 + i * dx + rng.uniform(-0.8, 0.8), 2.5 + j * dy + rng.uniform(-0.8, 0.8))
                for j in range(ROWS) for i in range(COLS)]
        grid = [(round(x, 2), round(y, 2)) for x, y in grid]
        centres = [((b["box"][0] + b["box"][2]) / 2, (b["box"][1] + b["box"][3]) / 2) for b in HAZARDS]
        pick = {}
        used = set()
        for k, c in enumerate(centres):      # the sensor of a hazard is the node nearest to its edge
            i = min((i for i in range(len(grid)) if i not in used),
                    key=lambda i: box_dist(grid[i][0], grid[i][1], HAZARDS[k]["box"]) + 0.001 * i)
            pick[i] = k
            used.add(i)
        bridge = min((i for i in range(len(grid)) if i not in used), key=lambda i: math.dist(grid[i], (0.0, H)))
        self.nodes = []
        n = 0
        for i, (x, y) in enumerate(grid):
            if i == bridge:
                self.nodes.append(("B", "bridge", x, y, "BRIDGE"))
            elif i in pick:
                k = pick[i]
                self.nodes.append(("S" + HAZARDS[k]["id"], "sensor", x, y, "GAS" if k == 0 else "SMOKE"))
            else:
                n += 1
                self.nodes.append(("M%d" % n, "relay", x, y, "M%d" % n))
        self.pos = {n: (x, y) for n, _, x, y, _ in self.nodes}
        self.ids = [n for n, *_ in self.nodes]
        self.nbr = {a: [b for b in self.ids if b != a and math.dist(self.pos[a], self.pos[b]) <= RANGE_M]
                    for a in self.ids}
        self.sensor = {k: "S" + HAZARDS[k]["id"] for k in range(len(HAZARDS))}

    def _agents(self):
        rng = self.rng
        A = self.agents
        lanes = [8.0, 20.5, 32.0]
        for i in range(8):          # forklifts shuttle along the three main aisles
            y = lanes[i % 3] + (0.0 if i < 3 else 1.0 if i < 6 else -0.6)
            east = i % 2 == 0
            a, b = (-2.0, 66.0) if east else (66.0, -2.0)
            way = [(a, y), (b, y)] * 3
            A.append(Agent("f%d" % (i + 1), "car", "F%d" % (i + 1), way, 1.5, rng.uniform(0.0, 120.0)))
        for i in range(8):          # robots on the two cross lanes through the hazards, and two on the far side
            if i < 5:
                x, ys = 16.0, (2.0, 38.0)
            elif i < 8:
                x, ys = 47.0, (2.0, 38.0)
            if i < 8:
                way = [(x, ys[0]), (x, ys[1])] * 3
                A.append(Agent("r%d" % (i + 1), "robot", "R%d" % (i + 1), way, 0.8, rng.uniform(0.0, 100.0)))
        loop = [(57.0, 6.0), (62.0, 6.0), (62.0, 18.0), (57.0, 18.0), (57.0, 6.0)] * 4
        A.append(Agent("r9", "robot", "R9", loop, 0.8, 4.0))
        loop2 = [(4.0, 25.0), (4.0, 36.0), (10.0, 36.0), (10.0, 25.0), (4.0, 25.0)] * 4
        A.append(Agent("r10", "robot", "R10", loop2, 0.8, 9.0))
        stations = [(11.5, 16.5), (20.5, 17.0), (46.0, 28.5), (51.5, 25.0), (30.0, 12.0), (35.0, 28.0),
                    (6.0, 14.0), (58.0, 33.0), (26.0, 36.0), (40.0, 5.0), (52.0, 10.0), (22.0, 27.0)]
        for i, (x, y) in enumerate(stations):
            if i % 3 == 2:          # patrol a short beat
                way = [(x, y), (x + 3.0, y)] * 20
                A.append(Agent("p%d" % (i + 1), "person", "W%d" % (i + 1), way, 0.6, 0.0))
            else:
                A.append(Agent("p%d" % (i + 1), "person", "W%d" % (i + 1), [(x, y), (x, y)], 0.0))

    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        areas = [{"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None}]
        for i, y in enumerate((8.0, 20.5, 32.0)):
            areas.append({"id": "aisle-%d" % (i + 1), "kind": "road", "poly": rect(0, y - 1.4, W, y + 1.9 if i == 1 else y + 1.4),
                          "label": "Main aisle %d" % (i + 1) if i == 1 else None})
        for x in (16.0, 47.0):
            areas.append({"id": "lane-%d" % x, "kind": "road", "poly": rect(x - 0.8, 0, x + 0.8, H), "label": None})
        for hz in HAZARDS:
            hx0, hy0, hx1, hy1 = hz["box"]
            areas.append({"id": "hazard-" + hz["id"], "kind": "hazard", "poly": rect(*hz["box"]),
                          "label": "%s (from %.0f s)" % (hz["name"], hz["detect_s"])})
            areas.append({"id": "keep-out-" + hz["id"], "kind": "hazard",
                          "poly": rect(hx0 - KEEP_OUT_M, hy0 - KEEP_OUT_M, hx1 + KEEP_OUT_M, hy1 + KEEP_OUT_M),
                          "label": None})
        for name, (x, y) in ASSEMBLY:
            areas.append({"id": name, "kind": "room", "poly": rect(x - 2.2, y - 2.0, x + 2.2, y + 2.0),
                          "label": "Assembly point %s" % name[-1]})
        r.world["areas"] = areas
        r.world["paths"] = []
        r.world["nodes"] = [{"id": n, "kind": k, "x": x, "y": y, "label": lb} for n, k, x, y, lb in self.nodes]
        for a in self.agents:
            r.add_agent(a.aid, a.kind, a.label)
        for n in self.ids:
            r.add_node_track(n)
        r.add_series("alerted", "Nodes that have an alert")
        r.add_series("reacted", "Vehicles and people that have reacted")
        r.add_series("near", "People and vehicles inside a keep-out margin")

    # ------------------------------------------------------------------ flood
    def flood_step(self, t):
        while self.q and self.q[0][0] <= t:
            ta, _, h, src, dst = heapq.heappop(self.q)
            if dst in self.alert_at[h]:
                continue
            self.alert_at[h][dst] = ta
            hz = HAZARDS[h]
            if len(self.alert_at[h]) == len(self.ids):
                self.rec.event(ta / 1000.0, "info", dst, "Every node has the %s alert, %.2f s after detection" % (
                    hz["name"].lower(), (ta - hz["detect_s"] * 1000) / 1000.0))
            if dst == "B":
                self.rec.event(ta / 1000.0, "deliver", "B", "%s alert reaches the bridge and the dashboard after %d hops"
                               % (hz["name"], self.hops[h][dst]))
            self.rebroadcast(ta, h, dst)

    def rebroadcast(self, ta, h, src):
        send = ta + self.rng.uniform(*BACKOFF_MS)
        for v in self.nbr[src]:
            ok = self.rng.random() >= LINK_LOSS
            if v not in self.alert_at[h]:
                self.rec.message(send / 1000.0, "alert", [src, v], ok)
            if ok:
                self.hops[h].setdefault(v, self.hops[h][src] + 1)
                self.seq += 1
                heapq.heappush(self.q, (send + self.rng.uniform(*HOP_DELAY_MS), self.seq, h, src, v))

    # ------------------------------------------------------------------ reactions
    def hear(self, a, t):
        """Hazards whose alert an agent's own node has rebroadcast within radio range of it: (h, node) list."""
        out = []
        for h in range(len(HAZARDS)):
            if h in a.reacted:
                continue
            best = None
            for n, ta in self.alert_at[h].items():
                if ta + BACKOFF_MS[0] <= t and math.dist(self.pos[n], (a.x, a.y)) <= HEAR_RANGE_M:
                    if best is None or ta < best[1]:
                        best = (n, ta)
            if best:
                out.append((h, best[0]))
        return out

    def avoid(self, a, boxes):
        """Replace the rest of a's path by one that runs outside every box; returns True if it changed."""
        changed = False
        for _ in range(12):
            hit = None
            for b in boxes:
                hh = first_hit(a.path, a.s, b)
                if hh and (hit is None or hh[0] < hit[0]):
                    hit = (hh[0], hh[1], b)
            if hit is None or hit[0] <= a.s + 0.05:
                break
            s_in, s_out, b = hit
            d = grow(b, DETOUR_M)
            si, so = s_in, s_out          # widen the interval until the path is outside the larger box
            while si > a.s + 0.05 and inside(*a.path.at(si)[:2], d):
                si = max(a.s, si - 0.05)
            while so < a.path.length - 1e-6 and inside(*a.path.at(so)[:2], d):
                so = min(a.path.length, so + 0.05)
            p_in, p_out = a.path.at(si)[:2], a.path.at(so)[:2]
            head = slice_path(a.path, a.s, si)
            tail = slice_path(a.path, so, a.path.length) if so < a.path.length - 1e-6 else []
            way = head + around(p_in, p_out, d) + tail
            a.set_path(way)
            changed = True
        return changed

    def react(self, a, t, h, via):
        hz = HAZARDS[h]
        a.reacted[h] = t
        ts = t / 1000.0
        box = hz["box"]
        k = grow(box, KEEP_OUT_M)
        d = box_dist(a.x, a.y, box)
        self.rec.message(ts, "alert", [via, a.aid], True)
        who = a.label
        if a.kind == "person":
            if a.reaction == "evacuate":
                return
            name, (ax, ay) = min(ASSEMBLY, key=lambda p: math.dist(p[1], (a.x, a.y)))
            a.set_path([(a.x, a.y), (ax, ay)])
            known = [grow(HAZARDS[i]["box"], KEEP_OUT_M) for i in a.reacted]
            self.avoid(a, known)
            a.speed, a.reaction, a.reaction_target = 1.3, "evacuate", name
            self.react_count["evacuate"] += 1
            self.rec.event(ts, "info", a.aid, "%s gets the %s alert %.1f m from it: walks to assembly point %s" % (
                who, hz["name"].lower(), d, name[-1]))
            return
        hit = first_hit(a.path, a.s, k)
        if hit is None:
            self.react_count["continue"] += 1
            return
        if hit[0] <= a.s + 0.05:       # already inside the margin: drives out along its path, then stops
            out = min(a.path.length, hit[1] + 0.5)
            a.stop_at = out if a.reaction != "stop" else min(a.stop_at, out)
            a.reaction = "stop"
            self.react_count["stop"] += 1
            self.rec.event(ts, "info", a.aid, "%s gets the %s alert inside the keep-out margin: drives out of it and "
                           "stops" % (who, hz["name"].lower()))
            return
        if a.kind == "car":
            stop = max(a.s + 0.3, hit[0] - 0.8)
            a.stop_at = stop if a.reaction != "stop" else min(a.stop_at, stop)
            a.reaction = "stop"
            self.react_count["stop"] += 1
            self.rec.event(ts, "info", a.aid, "%s gets the %s alert, path meets the keep-out margin in %.1f m: brakes "
                           "short of it" % (who, hz["name"].lower(), hit[0] - a.s))
        else:
            self.avoid(a, [k])
            a.reaction = "detour"
            self.react_count["detour"] += 1
            self.rec.event(ts, "info", a.aid, "%s gets the %s alert, path meets the keep-out margin in %.1f m: "
                           "detours around it" % (who, hz["name"].lower(), hit[0] - a.s))

    # ------------------------------------------------------------------ run
    def near_count(self, t):
        n = 0
        for a in self.agents:
            for hz in HAZARDS:
                if t >= hz["detect_s"] * 1000 and box_dist(a.x, a.y, hz["box"]) < KEEP_OUT_M:
                    n += 1
                    break
        return n

    def run(self):
        dt = 0.01
        for step in range(self.duration_ms // 10 + 1):
            t = step * 10
            for h, hz in enumerate(HAZARDS):
                if t == int(hz["detect_s"] * 1000):
                    sn = self.sensor[h]
                    self.alert_at[h][sn] = t
                    self.hops[h][sn] = 0
                    self.rec.event(t / 1000.0, "alert", sn, "%s detects the %s and broadcasts an ALERT" % (
                        "Gas sensor" if h == 0 else "Smoke sensor", hz["name"].lower()))
                    self.rebroadcast(t - BACKOFF_MS[0], h, sn)
            self.flood_step(t)
            for a in self.agents:
                if t % 100 == 0 and any(self.alert_at):
                    for h, via in self.hear(a, t):
                        a.reacted[h] = None
                        a.pending.append((t + int(self.rng.uniform(*REACT_DELAY_S) * 1000), h, via))
                for item in [p for p in a.pending if p[0] <= t]:
                    a.pending.remove(item)
                    self.react(a, t, item[1], item[2])
                v = a.speed
                if a.reaction == "stop":
                    rem = a.stop_at - a.s
                    v = min(a.speed, math.sqrt(2 * 1.5 * max(0.0, rem)))
                    if rem <= 0.01:
                        v = 0.0
                a.s = min(a.path.length, a.s + v * dt)
                a.x, a.y, hd = a.path.at(a.s)
                if v > 0:
                    a.h = hd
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
                alerted = {n for h in range(len(HAZARDS)) for n, ta in self.alert_at[h].items() if ta <= t}
                nodes = {n: (N_ALERT if n in alerted else N_UP) for n in self.ids}
                near = self.near_count(t)
                if t == int((HAZARDS[0]["detect_s"] + 15) * 1000):
                    self.near_after = near
                reacted = sum(1 for a in self.agents if a.reaction is not None)
                self.rec.frame(t / 1000.0, agents, {}, nodes, {"alerted": len(alerted), "reacted": reacted,
                                                               "near": near})
        return self

    def trace(self):
        r = self.rec
        r.assume("Model", "ILLUSTRATIVE: a flooding sketch with scripted reactions, not ProxiMesh firmware")
        r.assume("Floor", "%d nodes on a %.0f m x %.0f m factory floor (a jittered %d x %d grid): 1 bridge, 2 hazard "
                 "sensors, %d relays" % (len(self.nodes), W, H, COLS, ROWS, len(self.nodes) - 3))
        r.assume("Radio", "link if within %.1f m; %.0f-%.0f ms per hop, %.0f %% loss per link, no retries for broadcasts"
                 % (RANGE_M, HOP_DELAY_MS[0], HOP_DELAY_MS[1], LINK_LOSS * 100))
        r.assume("Flood", "each node rebroadcasts each alert once, after a random %d-%d ms backoff (long enough to "
                 "watch the flood; a real backoff may be much shorter); the two hazards flood independently" % BACKOFF_MS)
        r.assume("Hazards", "a gas leak detected at %.0f s and a fire at %.0f s; each has a %.0f m keep-out margin; the "
                 "areas are drawn from the start because areas have no time" % (
                     HAZARDS[0]["detect_s"], HAZARDS[1]["detect_s"], KEEP_OUT_M))
        r.assume("Agents", "8 forklifts (1.5 m/s) shuttle along the main aisles, 10 robots (0.8 m/s) run cross lanes and "
                 "loops, 12 workers stand or patrol a 3 m beat; all carry a node and act on the first alert of each "
                 "hazard they hear, %.1f-%.1f s later" % REACT_DELAY_S)
        r.assume("Reactions", "a forklift whose path meets a keep-out margin brakes (1.5 m/s2) 0.8 m short of it; a robot "
                 "whose path meets one detours around it, %.1f m outside it; vehicles whose path never meets a margin "
                 "carry on; every worker walks at 1.3 m/s to the nearer assembly point, around the margins they know of" %
                 DETOUR_M)
        r.claim = "Illustrates two alerts spreading hop by hop and a factory floor reacting; not a latency or safety prediction."
        n_all = len(self.ids)
        first = {h: max(self.alert_at[h].values()) if self.alert_at[h] else None for h in range(len(HAZARDS))}
        done = [a for a in self.agents if a.kind == "person" and a.state == A_DONE]
        n_people = sum(1 for a in self.agents if a.kind == "person")
        alerted = {n for h in range(len(HAZARDS)) for n in self.alert_at[h]}
        r.stat("Nodes alerted", "%d of %d" % (len(alerted), n_all))
        for h, hz in enumerate(HAZARDS):
            if first[h] is not None:
                r.stat("%s flood finished after" % hz["name"], "%.2f s (model)" % ((first[h] - hz["detect_s"] * 1000) / 1000.0))
        r.stat("Most hops to a node", max(max(x.values()) for x in self.hops if x))
        rc = self.react_count
        r.stat("Vehicles braked / robots detoured", "%d / %d" % (rc["stop"], rc["detour"]))
        r.stat("Workers evacuating", "%d of %d" % (rc["evacuate"], n_people))
        r.stat("At an assembly point at the end", "%d of %d" % (len(done), n_people))
        r.stat("People or vehicles inside a keep-out margin 15 s after the first detection", self.near_after)
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return EmergencyLarge(seed, duration_s).run()
