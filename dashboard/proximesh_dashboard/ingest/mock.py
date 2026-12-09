"""Seeded mock feed playing the demonstration story (times in scenario milliseconds).

1. The car approaches along the route.
2. It requests the zone while the UGV holds it: WAIT, the car stops at the line.
3. The UGV releases; after position confirmation CLEARANCE follows (zone FREE).
4. The car is granted, crosses and releases.
5. One stale-position alert: the UGV pose stops for a while mid-hold.
Everything is derived from the seed and the clock; the same seed gives the same feed.
"""
from __future__ import annotations

import asyncio
import random

from ..config import ARENA

DURATION_MS = 17000
POSE_PERIOD, ZONE_PERIOD, STATUS_PERIOD = 200, 250, 1000
LEASE_MS = 8000
UGV_STALE = (5000, 7600)   # UGV pose silent in [start, end): stale alert while it holds the zone

CAR_KEYS = [(0, 200), (3500, 1700), (4300, 1800), (9800, 1800), (12500, 3200), (16500, 4800)]
UGV_KEYS = [(0, (3000, 3800)), (1000, (3000, 3800)), (4000, (3000, 2000)), (6000, (3000, 2000)),
            (8400, (3000, 600)), (DURATION_MS, (3000, 300))]

# (start_ms, zone state, holder, lease_end_ms)
ZONE_TIMELINE = [(0, "FREE", None, None), (1000, "GRANTED", "ugv", 1000 + LEASE_MS),
                 (8400, "CLEARING", "ugv", None), (9300, "FREE", None, None),
                 (9600, "GRANTED", "car", 9600 + LEASE_MS), (12200, "CLEARING", "car", None),
                 (13000, "FREE", None, None)]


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

    nodes = [("A1", "anchor", 1), ("A2", "anchor", 2), ("A3", "anchor", 3),
             ("ugv", "mobile", 4), ("car", "vehicle", 5), ("coordinator", "coordinator", 6)]
    for t in range(0, DURATION_MS + 1, STATUS_PERIOD):
        for name, role, nid in nodes:
            add(t, {"type": "node.status", "source": {"node_id": nid, "role": role},
                    "payload": {"node_id": nid, "name": name, "role": role,
                                "battery_mv": 3900 - nid * 20 - t // 200}})
        for a in ("A1", "A2", "A3"):
            for m in ("ugv", "car"):
                add(t, {"type": "link.neighbor", "payload": {"a": a, "b": m,
                        "rssi_dbm": round(-55 + gauss(3)), "loss_pct": 0}})

    for t in range(0, DURATION_MS + 1, POSE_PERIOD):
        s = _lerp(CAR_KEYS, t)
        add(t, {"type": "pose.est", "source": {"node_id": 5, "role": "vehicle"},
                "age_reported_ms": rng.randint(10, 60), "quality": {"status": "VALID"},
                "payload": {"mobile": "car", "mode": "ROUTE_1D", "x_mm": round(s + gauss(15)),
                            "y_mm": None, "sigma_mm": 50}})
        if not UGV_STALE[0] <= t < UGV_STALE[1]:
            x, y = _lerp(UGV_KEYS, t)
            add(t, {"type": "pose.est", "source": {"node_id": 4, "role": "mobile"},
                    "age_reported_ms": rng.randint(10, 60), "quality": {"status": "VALID"},
                    "payload": {"mobile": "ugv", "mode": "MULTILAT_2D", "x_mm": round(x + gauss(25)),
                                "y_mm": round(y + gauss(25)), "sigma_mm": 80}})

    for t in range(0, DURATION_MS + 1, ZONE_PERIOD):
        _, state, holder, lease_end = _zone_at(t)
        queue = ["car"] if 3600 <= t < 9600 else []
        add(t, {"type": "zone.state", "source": {"node_id": 6, "role": "coordinator"},
                "payload": {"zone_id": "Z1", "state": state, "epoch": 1, "holder": holder,
                            "lease_id": f"1:{1 if holder == 'ugv' else 2}" if holder else None,
                            "lease_remaining_ms": None if lease_end is None else max(0, lease_end - t),
                            "queue": queue, "intrusion": False}}, order=2)

    zp = lambda typ, **kw: {"type": typ, "source": {"node_id": 6, "role": "coordinator"},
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
