"""Anchor calibration (calibrate.py) on synthetic captures. Run as test_ugv_uwb.py describes."""
import io
import json
import math
import os
import random
import tempfile
import unittest

from proximesh_ros import calibrate as cal

TAG_Z = 0.3
TRUE = {1: (0.0, 0.0, 1.0, 0.08), 2: (4.0, 0.0, 1.0, -0.05), 3: (2.0, 3.0, 1.2, 0.15), 4: (-1.0, 2.5, 0.9, 0.0)}
POINTS = [{"name": n, "x": x, "y": y} for n, x, y in
          [("P1", 0.5, 0.5), ("P2", 3.5, 0.5), ("P3", 3.5, 2.5), ("P4", 0.5, 2.5), ("P5", 2.0, 1.5), ("P6", 5.0, 3.5)]]
CFG = {"frame_id": 1, "tag_z_m": TAG_Z,
       "anchors": [{"mac": f"0x{m:04x}", "x": 0.0, "y": 0.0, "z": z} for m, (_, _, z, _) in TRUE.items()]}


def true_range(mac, x, y):
    ax, ay, az, b = TRUE[mac]
    return math.sqrt((x - ax) ** 2 + (y - ay) ** 2 + (az - TAG_Z) ** 2) + b


def capture(noise=0.02, seed=3):
    rng = random.Random(seed)
    return {p["name"]: {m: true_range(m, p["x"], p["y"]) + rng.gauss(0, noise) for m in TRUE} for p in POINTS}


class Fit(unittest.TestCase):
    def test_recovers_every_anchor_and_bias(self):
        fits = cal.calibrate(CFG, POINTS, capture())
        self.assertEqual(len(fits), 4)
        for f in fits:
            ax, ay, _, b = TRUE[f.mac]
            self.assertTrue(f.ok, f.reason)
            self.assertAlmostEqual(f.x, ax, delta=0.10)
            self.assertAlmostEqual(f.y, ay, delta=0.10)
            self.assertAlmostEqual(f.bias, b, delta=0.06)
            self.assertLess(f.rms, 0.05)
            self.assertEqual(set(f.residuals), {p["name"] for p in POINTS})

    def test_exact_data_is_exact(self):
        for f in cal.calibrate(CFG, POINTS, capture(noise=0.0)):
            ax, ay, _, b = TRUE[f.mac]
            self.assertAlmostEqual(f.x, ax, delta=0.01)
            self.assertAlmostEqual(f.y, ay, delta=0.01)
            self.assertAlmostEqual(f.bias, b, delta=0.01)

    def test_points_on_a_line_are_refused(self):
        line = [(0.0, 0.0), (1.0, 0.1), (2.0, 0.0), (3.0, 0.1), (4.0, 0.0)]
        with self.assertRaises(ValueError):
            cal.check_points(line)
        with self.assertRaises(ValueError):
            cal.check_points(line[:3])
        cal.check_points([(p["x"], p["y"]) for p in POINTS])

    def test_wrong_point_is_flagged(self):
        cap = capture()
        for m in TRUE:
            cap["P3"][m] += 0.6  # tag was not on P3
        fits = cal.calibrate(CFG, POINTS, cap)
        self.assertFalse(all(f.ok for f in fits))
        self.assertTrue(any("RMS" in f.reason for f in fits))

    def test_anchor_missing_at_points(self):
        cap = capture()
        for name in ("P1", "P2", "P3"):
            del cap[name][4]
        fits = {f.mac: f for f in cal.calibrate(CFG, POINTS, cap)}
        self.assertFalse(fits[4].ok)
        self.assertIn("usable points", fits[4].reason)
        self.assertTrue(all(fits[m].ok for m in (1, 2, 3)))


class Io(unittest.TestCase):
    def test_collect_medians_after_settling(self):
        def block(i, d_cm):
            return (f"SESSION_INFO_NTF: {{session_handle=1, sequence_number={i}, block_index={i}, n_measurements=1"
                    f"\r\r\n\r [mac_address=0x0001, status=\"SUCCESS\", distance[cm]={d_cm}]}}\r\r\n\r")
        t = [0.0]
        # held output (9.99 m, from where the tag was before) drains 20 ms apart, then current blocks every 200 ms
        chunks = [(block(i, 999).encode(), 0.02) for i in range(30)] + \
                 [(block(i, 250 + (i % 3)).encode(), 0.2) for i in range(30, 60)]

        class Tag:
            def reset_input_buffer(self):
                pass

            def read(self, n=1):
                if not chunks:
                    t[0] += 0.05
                    return b""
                data, dt = chunks.pop(0)
                t[0] += dt
                return data

        got = cal.collect(Tag(), secs=4.0, settle_s=0.5, clock=lambda: t[0])
        self.assertNotIn(9990, got[1])  # held output is dropped although it arrives after settle_s
        self.assertEqual(cal.medians(got)[1], 2.51)
        self.assertEqual(len(got[1]), 19)  # blocks at 0.8, 1.0 .. 4.4 s in the [0.5, 4.5) s window
        self.assertEqual(cal.medians({1: [2500] * 4}), {})  # too few ranges at a point

    def test_main_from_capture_writes_config(self):
        cap = capture()
        with tempfile.TemporaryDirectory() as d:
            cfg_p, cap_p, out_p = (os.path.join(d, n) for n in ("cfg.json", "cap.json", "out.json"))
            with open(cfg_p, "w") as f:
                json.dump(CFG, f)
            with open(cap_p, "w") as f:
                json.dump({"points": POINTS,
                           "medians": {k: {f"0x{m:04x}": r for m, r in v.items()} for k, v in cap.items()}}, f)
            import contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cal.main(["--config", cfg_p, "--out", out_p, "--from-capture", cap_p]), 0)
            with open(out_p) as f:
                out = json.load(f)
            from proximesh_ros.ugv_uwb import UwbConfig
            uc = UwbConfig.from_dict(out)
            for m, (ax, ay, az, b) in TRUE.items():
                self.assertAlmostEqual(uc.anchors[m][0], ax, delta=0.10)
                self.assertAlmostEqual(uc.anchors[m][2], az)
                self.assertAlmostEqual(uc.bias_m.get(m, 0.0), b, delta=0.06)
            self.assertIn("0x0003", out["calibration"]["anchors"])
