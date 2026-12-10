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


class MeshFailureLarge(Large, unittest.TestCase):
    sid = "mesh-failure-large"

    def test_size_and_partition(self):
        w, tr = world(self.sid)
        self.assertGreaterEqual(len(tr["world"]["nodes"]), 100)
        self.assertEqual(tr["core_in_loop"], [])
        self.assertGreaterEqual(len(w.failed), 4)
        self.assertIsNotNone(w.partition_start)
        self.assertIsNotNone(w.partition_end)
        self.assertLess(w.partition_start, w.partition_end)
        self.assertTrue(events(tr, "alert", "Mesh partitioned"))
        self.assertTrue(events(tr, "recover", "Partition healed"))
        delivery, hops, broken = series(tr, "delivery"), series(tr, "hops"), series(tr, "broken")
        a, b = at(tr, w.partition_start + 3.0), at(tr, w.partition_end)
        self.assertLess(max(delivery[a:b]), 0.7)             # about half the nodes cannot reach the bridge
        self.assertGreaterEqual(max(broken[a:b]), 50)
        self.assertGreaterEqual(min(delivery[at(tr, w.partition_end + 12.0):]), 0.9)   # healed
        self.assertGreater(max(hops), 8)                     # many hops on a large floor
        self.assertEqual(broken[-1], 0)

    def test_cut_nodes_deliver_nothing(self):
        w, tr = world(self.sid)
        x = {n["id"]: n["x"] for n in tr["world"]["nodes"]}
        cut = {n for n in x if x[n] > 52.0 and n != "W"}
        lo, hi = w.partition_start + 1.0, w.partition_end - 0.0
        late = [m for m in tr["messages"] if lo <= m["t"] < hi and m["path"][0] in cut and m["ok"]]
        self.assertEqual(late, [])


class EmergencyLarge(Large, unittest.TestCase):
    sid = "emergency-large"

    def test_two_hazards_and_reactions(self):
        w, tr = world(self.sid)
        self.assertEqual(len(tr["world"]["nodes"]), 80)
        self.assertEqual(len(events(tr, "alert")), 2)        # one detection per hazard
        self.assertEqual(len([a for a in tr["world"]["areas"] if a["id"].startswith("hazard-")]), 2)
        nodes = tr["frames"]["nodes"]
        up = NODE_STATES.index("UP")
        alert = NODE_STATES.index("ALERT")
        self.assertTrue(all(c["s"][0] == up for c in nodes.values()))
        self.assertTrue(all(c["s"][-1] == alert for c in nodes.values()))   # the flood reaches every node
        self.assertEqual(len(events(tr, text="Every node has the")), 2)
        self.assertGreaterEqual(len(events(tr, text="brakes short")) + len(events(tr, text="drives out")), 3)
        self.assertGreaterEqual(len(events(tr, text="detours")), 3)
        kinds = {a["id"]: a["kind"] for a in tr["agents"]}
        persons = [i for i, k in kinds.items() if k == "person"]
        self.assertEqual(len(persons), 12)
        done = AGENT_STATES.index("DONE")
        agents = tr["frames"]["agents"]
        self.assertTrue(all(agents[i]["s"][-1] == done for i in persons))   # everyone reached an assembly point
        self.assertEqual(series(tr, "near")[-1], 0)

    def test_flood_is_hop_by_hop(self):
        w, tr = world(self.sid)
        for h in range(2):
            ta = sorted(w.alert_at[h].values())
            self.assertEqual(len(ta), 80)
            self.assertGreater(ta[-1] - ta[0], 800)           # ms: spread over many backoff periods, not instantaneous
            self.assertGreaterEqual(max(w.hops[h].values()), 6)


class ProximityShareLarge(Large, unittest.TestCase):
    sid = "proximity-share-large"

    def test_rule_holds_for_every_chunk(self):
        w, tr = world(self.sid)
        self.assertEqual(len(tr["agents"]), 30)
        self.assertTrue(w.chunk_checks)
        for t, rng_m, age in w.chunk_checks:
            self.assertLessEqual(rng_m, 2.0, "chunk at %d ms sent on a range of %.2f m" % (t, rng_m))
            self.assertLessEqual(age, 1600, "chunk at %d ms sent on a %d ms old range" % (t, age))
        for e in events(tr, "info", "allowed at"):
            self.assertLessEqual(float(re.search(r"allowed at ([0-9.]+) m", e["text"]).group(1)), 2.0)

    def test_every_outcome_occurs(self):
        w, tr = world(self.sid)
        res = w.results
        self.assertGreaterEqual(len(res), 25)
        self.assertGreaterEqual(sum(1 for k, _ in res if k == "delivered"), 5)
        self.assertGreaterEqual(sum(1 for k, why in res if k == "refused" and why == "OUT_OF_RANGE"), 1)
        self.assertGreaterEqual(sum(1 for k, why in res if k == "refused" and why == "STALE"), 1)
        self.assertGreaterEqual(sum(1 for k, _ in res if k == "aborted"), 1)
        self.assertGreaterEqual(w.peak, 3)                   # several transfers at once
        for e in events(tr, "drop", "refused, range"):
            self.assertGreater(float(re.search(r"range ([0-9.]+) m", e["text"]).group(1)), 2.0)
        for e in events(tr, "drop", "aborted"):
            self.assertIn("delete", e["text"])
        self.assertEqual(tr["frames"]["zones"], {})



if __name__ == "__main__":
    unittest.main()
