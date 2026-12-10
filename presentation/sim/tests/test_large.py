"""Tests of the large scenarios: shape (SCHEMA.md), determinism by seed, and for the SIMULATED ones the safety
monitors of the real kernels. Run from presentation/sim: python -m unittest discover -s tests"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from proximesh_sim import core  # noqa: E402
from proximesh_sim.scenarios import module  # noqa: E402
from proximesh_sim.trace import AGENT_STATES, NODE_STATES, Z_FREE, dumps  # noqa: E402
import test_sim  # noqa: E402

world = test_sim.world
_shape = test_sim.Shape("check")
_safety = test_sim.CoordinationSafety("common")
SHORT_S = 20.0      # duration of the extra runs that check determinism and the effect of the seed


def events(tr, kind=None, text=None):
    return [e for e in tr["events"] if (kind is None or e["kind"] == kind) and (text is None or text in e["text"])]


def series(tr, sid):
    return {s["id"]: s["v"] for s in tr["metrics"]["series"]}[sid]


def at(tr, t):
    return int(round(t / tr["frames"]["dt"]))


class Large:
    """Checks shared by the large scenarios; each subclass names its scenario."""
    sid = None
    simulated = False

    def tr(self, seed=1):
        return world(self.sid, seed)[1]

    def test_shape(self):
        tr = self.tr()
        self.assertEqual(tr["scenario"], self.sid)
        self.assertEqual(tr["label"], "SIMULATED" if self.simulated else "ILLUSTRATIVE")
        _shape.check(tr)

    def test_deterministic_and_seeded(self):
        run = module(self.sid).run
        d = SHORT_S if self.simulated else None
        a = dumps((run(1, d) if d else run(1)).trace())
        b = dumps((run(1, d) if d else run(1)).trace())
        self.assertEqual(a, b)
        if not self.simulated:
            self.assertEqual(a, dumps(self.tr()))      # the full-length run is the same one
        c = dumps((run(2, d) if d else run(2)).trace())
        self.assertNotEqual(a, c)


class CrossroadsCity(Large, unittest.TestCase):
    sid = "crossroads-city"
    simulated = True

    def test_invariants(self):
        w, tr = world(self.sid)
        _safety.common(w)                                    # no violation, never two vehicles in a zone, leases at every entry
        self.assertGreaterEqual(len(w.cars), 40)
        self.assertEqual(len(w.coords), 9)
        self.assertGreater(len(w.entries), 100)

    def test_registration(self):
        w, tr = world(self.sid)
        for z, node in w.coords.items():
            crossing = [c for c in w.cars if any(x.zone == z for x in c.route.cross)]
            self.assertEqual(node.geom.n_mobiles, len(crossing))
            self.assertLessEqual(node.geom.n_mobiles, core.MAX_MOBILES)
            self.assertLess(node.geom.n_mobiles, len(w.cars))   # not every vehicle is registered everywhere
        for c in w.cars:
            self.assertTrue(2 <= len(c.route.cross) <= 4)
            self.assertEqual(set(c.clients), {x.zone for x in c.route.cross})

    def test_centre_outage(self):
        w, tr = world(self.sid)
        t_off, t_on = (w.unplug_t - w.t0) / 1000.0, (w.restart_t - w.t0) / 1000.0
        z = "Z%d:" % w.fault_zone
        grants = [e for e in events(tr, "grant", "GRANT lease")]
        self.assertTrue([e for e in grants if e["text"].startswith(z) and e["t"] < t_off])
        self.assertFalse([e for e in grants if e["text"].startswith(z) and t_off <= e["t"] < t_on + 9.0],
                         "grant by the unplugged zone, or during its restart grace")
        self.assertTrue([e for e in grants if e["text"].startswith(z) and e["t"] > t_on + 9.0], "no grants after the grace")
        others = [e for e in grants if not e["text"].startswith(z) and t_off < e["t"] < t_on]
        self.assertGreaterEqual(len(others), 5, "the other eight zones kept granting during the outage")
        self.assertTrue(events(tr, "expire", "STOPPED_IN_ZONE"))
        self.assertTrue(events(tr, "grant", "evacuation GRANT"))
        self.assertTrue(events(tr, "recover", "BOOT_GRACE"))
        stopped = series(tr, "stopped")
        self.assertGreaterEqual(max(stopped[at(tr, t_off):at(tr, t_on)]), 1)


class WarehouseLarge(Large, unittest.TestCase):
    sid = "warehouse-large"
    simulated = True

    def test_invariants(self):
        w, tr = world(self.sid)
        _safety.common(w)
        self.assertEqual(len(w.robots), 40)
        self.assertEqual(len(w.coords), 12)

    def test_registration(self):
        w, tr = world(self.sid)
        for z, node in w.coords.items():
            self.assertLessEqual(node.geom.n_mobiles, core.MAX_MOBILES)
            self.assertEqual(node.geom.n_mobiles, len([r for r in w.robots if z in r.clients]))
        for r in w.robots:
            self.assertEqual(len(r.clients), 4)

    def test_two_failures_and_clears(self):
        w, tr = world(self.sid)
        self.assertEqual(len(w.failures), 2)
        t_fail = [(f.fault_t - w.t0) / 1000.0 for f in w.failures]
        self.assertLess(t_fail[0] + 10.0, t_fail[1])         # at different times
        self.assertNotEqual(w.failures[0].zone, w.failures[1].zone)
        clears = [e["t"] for e in events(tr, text="operator CLEAR accepted")]
        self.assertEqual(len(clears), 2)
        self.assertEqual(len(events(tr, "alert", "STUCK_IN_ZONE")), 2)
        ts, zones = tr["frames"]["t"], tr["frames"]["zones"]
        for f, t0 in zip(w.failures, t_fail):
            self.assertTrue(f.cleared)
            t_clear = min(c for c in clears if c > t0)
            held = [s for t, s in zip(ts, zones[str(f.zone)]["s"]) if t0 <= t < t_clear]
            self.assertTrue(held and Z_FREE not in held, "aisle A%d was freed before its operator CLEAR" % f.zone)
            others = [e for e in events(tr, "grant", "GRANT lease") if t0 < e["t"] < t_clear
                      and not e["text"].startswith("A%d:" % f.zone)]
            self.assertGreaterEqual(len(others), 3, "other aisles kept granting")
        self.assertTrue([e for e in events(tr, "expire")])


if __name__ == "__main__":
    unittest.main()
