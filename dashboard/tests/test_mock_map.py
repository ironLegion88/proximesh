"""The mock feed's map layers, and that a recording of it replays to the same layers."""
import json

from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.mock import LINK_RANGE_MM, RUN_OFF, RUN_ON, STOP_AT, build_scenario
from proximesh_dashboard.model import DashboardState
from proximesh_dashboard.recorder import Recorder
from proximesh_dashboard.replay import SAMPLE_NAME, SAMPLES, ReplaySession


def feed(until_ms, step=100):
    sc = build_scenario(1)
    f, s = EventFactory("S-t", "MOCK", "mock"), DashboardState()
    i, snaps = 0, {}
    for now in range(0, until_ms + 1, step):
        while i < len(sc) and sc[i][0] <= now:
            s.ingest(f.make(sc[i][1], int(sc[i][0] * 1e6)))
            i += 1
        snaps[now] = s.snapshot(now)
    return snaps


def test_links_are_limited_to_the_room_and_hops_grow_with_distance():
    snaps = feed(6000)
    snap = snaps[6000]
    nodes = {n["id"]: n for n in snap["venue_nodes"]}
    edges = snap["graph"]["edges"]
    assert edges, "no links drawn"
    pos = {n["id"]: (n["x_mm"], n["y_mm"]) for n in snap["venue_nodes"] if n["placed"]}
    for e in edges:
        a, b = pos[int(e["a"])], pos[int(e["b"])]
        assert ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5 <= LINK_RANGE_MM + 1
        assert not e["stale"]
    assert nodes[1]["hops"] == 0                                    # the bridge
    assert max(n["hops"] for n in nodes.values() if n["hops"] is not None) >= 3     # multi-hop is visible
    assert all(not n["stale"] for n in nodes.values() if n["role"] != "ugv" or n["age_ms"] is not None)


def test_vehicles_have_trail_zone_view_and_route_position():
    snap = feed(9000)[9000]
    car, ugv = snap["poses"]["car"], snap["poses"]["ugv"]
    assert car["map"]["y_mm"] == 2000 and 500 <= car["map"]["x_mm"] <= 5500
    assert len(ugv["trail"]) > 10 and car["trail"] == []
    assert ugv["zone"]["role"] == "HOLDER" and car["zone"]["role"] == "QUEUED"


def test_stop_banner_runs_from_the_command_to_the_return_of_run_enable():
    snaps = feed(RUN_ON + 1000)
    assert snaps[STOP_AT - 100]["stop"]["active"] is False
    pressed = snaps[STOP_AT + 100]["stop"]
    assert (pressed["phase"], pressed["label"]) == ("PRESSED", "Far node")
    stopped = snaps[RUN_OFF + 500]["stop"]
    assert (stopped["phase"], stopped["node"], stopped["label"]) == ("STOPPED", "4", "Far node")
    assert snaps[RUN_ON - 200]["stop"]["phase"] == "STOPPED"
    assert snaps[RUN_ON + 500]["stop"]["active"] is False


def test_vehicles_stand_still_while_stopped():
    snaps = feed(RUN_ON + 100)
    a, b = snaps[RUN_OFF + 600]["poses"], snaps[RUN_ON - 100]["poses"]
    assert abs(a["car"]["x_mm"] - b["car"]["x_mm"]) < 120           # pose noise only


def snapshot_at(path, ms):
    class Clock:
        t = 0.0

        def __call__(self):
            return self.t
    clock = Clock()
    s = ReplaySession(path, loop=False, clock=clock)
    clock.t = ms / 1000
    return s.snapshot()


def layers(snap):
    return {"edges": [(e["a"], e["b"], e["rssi_dbm"]) for e in snap["graph"]["edges"]],
            "stop": (snap["stop"]["phase"], snap["stop"]["node"]),
            "hops": {n["id"]: n["hops"] for n in snap["venue_nodes"]},
            "trail": len(snap["poses"]["ugv"]["trail"]), "car": snap["poses"]["car"]["map"]}


def test_recording_replays_to_the_same_layers(tmp_path):
    rec = Recorder(tmp_path, "L-test")
    f = EventFactory("L-test", "MOCK", "mock")
    for t_ms, draft in build_scenario(1):
        rec.write(f.make(draft, int(t_ms * 1e6)))
    rec.close()
    live = feed(RUN_OFF + 1500)
    for ms in (6000, RUN_OFF + 1000):
        assert layers(snapshot_at(rec.path, ms)) == layers(live[ms])
    assert snapshot_at(rec.path, RUN_OFF + 1000)["stop"]["phase"] == "STOPPED"


def test_bundled_sample_carries_the_new_layers():
    lines = [json.loads(x) for x in (SAMPLES / SAMPLE_NAME).read_text(encoding="utf-8").splitlines()]
    types = {e["type"] for e in lines}
    assert {"node.neighbors", "node.command"} <= types
    assert any(e["source"]["via"]["hops"] is not None for e in lines)
    snap = snapshot_at(SAMPLES / SAMPLE_NAME, RUN_OFF + 1000)
    assert snap["stop"]["phase"] == "STOPPED" and snap["graph"]["edges"]
