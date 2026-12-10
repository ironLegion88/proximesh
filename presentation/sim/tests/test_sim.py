"""Simulator tests: determinism, trace shape (SCHEMA.md), and the safety monitors of the SIMULATED
scenarios. Run from presentation/sim: python -m unittest discover -s tests"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from proximesh_sim import cli, core  # noqa: E402
from proximesh_sim.scenarios import SCENARIOS, module  # noqa: E402
from proximesh_sim.trace import (AGENT_STATES, ZONE_STATES, NODE_STATES, EVENT_KINDS, MESSAGE_KINDS,  # noqa: E402
                                 Z_FREE, dumps)

_RUNS = {}
# The five scenarios of the first release; the large ones are covered in test_large.py, which reuses the shape check.
BASE = ["crossroads", "warehouse", "mesh-failure", "emergency", "proximity-share"]


def world(sid, seed=1):
    key = (sid, seed)
    if key not in _RUNS:
        w = module(sid).run(seed)
        _RUNS[key] = (w, w.trace())
    return _RUNS[key]


class Determinism(unittest.TestCase):
    def test_same_seed_same_bytes(self):
        for sid in BASE:
            with self.subTest(sid):
                a = dumps(world(sid)[1])
                b = dumps(module(sid).run(1).trace())
                self.assertEqual(a, b)

    def test_seed_matters(self):
        self.assertNotEqual(dumps(world("crossroads")[1]), dumps(world("crossroads", 2)[1]))


class Shape(unittest.TestCase):
    def check(self, tr):
        for k in ("schema", "scenario", "title", "subtitle", "label", "core_in_loop", "seed", "duration_s",
                  "generated_by", "core_rev", "assumptions", "claim", "world", "agents", "states", "frames",
                  "events", "messages", "metrics"):
            self.assertIn(k, tr)
        self.assertEqual(tr["schema"], "proximesh.simtrace/1")
        self.assertIn(tr["label"], ("SIMULATED", "ILLUSTRATIVE"))
        if tr["label"] == "SIMULATED":
            self.assertTrue(tr["core_in_loop"])
            self.assertTrue(tr["core_rev"])
        else:
            self.assertEqual(tr["core_in_loop"], [])
        self.assertTrue(tr["claim"] and "not a" in tr["claim"])
        self.assertTrue(tr["assumptions"])
        for a in tr["assumptions"]:
            self.assertEqual(set(a), {"k", "v"})
        self.assertEqual(tr["states"], {"agent": AGENT_STATES, "zone": ZONE_STATES, "node": NODE_STATES})
        w = tr["world"]
        for k in ("w", "h", "areas", "paths", "zones", "stop_lines", "nodes"):
            self.assertIn(k, w)
        zone_ids = {z["id"] for z in w["zones"]}
        node_ids = {n["id"] for n in w["nodes"]}
        agent_ids = {a["id"] for a in tr["agents"]}
        for s in w["stop_lines"]:
            self.assertIn(s["zone"], zone_ids)
        f = tr["frames"]
        n = len(f["t"])
        self.assertEqual(n, int(round(tr["duration_s"] / f["dt"])) + 1)
        self.assertEqual(f["t"][0], 0.0)
        self.assertEqual(set(f["agents"]), agent_ids)
        for cols in f["agents"].values():
            self.assertEqual(set(cols), {"x", "y", "h", "s"})
            for c in cols.values():
                self.assertEqual(len(c), n)
            self.assertTrue(all(0 <= s < len(AGENT_STATES) for s in cols["s"]))
        self.assertEqual(set(f["zones"]), {str(z) for z in zone_ids})
        for cols in f["zones"].values():
            self.assertEqual(set(cols), {"s", "holder", "lease_ms"})
            for c in cols.values():
                self.assertEqual(len(c), n)
            self.assertTrue(all(0 <= s < len(ZONE_STATES) for s in cols["s"]))
            self.assertTrue(all(h is None or h in agent_ids for h in cols["holder"]))
        self.assertTrue(set(f["nodes"]) <= node_ids)
        for cols in f["nodes"].values():
            self.assertEqual(len(cols["s"]), n)
            self.assertTrue(all(0 <= s < len(NODE_STATES) for s in cols["s"]))
        for e in tr["events"]:
            self.assertEqual(set(e), {"t", "kind", "who", "text"})
            self.assertIn(e["kind"], EVENT_KINDS)
            self.assertTrue(0 <= e["t"] <= tr["duration_s"])
        self.assertEqual([e["t"] for e in tr["events"]], sorted(e["t"] for e in tr["events"]))
        for m in tr["messages"]:
            self.assertIn(m["kind"], MESSAGE_KINDS)
            self.assertGreaterEqual(len(m["path"]), 2)
            for hop in m["path"]:
                self.assertIn(hop, agent_ids | node_ids)
        for s in tr["metrics"]["series"]:
            self.assertEqual(len(s["v"]), n)
        for s in tr["metrics"]["summary"]:
            self.assertEqual(set(s), {"label", "value"})
            self.assertIsInstance(s["value"], str)
        self.assertLess(len(dumps(tr).encode("utf-8")), 1_500_000)

    def test_all_scenarios(self):
        for sid in BASE:
            with self.subTest(sid):
                tr = world(sid)[1]
                self.assertEqual(tr["scenario"], sid)
                self.check(tr)

    def test_written_files(self):
        with tempfile.TemporaryDirectory() as d:
            data, out = os.path.join(d, "data"), os.path.join(d, "out")
            self.assertEqual(cli.main(["run", "proximity-share", "--data", data, "--out", out]), 0)
            with open(os.path.join(data, "proximity-share.js"), encoding="utf-8") as f:
                js = f.read()
            self.assertTrue(js.startswith("window.PM_SIM = window.PM_SIM || {order: [], traces: {}};\n"))
            self.assertIn('PM_SIM.traces["proximity-share"] = {', js)
            with open(os.path.join(out, "proximity-share.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["scenario"], "proximity-share")
            with open(os.path.join(data, "index.js"), encoding="utf-8") as f:
                index = f.read()
            self.assertIn('PM_SIM.order = ["proximity-share"];', index)
            self.assertIn('PM_SIM.titles = {"proximity-share": "Proximity share"};', index)


class CoordinationSafety(unittest.TestCase):
    """Monitors over the SIMULATED scenarios (real kernels): exclusion and stop-line discipline."""

    def common(self, w):
        self.assertEqual(w.violations, [])                     # S1, S3, S8, exclusion, stop line, outbox
        for z, n in w.max_in_zone.items():
            self.assertLessEqual(n, 1, "two vehicles in zone %s at once" % z)
        self.assertTrue(w.entries)
        for t, aid, z, valid, may_enter in w.entries:
            self.assertTrue(valid and may_enter, "%s entered zone %s at %d ms without a valid lease" % (aid, z, t))
        for m in w.mobs:
            for cl in m.clients.values():
                self.assertEqual(cl.violations, 0)               # pm_client counts entries without a lease

    def test_crossroads(self):
        w, tr = world("crossroads")
        self.common(w)
        t_off, t_on = (w.unplug_t - w.t0) / 1000.0, (w.restart_t - w.t0) / 1000.0
        grants = [e["t"] for e in tr["events"] if e["kind"] == "grant" and "GRANT lease" in e["text"]]
        evac = [e["t"] for e in tr["events"] if "evacuation GRANT" in e["text"]]
        self.assertTrue(any(t < t_off for t in grants))
        self.assertTrue(any(t > t_on for t in grants))
        self.assertFalse([t for t in grants + evac if t_off <= t < t_on + 9.0], "grant while down or in grace")
        self.assertTrue(evac)                                  # the stranded holder is let out after the restart
        stopped = tr["metrics"]["series"][[s["id"] for s in tr["metrics"]["series"]].index("stopped")]["v"]
        i = int(round((t_off + 1.5) / tr["frames"]["dt"]))
        self.assertGreaterEqual(stopped[i], 7)                 # permission lapsed for (almost) everyone

    def test_warehouse(self):
        w, tr = world("warehouse")
        self.common(w)
        self.assertIsNotNone(w.failed)
        self.assertTrue(w.op_cleared)
        z = str(w.failed.target)
        t0, t_clear = (w.fault_t - w.t0) / 1000.0, None
        for e in tr["events"]:
            if "operator CLEAR accepted" in e["text"]:
                t_clear = e["t"]
        self.assertIsNotNone(t_clear)
        ts, zs = tr["frames"]["t"], tr["frames"]["zones"][z]["s"]
        held = [s for t, s in zip(ts, zs) if t0 <= t < t_clear]
        self.assertTrue(held and Z_FREE not in held, "the failed robot's aisle was freed before the operator CLEAR")
        self.assertTrue([e for e in tr["events"] if e["kind"] == "expire" and "Aisle %s" % z in e["text"]])
        others = [e for e in tr["events"] if e["kind"] == "grant" and t0 < e["t"] < t_clear
                  and "GRANT lease" in e["text"] and "Aisle %s" % z not in e["text"]]
        self.assertTrue(others, "other aisles kept granting")


class Build(unittest.TestCase):
    def test_structures_match(self):
        core.load()   # raises if a mirrored structure's size differs from the C one
        self.assertEqual(core.build_info().get("max_mobiles"), core.MAX_MOBILES)


if __name__ == "__main__":
    unittest.main()
