import time
import unittest

from proximesh_dashboard.rerun_sink import EventMapper, RerunSink, load_rerun, wall_seconds
from .helpers import ev


class FakeRec:
    def __init__(self, fail=False, delay=0.0):
        self.calls, self.fail, self.delay, self.saved = [], fail, delay, None

    def set_time(self, name, timestamp):
        self.calls.append(("time", name, timestamp))

    def log(self, path, obj, static=False):
        if self.fail:
            raise RuntimeError("boom")
        time.sleep(self.delay)
        self.calls.append(("log", path, obj, static))

    def save(self, p):
        self.saved = p

    def flush(self):
        pass

    def logs(self, prefix=""):
        return [c for c in self.calls if c[0] == "log" and c[1].startswith(prefix)]


class FakeRr:
    """Stands in for the rerun module: each archetype is recorded as (name, args, kwargs)."""
    class TextLogLevel:
        INFO, WARN = "INFO", "WARN"

    def __init__(self, rec):
        self._rec = rec

    def RecordingStream(self, app_id):
        return self._rec

    def __getattr__(self, name):
        return lambda *a, **k: (name, a, k)


def mapper():
    rec = FakeRec()
    return EventMapper(FakeRr(rec), rec), rec


class MapperTests(unittest.TestCase):
    def test_timeline_is_wall_clock_seconds(self):
        m, rec = mapper()
        e = ev("pose.est", {"mobile": "M1", "x_mm": 1, "y_mm": 2}, 10)
        m.log(e)
        self.assertEqual(rec.calls[0], ("time", "time", wall_seconds(e)))
        self.assertGreater(wall_seconds(e), 1.6e9)

    def test_pose_becomes_labelled_point_in_metres(self):
        m, rec = mapper()
        m.log(ev("pose.est", {"mobile": "M1", "x_mm": 1500, "y_mm": 2500, "sigma_mm": 40}, 10, status="DEGRADED"))
        (_, path, obj, _), = rec.logs("proximesh/world/mobiles")
        self.assertEqual(path, "proximesh/world/mobiles/M1")
        self.assertEqual(obj[1][0], [[1.5, 2.5, 0.0]])
        self.assertEqual(obj[2]["labels"], ["M1 DEGRADED"])
        self.assertEqual(rec.logs("proximesh/poses/M1/sigma_mm")[0][2][1][0], 40.0)
        self.assertEqual(rec.logs("proximesh/log"), [])   # periodic: no text log

    def test_route_1d_pose_is_scalar_not_point(self):
        m, rec = mapper()
        m.log(ev("pose.est", {"mobile": "C1", "mode": "ROUTE_1D", "x_mm": 900, "y_mm": None}, 10))
        self.assertEqual(rec.logs("proximesh/world/mobiles"), [])
        self.assertEqual(rec.logs("proximesh/poses/C1/route_s_mm")[0][2][1][0], 900.0)

    def test_node_status_scalars_and_one_info_line(self):
        m, rec = mapper()
        for t in (10, 20):
            m.log(ev("node.status", {"name": "N1", "role": "RELAY", "battery_mv": 3900}, t))
        self.assertEqual(len(rec.logs("proximesh/nodes/N1/info")), 1)
        self.assertEqual(len(rec.logs("proximesh/nodes/N1/battery_mv")), 2)

    def test_link_quality_scalars(self):
        m, rec = mapper()
        m.log(ev("link.neighbor", {"a": "N1", "b": "N2", "rssi_dbm": -61, "loss_pct": 2}, 10))
        self.assertEqual(rec.logs("proximesh/links/N1-N2/rssi_dbm")[0][2][1][0], -61.0)
        self.assertEqual(rec.logs("proximesh/links/N1-N2/loss_pct")[0][2][1][0], 2.0)

    def test_zone_state_logged_on_change_only(self):
        m, rec = mapper()
        for st in ("FREE", "FREE", "GRANTED"):
            m.log(ev("zone.state", {"state": st, "holder": None, "queue": []}, 10))
        self.assertEqual(len(rec.logs("proximesh/zone/state")), 2)
        self.assertEqual(len(rec.logs("proximesh/zone/queue_len")), 3)

    def test_other_events_and_alerts_become_text_logs(self):
        m, rec = mapper()
        m.log(ev("zone.deny", {"mobile": "M1", "reason": "WAIT"}, 10))
        m.log(ev("alert", {"code": "X", "severity": "WARN", "detail": "d"}, 20))
        (a, b) = rec.logs("proximesh/log")
        self.assertEqual(a[2][2]["level"], "INFO")
        self.assertIn("reason=WAIT", a[2][1][0])
        self.assertEqual(b[2][2]["level"], "WARN")

    def test_static_arena(self):
        m, rec = mapper()
        m.static_arena()
        self.assertTrue(all(c[3] for c in rec.logs("proximesh/world")))
        self.assertEqual(len(rec.logs("proximesh/world")), 2)


def wait_for(cond, s=2.0):
    end = time.time() + s
    while time.time() < end and not cond():
        time.sleep(0.01)
    return cond()


class SinkTests(unittest.TestCase):
    def test_events_are_logged_off_thread_and_save_is_used(self):
        rec = FakeRec()
        s = RerunSink(FakeRr(rec), save="x.rrd")
        s.write(ev("link.neighbor", {"a": "A", "b": "B", "rssi_dbm": -50}, 1))
        self.assertTrue(wait_for(lambda: rec.logs("proximesh/links")))
        s.close()
        self.assertEqual(rec.saved, "x.rrd")

    def test_failure_disables_sink_and_never_raises_into_ingest(self):
        rec = FakeRec(fail=True)
        s = RerunSink(FakeRr(rec))
        s.write(ev("link.neighbor", {"a": "A", "b": "B", "rssi_dbm": -50}, 1))
        self.assertTrue(wait_for(lambda: not s.enabled))
        s.write(ev("link.neighbor", {"a": "A", "b": "B", "rssi_dbm": -50}, 2))   # no exception
        s.close()

    def test_slow_sink_does_not_block_write(self):
        rec = FakeRec(delay=0.2)
        s = RerunSink(FakeRr(rec))
        t0 = time.monotonic()
        for i in range(200):
            s.write(ev("link.neighbor", {"a": "A", "b": "B", "rssi_dbm": -50}, i))
        self.assertLess(time.monotonic() - t0, 0.5)
        s.enabled = False
        s._q.put(None)

    def test_missing_rerun_gives_clear_message(self):
        try:
            import rerun  # noqa: F401
            self.skipTest("rerun-sdk is installed")
        except ImportError:
            pass
        with self.assertRaises(RuntimeError) as c:
            load_rerun()
        self.assertIn("requirements-rerun.txt", str(c.exception))


if __name__ == "__main__":
    unittest.main()
