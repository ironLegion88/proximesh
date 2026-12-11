import unittest

from proximesh_dashboard.model import DashboardState
from tests.helpers import ev


def pose(t, mobile="ugv", status="VALID", age=20, x=1000, y=2000):
    return ev("pose.est", {"mobile": mobile, "mode": "MULTILAT_2D", "x_mm": x, "y_mm": y,
                           "sigma_mm": 80}, t, status=status, age=age)


class PoseTests(unittest.TestCase):
    def test_fresh_valid_is_current_with_age(self):
        s = DashboardState()
        s.ingest(pose(1000))
        p = s.snapshot(1100)["poses"]["ugv"]
        self.assertEqual(p["status"], "CURRENT")
        self.assertEqual(p["age_ms"], 120)  # reported 20 + 100 since receipt

    def test_old_position_is_stale_never_current(self):
        s = DashboardState()
        s.ingest(pose(1000))
        p = s.snapshot(2500)["poses"]["ugv"]
        self.assertEqual(p["status"], "STALE")
        self.assertEqual(p["validity"], "VALID")  # node still said VALID; display says STALE

    def test_stale_alert_raised_once_then_cleared_on_fresh_pose(self):
        s = DashboardState()
        s.ingest(pose(1000))
        s.snapshot(2500)
        s.snapshot(3000)
        stale = [a for a in s.snapshot(3000)["alerts"] if a["code"] == "STALE_POSE"]
        self.assertEqual(len(stale), 1)
        self.assertTrue(stale[0]["active"])
        s.ingest(pose(3100))
        stale = [a for a in s.snapshot(3200)["alerts"] if a["code"] == "STALE_POSE"]
        self.assertEqual(len(stale), 1)
        self.assertFalse(stale[0]["active"])

    def test_degraded_and_lost_are_not_current(self):
        s = DashboardState()
        s.ingest(pose(1000, status="DEGRADED"))
        s.ingest(pose(1000, mobile="car", status="LOST"))
        snap = s.snapshot(1010)["poses"]
        self.assertEqual(snap["ugv"]["status"], "DEGRADED")
        self.assertEqual(snap["car"]["status"], "LOST")

    def test_route_1d_keeps_null_y(self):
        s = DashboardState()
        s.ingest(ev("pose.est", {"mobile": "car", "mode": "ROUTE_1D", "x_mm": 1500, "y_mm": None,
                                 "sigma_mm": 50}, 0))
        p = s.snapshot(10)["poses"]["car"]
        self.assertIsNone(p["y_mm"])
        self.assertEqual(p["mode"], "ROUTE_1D")


class ZoneTests(unittest.TestCase):
    def zs(self, t, state, holder=None, rem=None, **kw):
        return ev("zone.state", {"zone_id": "Z1", "state": state, "epoch": 3, "holder": holder,
                                 "lease_id": "3:1" if holder else None, "lease_remaining_ms": rem, **kw}, t)

    def test_lease_counts_down(self):
        s = DashboardState()
        s.ingest(self.zs(1000, "GRANTED", "ugv", 8000))
        z = s.snapshot(3000)["zone"]
        self.assertEqual((z["state"], z["holder"], z["lease_remaining_ms"]), ("GRANTED", "ugv", 6000))
        self.assertEqual(s.snapshot(20000)["zone"]["lease_remaining_ms"], 0)

    def test_wait_recorded_and_cleared_when_free(self):
        s = DashboardState()
        s.ingest(self.zs(0, "GRANTED", "ugv", 8000))
        s.ingest(ev("zone.deny", {"mobile": "car", "reason": "GRANTED_OTHER"}, 10))
        self.assertEqual(s.snapshot(20)["zone"]["waiting"], {"car": "GRANTED_OTHER"})
        s.ingest(ev("zone.clearance", {"basis": "RELEASE+POSITION", "lease_id": "3:1"}, 30))
        s.ingest(self.zs(40, "FREE"))
        z = s.snapshot(50)["zone"]
        self.assertEqual(z["waiting"], {})
        self.assertEqual(z["last_clearance"]["basis"], "RELEASE+POSITION")
        self.assertIsNone(z["lease_remaining_ms"])

    def test_coordinator_lost_without_heartbeat(self):
        s = DashboardState()
        self.assertEqual(s.snapshot(0)["zone"]["coordinator"], "LOST")
        s.ingest(self.zs(0, "FREE"))
        self.assertEqual(s.snapshot(500)["zone"]["coordinator"], "OK")
        self.assertEqual(s.snapshot(5000)["zone"]["coordinator"], "LOST")

    def test_coordinator_alert_event_becomes_alert(self):
        s = DashboardState()
        s.ingest(ev("alert", {"code": "INTRUSION", "severity": "CRIT", "mobile": "ugv"}, 5))
        a = s.snapshot(6)["alerts"][0]
        self.assertEqual((a["code"], a["severity"], a["active"]), ("INTRUSION", "CRIT", True))

    def stuck(self, s, now):
        return [a for a in s.snapshot(now)["alerts"] if a["code"] == "STUCK_IN_ZONE"]

    def test_expired_lease_with_holder_inside_raises_stuck_in_zone(self):
        s = DashboardState()
        s.ingest(self.zs(0, "GRANTED", "6", 4000))
        self.assertEqual(self.stuck(s, 100), [])
        s.ingest(self.zs(4000, "UNCERTAIN", "6", 0))               # lease ran out, holder kept
        s.ingest(self.zs(4200, "UNCERTAIN", "6", 0))
        a = self.stuck(s, 4300)
        self.assertEqual(len(a), 1)                                # raised once, not per heartbeat
        self.assertEqual((a[0]["severity"], a[0]["active"], a[0]["subject"]), ("CRIT", True, "6"))
        self.assertEqual(a[0]["text"], "node 6 lost inside the zone; zone stays reserved")
        logged = [l for l in s.snapshot(4300)["log"] if "STUCK_IN_ZONE" in l["text"]]
        self.assertEqual(len(logged), 1)

    def test_stuck_in_zone_closes_when_the_zone_leaves_uncertain(self):
        s = DashboardState()
        s.ingest(self.zs(4000, "UNCERTAIN", "6", 0))
        self.assertTrue(self.stuck(s, 4100)[0]["active"])
        s.ingest(self.zs(5000, "GRANTED", "6", 3000))              # evacuation GRANT
        a = self.stuck(s, 5100)
        self.assertEqual((len(a), a[0]["active"]), (1, False))
        s.ingest(self.zs(6000, "UNCERTAIN", "6", 0))               # stuck again: a new alert
        self.assertEqual(len(self.stuck(s, 6100)), 2)
        s.ingest(self.zs(7000, "FREE"))                            # operator clear
        self.assertFalse(self.stuck(s, 7100)[0]["active"])

    def test_uncertain_without_holder_or_with_lease_time_is_not_stuck(self):
        s = DashboardState()
        s.ingest(self.zs(0, "UNCERTAIN"))
        s.ingest(self.zs(100, "UNCERTAIN", "6", None))
        s.ingest(self.zs(200, "UNCERTAIN", "6", 500))
        self.assertEqual(self.stuck(s, 300), [])

    def test_stuck_in_zone_survives_replay(self):
        import json, tempfile
        from pathlib import Path
        from proximesh_dashboard.replay import ReplaySession
        events = [self.zs(0, "GRANTED", "6", 4000), self.zs(4000, "UNCERTAIN", "6", 0)]
        events += [self.zs(4000 + 200 * i, "UNCERTAIN", "6", 0) for i in range(1, 11)]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "run.jsonl"
            path.write_text("".join(json.dumps(e) + chr(10) for e in events), encoding="utf-8")
            now = [1000.0]
            session = ReplaySession(path, loop=False, clock=lambda: now[0])
            now[0] += 10.0
            snap = session.snapshot()
        self.assertEqual(snap["zone"]["state"], "UNCERTAIN")
        self.assertEqual([a["code"] for a in snap["alerts"]], ["STUCK_IN_ZONE"])
        self.assertTrue(any("STUCK_IN_ZONE" in l["text"] for l in snap["log"]))


class NodeTests(unittest.TestCase):
    def test_node_goes_offline_and_recovers(self):
        s = DashboardState()
        s.ingest(ev("node.status", {"name": "A1", "role": "anchor"}, 0))
        self.assertEqual(s.snapshot(1000)["nodes"][0]["status"], "ONLINE")
        snap = s.snapshot(5000)
        self.assertEqual(snap["nodes"][0]["status"], "OFFLINE")
        self.assertEqual(snap["alerts"][0]["code"], "NODE_OFFLINE")
        s.ingest(ev("node.status", {"name": "A1", "role": "anchor"}, 5100))
        snap = s.snapshot(5200)
        self.assertEqual(snap["nodes"][0]["status"], "ONLINE")
        self.assertFalse(snap["alerts"][0]["active"])

    def test_unknown_event_type_is_counted_not_fatal(self):
        s = DashboardState()
        s.ingest(ev("diag.timing", {"x": 1}, 0))
        self.assertEqual(s.snapshot(1)["events"], 1)

    def test_link_staleness(self):
        s = DashboardState()
        s.ingest(ev("link.neighbor", {"a": "A1", "b": "car", "rssi_dbm": -60, "loss_pct": 0}, 0))
        self.assertEqual(s.snapshot(100)["links"][0]["status"], "FRESH")
        self.assertEqual(s.snapshot(9000)["links"][0]["status"], "STALE")


if __name__ == "__main__":
    unittest.main()
