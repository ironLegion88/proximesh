"""Venue nodes, link graph, vehicles on the map and the STOP banner, driven through DashboardState."""
import pytest

from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.linkgraph import build_graph
from proximesh_dashboard.model import DashboardState

ARENA = {
    "width_mm": 5000, "height_mm": 3000,
    "route": {"id": "R1", "points": [[500, 1500], [4500, 1500]]},
    "nodes": [
        {"id": 1, "label": "Bridge", "role": "bridge", "x_mm": 500, "y_mm": 2500},
        {"id": 2, "label": "Relay", "role": "relay", "x_mm": 2000, "y_mm": 2500},
        {"id": 3, "label": "Far", "role": "far", "x_mm": 4000, "y_mm": 2500},
        {"id": 4, "label": "Spare", "role": "relay", "x_mm": None, "y_mm": None},
        {"id": 6, "label": "Car", "role": "car", "x_mm": None, "y_mm": None},
        {"id": 7, "label": "Coordinator", "role": "coordinator", "x_mm": 3000, "y_mm": 2500},
        {"id": 30, "label": "UGV", "role": "ugv", "x_mm": None, "y_mm": None},
    ],
}
F = EventFactory("S-test", "LIVE_HARDWARE", "test")


def ev(typ, payload, t_ms, node=None, hop_count=None, status="VALID"):
    src = {"node_id": node}
    if hop_count is not None:
        src["hop_count"] = hop_count
    return F.make({"type": typ, "payload": payload, "source": src, "quality": {"status": status}}, int(t_ms * 1e6))


def entry(node, rssi=-60, hops=1, age=100):
    return {"node": str(node), "rssi_dbm": rssi, "pdr": 1.0, "age_ms": age, "hops": hops}


def report(reporter, entries, t):
    return ev("node.neighbors", {"node": str(reporter), "entries": entries}, t, node=reporter, hop_count=0)


def state():
    return DashboardState(arena=ARENA)


def nodes_by_id(snap):
    return {n["id"]: n for n in snap["venue_nodes"]}


# ---- fixed nodes: last heard, stale, hops ----
def test_node_last_heard_and_grey_after_five_seconds():
    s = state()
    s.ingest(ev("node.status", {"name": "x"}, 1000, node=2, hop_count=0))
    n = nodes_by_id(s.snapshot(3000))[2]
    assert (n["age_ms"], n["stale"], n["placed"]) == (2000, False, True)
    assert nodes_by_id(s.snapshot(6100))[2]["stale"] is True
    never = nodes_by_id(s.snapshot(3000))[3]
    assert never["age_ms"] is None and never["stale"] is True


def test_hops_to_bridge_come_from_the_frame_header_hop_count():
    s = state()
    s.ingest(ev("node.status", {"name": "a"}, 100, node=2, hop_count=0))     # heard straight from the origin
    s.ingest(ev("node.status", {"name": "b"}, 100, node=3, hop_count=2))     # forwarded twice
    n = nodes_by_id(s.snapshot(200))
    assert (n[2]["hops"], n[3]["hops"]) == (1, 3)
    s.ingest(ev("node.status", {"name": "c"}, 300, node=3))                  # no hop count: keep the last
    assert nodes_by_id(s.snapshot(400))[3]["hops"] == 3
    b = nodes_by_id(s.snapshot(400))[1]
    assert (b["hops"], b["stale"]) == (0, False)                             # the bridge is the link in use

def test_hops_show_the_shortest_copy_of_a_flooded_frame():
    s = state()
    for hc in (3, 1, 2):                                     # one frame reaching the bridge by three routes
        s.ingest(ev("node.status", {"name": "c"}, 100, node=7, hop_count=hc))
    assert nodes_by_id(s.snapshot(150))[7]["hops"] == 2
    assert s.snapshot(150)["unlisted_nodes"] == []


def test_hops_stay_steady_while_copies_alternate_and_move_cleanly_when_a_relay_fails():
    s = state()
    t = 0
    for _ in range(8):                                       # healthy ring: 2 hops by R1, 3 by F and R2
        for hc in (1, 2, 1):
            s.ingest(ev("node.status", {"name": "c"}, t, node=7, hop_count=hc))
        assert nodes_by_id(s.snapshot(t + 10))[7]["hops"] == 2
        t += 250
    seen = []
    for _ in range(12):                                      # R1 off: only the long route is left
        s.ingest(ev("node.status", {"name": "c"}, t, node=7, hop_count=2))
        seen.append(nodes_by_id(s.snapshot(t + 10))[7]["hops"])
        t += 250
    assert seen[:5] == [2] * 5 and seen[-1] == 3 and set(seen) == {2, 3}   # one change, no flapping
    assert seen == sorted(seen)
    s.ingest(ev("node.status", {"name": "c"}, t, node=7, hop_count=1))      # R1 back
    assert nodes_by_id(s.snapshot(t + 10))[7]["hops"] == 2


def test_hops_come_out_the_same_from_a_recording():
    from proximesh_dashboard.replay import ReplaySession
    import json, tempfile, pathlib
    hops = [1, 2, 1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2]
    events = [ev("node.status", {"name": "c"}, 250 * i, node=7, hop_count=h) for i, h in enumerate(hops)]
    live = DashboardState()                                   # the replay uses the default venue, so does this
    for e in events:
        live.ingest(e)
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "run.jsonl"
        path.write_text("".join(json.dumps(e) + chr(10) for e in events), encoding="utf-8")
        now = [1000.0]
        session = ReplaySession(path, loop=False, clock=lambda: now[0])
        now[0] += 250 * (len(hops) - 1) / 1000
        replayed = session.snapshot()
    got = {n["id"]: n["hops"] for n in replayed["venue_nodes"]}[7]
    live_hops = {n["id"]: n["hops"] for n in live.snapshot(250 * (len(hops) - 1))["venue_nodes"]}[7]
    assert got == live_hops == 3



def test_unplaced_and_unlisted_nodes_are_reported_not_drawn():
    s = state()
    s.ingest(ev("node.status", {}, 100, node=4, hop_count=0))
    s.ingest(ev("node.status", {}, 100, node=99, hop_count=1))
    snap = s.snapshot(200)
    assert nodes_by_id(snap)[4]["placed"] is False
    assert snap["unlisted_nodes"] == [{"id": "99", "age_ms": 100, "hops": 2}]


# ---- link graph ----
def test_graph_draws_direct_links_between_placed_nodes_only():
    s = state()
    s.ingest(report(2, [entry(1, -50), entry(3, -70, hops=1), entry(7, -90, hops=2), entry(4, -60)], 1000))
    g = s.snapshot(1500)["graph"]
    assert [(e["a"], e["b"]) for e in g["edges"]] == [("1", "2"), ("2", "3")]     # hops 2 not drawn
    assert g["unplaced"] == ["4"]                                                   # node 4 has no position
    e = g["edges"][0]
    assert (e["a_mm"], e["b_mm"]) == ([500, 2500], [2000, 2500])                   # ends are the nodes' map positions
    assert (e["rssi_dbm"], e["age_ms"], e["stale"]) == (-50, 600, False)           # 500 ms since report + 100 ms entry age


def test_graph_merges_both_directions_and_ages_out():
    s = state()
    s.ingest(report(2, [entry(3, -80)], 1000))
    s.ingest(report(3, [entry(2, -65, age=50)], 4000))
    (e,) = s.snapshot(4100)["graph"]["edges"]
    assert e["rssi_dbm"] == -65                                                     # strongest direction
    assert e["age_ms"] == 150 and e["stale"] is False                               # freshest report
    assert sorted((d["from"], d["rssi_dbm"]) for d in e["directions"]) == [("2", -80), ("3", -65)]
    (e,) = s.snapshot(10000)["graph"]["edges"]
    assert e["stale"] is True                                                       # no report for over 5 s
    assert s.snapshot(30000)["graph"]["edges"] == []                                # and gone after 20 s


def test_graph_uses_the_latest_report_of_each_node():
    s = state()
    s.ingest(report(2, [entry(1), entry(3)], 1000))
    s.ingest(report(2, [entry(1)], 3000))                                           # the link to 3 dropped out
    assert [(e["a"], e["b"]) for e in s.snapshot(3100)["graph"]["edges"]] == [("1", "2")]


def test_graph_ignores_unknown_rssi_and_self_entries():
    g = build_graph({"2": {"rx_ms": 0, "entries": [entry(2), {**entry(1), "rssi_dbm": None}]}},
                    {"1": (0, 0), "2": (1, 1)}.get, 100)
    assert len(g["edges"]) == 1 and g["edges"][0]["rssi_dbm"] is None


def test_vehicle_is_a_link_endpoint_at_its_live_position_and_not_when_lost():
    s = state()
    s.ingest(ev("pose.est", {"mobile": "6", "mode": "ROUTE_1D", "x_mm": 1000, "y_mm": None, "sigma_mm": 50}, 900, node=6))
    s.ingest(report(2, [entry(6)], 1000))
    (e,) = s.snapshot(1200)["graph"]["edges"]
    assert (e["a"], e["b"]) == ("2", "6")
    assert s.snapshot(7000)["graph"]["edges"] == []                                 # pose older than 5 s: no endpoint


# ---- vehicles ----
def test_car_s_is_mapped_onto_the_route_and_ugv_keeps_a_ten_second_trail():
    s = state()
    s.ingest(ev("pose.est", {"mobile": "6", "mode": "ROUTE_1D", "x_mm": 1500, "y_mm": None, "sigma_mm": 40}, 100, node=6))
    for i in range(30):
        s.ingest(ev("pose.est", {"mobile": "30", "mode": "MULTILAT_2D", "x_mm": 1000 + 10 * i, "y_mm": 800,
                                 "sigma_mm": 80}, 500 * i, node=30))
    snap = s.snapshot(14600)
    car, ugv = snap["poses"]["6"], snap["poses"]["30"]
    assert (car["kind"], car["label"], car["node"]) == ("car", "Car", "6")
    assert (car["map"]["x_mm"], car["map"]["y_mm"], car["map"]["clamped"]) == (2000, 1500, False)
    assert (ugv["kind"], ugv["label"]) == ("ugv", "UGV") and ugv["map"]["x_mm"] == 1290
    ages = [pt[2] for pt in ugv["trail"]]
    assert max(ages) <= 10000 and min(ages) == 100 and len(ugv["trail"]) == 20       # 10 s at 2 Hz
    assert ugv["trail"] == sorted(ugv["trail"], key=lambda pt: -pt[2])               # oldest first


def test_car_beyond_the_route_is_held_at_the_end_and_lost_poses_leave_no_trail():
    s = state()
    s.ingest(ev("pose.est", {"mobile": "6", "mode": "ROUTE_1D", "x_mm": 9000, "y_mm": None, "sigma_mm": 40}, 100, node=6))
    s.ingest(ev("pose.est", {"mobile": "30", "mode": "MULTILAT_2D", "x_mm": 1, "y_mm": 2, "sigma_mm": None}, 100,
                node=30, status="LOST"))
    snap = s.snapshot(200)
    assert (snap["poses"]["6"]["map"]["x_mm"], snap["poses"]["6"]["map"]["clamped"]) == (4500, True)
    assert snap["poses"]["30"]["trail"] == [] and snap["poses"]["30"]["validity"] == "LOST"


def test_vehicles_are_matched_by_name_as_well_for_the_mock_feed():
    s = state()
    s.ingest(ev("pose.est", {"mobile": "car", "mode": "ROUTE_1D", "x_mm": 600, "y_mm": None, "sigma_mm": 40}, 100))
    assert s.snapshot(200)["poses"]["car"]["kind"] == "car"


def test_vehicle_zone_role_and_coordinator_health():
    s = state()
    for mob, node in (("6", 6), ("30", 30)):
        s.ingest(ev("pose.est", {"mobile": mob, "mode": "ROUTE_1D" if node == 6 else "MULTILAT_2D", "x_mm": 1500,
                                 "y_mm": None if node == 6 else 800, "sigma_mm": 50}, 100, node=node))
    s.ingest(ev("zone.state", {"state": "GRANTED", "holder": "30", "queue": ["6"], "lease_id": "1:1",
                               "lease_remaining_ms": 5000, "run_enable": True,
                               "health": [{"node": 30, "health": 2}, {"node": 6, "health": 1}]}, 150, node=7))
    s.ingest(ev("zone.deny", {"mobile": "6", "reason": "GRANTED_OTHER"}, 160, node=7))
    p = s.snapshot(200)["poses"]
    assert p["30"]["zone"] == {"state": "GRANTED", "role": "HOLDER", "wait": None, "health": "VALID"}
    assert p["6"]["zone"] == {"state": "GRANTED", "role": "QUEUED", "wait": "GRANTED_OTHER", "health": "DEGRADED"}


# ---- STOP banner ----
def stop_cmd(node, t, stop=True):
    return ev("node.command", {"origin": str(node), "command_id": 5, "target": "255", "opcode": 1 if stop else 2,
                               "stop": stop}, t, node=node, hop_count=1)


def zone(t, run_enable):
    return ev("zone.state", {"state": "FREE", "queue": [], "run_enable": run_enable}, t, node=7)


def test_no_banner_while_run_enable_is_set():
    s = state()
    s.ingest(zone(100, True))
    assert s.snapshot(200)["stop"]["active"] is False


def test_command_then_run_enable_zero_names_the_node_until_run_enable_returns():
    s = state()
    s.ingest(zone(100, True))
    s.ingest(stop_cmd(3, 1000))
    pressed = s.snapshot(1500)["stop"]
    assert (pressed["active"], pressed["phase"], pressed["node"], pressed["label"]) == (True, "PRESSED", "3", "Far")
    s.ingest(zone(1800, False))
    st = s.snapshot(2000)["stop"]
    assert (st["active"], st["phase"], st["node"], st["label"], st["since_ms"]) == (True, "STOPPED", "3", "Far", 200)
    assert s.snapshot(60000)["stop"]["phase"] == "STOPPED"                          # stays until run_enable returns
    s.ingest(zone(2800, False))                                                     # heartbeats keep repeating it
    assert s.snapshot(2900)["stop"]["node"] == "3"
    s.ingest(zone(61000, True))
    assert s.snapshot(61100)["stop"]["active"] is False
    s.ingest(zone(62000, False))                                                    # a later withdrawal is not blamed on the old press
    assert s.snapshot(62100)["stop"]["node"] is None


def test_pressed_banner_expires_when_the_coordinator_never_follows():
    s = state()
    s.ingest(stop_cmd(2, 1000))
    assert s.snapshot(5900)["stop"]["phase"] == "PRESSED"
    assert s.snapshot(6100)["stop"]["active"] is False


def test_run_enable_zero_first_gets_its_node_from_a_command_that_follows():
    s = state()
    s.ingest(zone(1000, False))
    assert s.snapshot(1100)["stop"] == {"active": True, "phase": "STOPPED", "node": None, "label": None,
                                        "since_ms": 100}
    s.ingest(stop_cmd(7, 1200))
    assert s.snapshot(1300)["stop"]["node"] == "7"


def test_other_commands_do_not_press_stop_and_stop_raises_one_alert():
    s = state()
    s.ingest(stop_cmd(3, 1000, stop=False))
    assert s.snapshot(1100)["stop"]["active"] is False
    s.ingest(stop_cmd(3, 2000))
    s.ingest(zone(2100, False))
    s.ingest(zone(3100, False))
    alerts = [a for a in s.snapshot(3200)["alerts"] if a["code"] == "STOP"]
    assert len(alerts) == 1 and alerts[0]["active"] and "node 3" in alerts[0]["text"]
    s.ingest(zone(4000, True))
    assert not [a for a in s.snapshot(4100)["alerts"] if a["code"] == "STOP" and a["active"]]


def test_zone_status_without_run_enable_changes_nothing():
    s = state()
    s.ingest(stop_cmd(3, 1000))
    s.ingest(ev("zone.state", {"state": "FREE", "queue": []}, 1100, node=7))        # the mock feed carries none
    assert s.snapshot(1200)["stop"]["phase"] == "PRESSED"
    assert s.snapshot(1200)["zone"]["run_enable"] is None


def test_heartbeat_with_run_enable_set_does_not_cancel_a_pressed_stop():
    s = state()
    s.ingest(stop_cmd(3, 1000))
    s.ingest(zone(1100, True))                                                      # coordinator has not reacted yet
    assert s.snapshot(1200)["stop"]["phase"] == "PRESSED"
