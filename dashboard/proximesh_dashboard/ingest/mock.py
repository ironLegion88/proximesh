"""Seeded mock feed playing the demonstration story (times in scenario milliseconds).

1. The car approaches along the route.
2. It requests the zone while the UGV holds it: WAIT, the car stops at the line.
3. The UGV releases; after position confirmation CLEARANCE follows (zone FREE).
4. The car is granted, crosses and releases.
5. One stale-position alert: the UGV pose stops for a while mid-hold.
6. A node sends STOP near the end: run_enable drops for a while and both vehicles stand still.
Fixed nodes come from the venue file (`ARENA["nodes"]`); each sends a neighbour report every 2 s listing the nodes
within LINK_RANGE_MM (the real firmware limits links to fit the room) and routing entries for the rest.
Everything is derived from the seed and the clock; the same seed gives the same feed.
"""
from __future__ import annotations

import asyncio
import math
import random

from ..config import ARENA
from ..geometry import route_at

DURATION_MS = 17000
POSE_PERIOD, ZONE_PERIOD, STATUS_PERIOD = 200, 250, 1000
LEASE_MS = 8000
REPORT_PERIOD = 2000
LINK_RANGE_MM = 2400       # nodes farther apart than this do not hear each other
STOP_AT, RUN_OFF, RUN_ON = 14500, 14700, 15900   # STOP command, run_enable withdrawn, run_enable returns
UGV_STALE = (5000, 7600)   # UGV pose silent in [start, end): stale alert while it holds the zone

CAR_KEYS = [(0, 200), (3500, 1700), (4300, 1800), (9800, 1800), (12500, 3200), (16500, 4800)]
UGV_KEYS = [(0, (3000, 3800)), (1000, (3000, 3800)), (4000, (3000, 2000)), (6000, (3000, 2000)),
            (8400, (3000, 600)), (DURATION_MS, (3000, 300))]

# (start_ms, zone state, holder, lease_end_ms)
ZONE_TIMELINE = [(0, "FREE", None, None), (1000, "GRANTED", "ugv", 1000 + LEASE_MS),
                 (8400, "CLEARING", "ugv", None), (9300, "FREE", None, None),
                 (9600, "GRANTED", "car", 9600 + LEASE_MS), (12200, "CLEARING", "car", None),
                 (13000, "FREE", None, None)]


def _motion_t(t):
    """Scenario time as the vehicles see it: they stand still while run_enable is withdrawn."""
    return t - min(max(t - RUN_OFF, 0), RUN_ON - RUN_OFF)


def _routes(src, near, skip):
    """(node, hops) for every node reachable from `src` over more than one link, from a breadth-first search."""
    depth, queue = {src: 0}, [src]
    while queue:
        i = queue.pop(0)
        for j in near[i]:
            if j not in depth:
                depth[j] = depth[i] + 1
                queue.append(j)
    return sorted((j, d) for j, d in depth.items() if j != src and j not in skip)


def _lerp(keys, t):
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            if isinstance(v0, tuple):
                return tuple(a + (b - a) * f for a, b in zip(v0, v1))
            return v0 + (v1 - v0) * f
    return keys[-1][1]


def _zone_at(t):
    cur = ZONE_TIMELINE[0]
    for row in ZONE_TIMELINE:
        if t >= row[0]:
            cur = row
    return cur


def build_scenario(seed: int = 1) -> list[tuple[int, dict]]:
    rng = random.Random(seed)
    out: list[tuple[int, int, dict]] = []     # (t, order, draft)

    def add(t, draft, order=1):
        out.append((t, order, draft))

    def gauss(s):
        return rng.gauss(0, s)

    # UWB anchors are not mesh nodes (no node ID); every venue node is, and answers under its venue ID.
    nodes = [("A1", "anchor", None), ("A2", "anchor", None), ("A3", "anchor", None)]
    for n in ARENA.get("nodes") or []:
        nodes.append((n["role"] if n["role"] in ("car", "ugv", "coordinator") else n["label"], n["role"], n["id"]))
    venue = {n["id"]: n for n in ARENA.get("nodes") or []}
    fixed = {i: (n["x_mm"], n["y_mm"]) for i, n in venue.items()
             if n["x_mm"] is not None and n["role"] not in ("car", "ugv")}
    bridge = next((i for i, n in venue.items() if n["role"] == "bridge"), None)
    route = (ARENA.get("route") or {}).get("points")

    def position(nid, t):
        """Arena position of a mesh node at scenario time t (vehicles follow their scripted motion)."""
        role = (venue.get(nid) or {}).get("role")
        mt = _motion_t(t)
        if role == "car":
            r = route_at(route, _lerp(CAR_KEYS, mt))
            return (r["x_mm"], r["y_mm"]) if r else None
        if role == "ugv":
            return _lerp(UGV_KEYS, mt)
        return fixed.get(nid)

    def graph(t):
        """Directly linked node pairs at time t and each node's hop count to the bridge (breadth-first)."""
        pos = {i: position(i, t) for i in venue}
        pos = {i: p for i, p in pos.items() if p is not None}
        near = {i: [j for j in pos if j != i and math.dist(pos[i], pos[j]) <= LINK_RANGE_MM] for i in pos}
        depth = {bridge: 0} if bridge in pos else {}
        queue = list(depth)
        while queue:
            i = queue.pop(0)
            for j in near[i]:
                if j not in depth:
                    depth[j] = depth[i] + 1
                    queue.append(j)
        return pos, near, depth

    nrng = random.Random(seed + 1000)     # separate stream: the scripted poses above do not change with the venue file
    for t in range(0, DURATION_MS + 1, STATUS_PERIOD):
        _, _, depth = graph(t)
        for name, role, nid in nodes:
            hops = depth.get(nid)
            src = {"node_id": nid, "role": role}
            if hops:
                src["hop_count"] = hops - 1       # hop_count 0 = heard straight from the origin
            add(t, {"type": "node.status", "source": src,
                    "payload": {"node_id": nid, "name": name, "role": role,
                                "battery_mv": 3900 - (nid or 0) * 20 - t // 200}})
        for a in ("A1", "A2", "A3"):
            for m in ("ugv", "car"):
                add(t, {"type": "link.neighbor", "payload": {"a": a, "b": m,
                        "rssi_dbm": round(-55 + gauss(3)), "loss_pct": 0}})

    def node_of(role, default):
        return next((i for i, n in venue.items() if n["role"] == role), default)

    depth0 = graph(0)[2]
    car_id, ugv_id, coord_id = node_of("car", 6), node_of("ugv", 30), node_of("coordinator", 7)

    for t in range(0, DURATION_MS + 1, REPORT_PERIOD):      # NEIGHBOR_REPORT from every node, 2 s apart
        pos, near, depth = graph(t)
        for i in pos:
            if i == bridge:
                continue    # the bridge is the observer's own link: its report would only repeat what it relays
            entries = [{"node": str(j), "rssi_dbm": round(-38 - 0.014 * math.dist(pos[i], pos[j]) + nrng.gauss(0, 2)),
                        "pdr": round(max(0.5, 1 - math.dist(pos[i], pos[j]) / 6000 + nrng.gauss(0, 0.02)), 3),
                        "age_ms": nrng.randint(20, 400), "hops": 1} for j in near[i]]
            via = _routes(i, near, set(near[i]))
            entries += [{"node": str(j), "rssi_dbm": None, "pdr": None, "age_ms": 0, "hops": h} for j, h in via]
            src = {"node_id": i, "role": venue[i]["role"]}
            if depth.get(i):
                src["hop_count"] = depth[i] - 1
            add(t, {"type": "node.neighbors", "source": src, "payload": {"node": str(i), "entries": entries}})

    for t in range(0, DURATION_MS + 1, POSE_PERIOD):
        s = _lerp(CAR_KEYS, _motion_t(t))
        add(t, {"type": "pose.est", "source": {"node_id": car_id, "role": "vehicle"},
                "age_reported_ms": rng.randint(10, 60), "quality": {"status": "VALID"},
                "payload": {"mobile": "car", "mode": "ROUTE_1D", "x_mm": round(s + gauss(15)),
                            "y_mm": None, "sigma_mm": 50}})
        if not UGV_STALE[0] <= t < UGV_STALE[1]:
            x, y = _lerp(UGV_KEYS, _motion_t(t))
            add(t, {"type": "pose.est", "source": {"node_id": ugv_id, "role": "mobile"},
                    "age_reported_ms": rng.randint(10, 60), "quality": {"status": "VALID"},
                    "payload": {"mobile": "ugv", "mode": "MULTILAT_2D", "x_mm": round(x + gauss(25)),
                                "y_mm": round(y + gauss(25)), "sigma_mm": 80}})

    for t in range(0, DURATION_MS + 1, ZONE_PERIOD):
        _, state, holder, lease_end = _zone_at(t)
        queue = ["car"] if 3600 <= t < 9600 else []
        add(t, {"type": "zone.state", "source": {"node_id": coord_id, "role": "coordinator"},
                "payload": {"zone_id": "Z1", "state": state, "epoch": 1, "holder": holder,
                            "lease_id": f"1:{1 if holder == 'ugv' else 2}" if holder else None,
                            "lease_remaining_ms": None if lease_end is None else max(0, lease_end - t),
                            "queue": queue, "intrusion": False,
                            "run_enable": not RUN_OFF <= t < RUN_ON}}, order=2)

    zp = lambda typ, **kw: {"type": typ, "source": {"node_id": coord_id, "role": "coordinator"},
                            "payload": {"zone_id": "Z1", **kw}}
    add(1000, zp("zone.request", mobile="ugv"), 0)
    add(1050, zp("zone.grant", mobile="ugv", lease_id="1:1", lease_ms=LEASE_MS), 0)
    add(3500, zp("zone.request", mobile="car"), 0)
    add(3600, zp("zone.deny", mobile="car", reason="GRANTED_OTHER", queue_pos=1), 0)
    add(8400, zp("zone.release", mobile="ugv", lease_id="1:1", reason="EXITED"), 0)
    add(9300, zp("zone.clearance", lease_id="1:1", basis="RELEASE+POSITION"), 0)
    add(9600, zp("zone.grant", mobile="car", lease_id="1:2", lease_ms=LEASE_MS), 0)
    add(12200, zp("zone.release", mobile="car", lease_id="1:2", reason="EXITED"), 0)
    add(13000, zp("zone.clearance", lease_id="1:2", basis="RELEASE+POSITION"), 0)
    presser = node_of("far", node_of("relay", None))       # a far node presses STOP, as in the demonstration
    if presser is not None:
        add(STOP_AT, {"type": "node.command", "source": {"node_id": presser, "role": venue[presser]["role"],
                                                         "hop_count": max(depth0.get(presser, 1) - 1, 0)},
                      "payload": {"origin": str(presser), "command_id": 1, "target": "255", "opcode": 1,
                                  "stop": True, "args_hex": ""}}, 0)

    out.sort(key=lambda r: (r[0], r[1]))
    return [(t, d) for t, _, d in out]


class MockSource:
    def __init__(self, seed: int = 1, speed: float = 1.0, loop: bool = False):
        self.seed, self.speed, self.loop = seed, speed, loop

    async def events(self):
        scenario = build_scenario(self.seed)
        while True:
            start = asyncio.get_running_loop().time()
            for t, draft in scenario:
                delay = t / 1000 / self.speed - (asyncio.get_running_loop().time() - start)
                if delay > 0:
                    await asyncio.sleep(delay)
                yield draft
            if not self.loop:
                return
            await asyncio.sleep(2 / self.speed)   # gap before the next pass; the timeline restarts from zero
