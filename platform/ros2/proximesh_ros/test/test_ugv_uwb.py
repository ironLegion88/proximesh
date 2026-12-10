"""Tests for the ROS-free part of proximesh_ros. Run without ROS:

    cmake -S platform/ros2/proximesh_ros -B build/pmloc && cmake --build build/pmloc
    cd platform/ros2/proximesh_ros && PM_LOC_LIB=<the built libpmloc> PYTHONPATH=. python -m unittest discover -s test

The core/loc tests are skipped when the library is not available.
"""
import json
import math
import os
import queue
import time
import unittest

from proximesh_ros import pmloc
from proximesh_ros.glyph_link import GlyphLink
from proximesh_ros.pmloc import DEGRADED, LOST, VALID

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))

ANCHORS = {1: (0.0, 0.0, 1.0), 2: (4.0, 0.0, 1.0), 3: (2.0, 3.0, 1.0)}
TAG_Z = 0.3
CONFIG = {"frame_id": 1, "tag_z_m": TAG_Z,
          "anchors": [{"mac": f"0x{m:04x}", "x": x, "y": y, "z": z} for m, (x, y, z) in ANCHORS.items()]}


def lib_available():
    try:
        pmloc.load()
        return True
    except OSError:
        return False


def block_text(index, truth, fail=()):
    """One block of stock Qorvo CLI output for a tag at `truth` (x, y)."""
    lines = [f"SESSION_INFO_NTF: {{session_handle=1, sequence_number={index}, block_index={index}, "
             f"n_measurements={len(ANCHORS)}"]
    for i, (mac, (x, y, z)) in enumerate(sorted(ANCHORS.items())):
        if mac in fail:
            peer = f' [mac_address=0x{mac:04x}, status="Unknown"]'
        else:
            d = math.sqrt((truth[0] - x) ** 2 + (truth[1] - y) ** 2 + (TAG_Z - z) ** 2)
            peer = f' [mac_address=0x{mac:04x}, status="SUCCESS", distance[cm]={round(d * 100)}]'
        lines.append(peer + (";" if i < len(ANCHORS) - 1 else "}"))
    return "\r\r\n\r".join(lines) + "\r\r\n\r"


class FakeClock:
    def __init__(self):
        self.t = 100000

    def __call__(self):
        return self.t


class FakeTag:
    """pyserial-like: returns the scripted text in small chunks."""

    def __init__(self, text, chunk=37):
        self._data = text.encode()
        self._chunk = chunk
        self.in_waiting = 0

    def read(self, n=1):
        out, self._data = self._data[:self._chunk], self._data[self._chunk:]
        return out


class FakeGlyphSerial:
    def __init__(self):
        self.written = []
        self._rx = queue.Queue()

    def write(self, b):
        self.written.append(b)

    def readline(self):
        try:
            return self._rx.get(timeout=0.05)
        except queue.Empty:
            return b""

    def push(self, obj):
        self._rx.put((json.dumps(obj) + "\n").encode())

    def close(self):
        pass

    def messages(self):
        return [json.loads(b) for b in self.written]


class QorvoCopy(unittest.TestCase):
    def test_parser_is_the_host_parser(self):
        host = os.path.join(REPO, "host", "uwb", "qorvo.py")
        if not os.path.isfile(host):
            self.skipTest("not in the repository checkout")
        with open(host, "rb") as a, open(os.path.join(HERE, "..", "proximesh_ros", "qorvo.py"), "rb") as b:
            self.assertEqual(a.read().replace(b"\r\n", b"\n"), b.read().replace(b"\r\n", b"\n"),
                             "proximesh_ros/qorvo.py must be a copy of host/uwb/qorvo.py")


class GlyphLinkRules(unittest.TestCase):
    def test_only_mesh_pos_and_status(self):
        link = GlyphLink(FakeGlyphSerial())
        try:
            for bad in ({"t": "drive", "y": 1}, {"t": "arm"}, {"t": "mesh", "op": "hold"}, {"t": "mesh", "op": "off"},
                        {"t": "cfg", "set": {}}):
                with self.assertRaises(ValueError):
                    link.send(bad)
        finally:
            link.close()

    def test_status_and_refusals_are_read(self):
        ser = FakeGlyphSerial()
        link = GlyphLink(ser)
        try:
            ser.push({"t": "log", "msg": "x"})
            ser.push({"t": "mesh", "op": "pos", "ok": False, "msg": "position too old"})
            ser.push({"t": "mesh", "op": "status", "ok": True, "permit": True, "node": 30})
            deadline = time.time() + 2
            while (link.status is None or link.refused == 0) and time.time() < deadline:
                time.sleep(0.01)
            self.assertEqual(link.status["node"], 30)
            self.assertEqual(link.refused, 1)
            self.assertEqual(list(link.refusals), ["position too old"])
        finally:
            link.close()


@unittest.skipUnless(lib_available(), "core/loc library not built (set PM_LOC_LIB)")
class Pipeline(unittest.TestCase):
    def setUp(self):
        from proximesh_ros.ugv_uwb import UwbConfig
        self.cfg = UwbConfig.from_dict(CONFIG)

    def test_locator_recovers_position(self):
        loc = pmloc.Locator({i: p for i, p in enumerate(ANCHORS.values())}, TAG_Z)
        truth = (1.5, 1.0)
        for i, (x, y, z) in enumerate(ANCHORS.values()):
            d = math.sqrt((truth[0] - x) ** 2 + (truth[1] - y) ** 2 + (TAG_Z - z) ** 2)
            self.assertEqual(loc.ingest(i, True, round(d * 1000), 1000, 1000), 0)
        fix = loc.solve(1000)
        self.assertIn(fix.validity, (VALID, DEGRADED))
        self.assertAlmostEqual(fix.x, truth[0], delta=0.02)
        self.assertAlmostEqual(fix.y, truth[1], delta=0.02)
        self.assertEqual(fix.n_used, 3)

    def test_blocks_in_any_chunking_give_one_estimate_each(self):
        from proximesh_ros.ugv_uwb import UwbPipeline
        clock = FakeClock()
        p = UwbPipeline(self.cfg, clock)
        text = "".join(block_text(i, (1.5, 1.0)) for i in range(1, 4))
        ests = []
        for k in range(0, len(text), 11):
            clock.t += 20
            ests += p.feed(text[k:k + 11])
        self.assertEqual([e.block for e in ests], [2, 3])  # the first block after start is skipped
        self.assertEqual(ests[-1].fix.validity, VALID)
        self.assertAlmostEqual(ests[-1].fix.x, 1.5, delta=0.02)

    def test_backlog_uses_only_the_newest_block(self):
        from proximesh_ros.ugv_uwb import UwbPipeline
        p = UwbPipeline(self.cfg, FakeClock())
        clock = p._clock
        p.feed(block_text(1, (0.5, 0.5)))
        clock.t += 200
        ests = p.feed(block_text(2, (0.5, 0.5)) + block_text(3, (0.5, 0.5)) + block_text(4, (1.5, 1.0)))
        self.assertEqual([e.block for e in ests], [4])
        self.assertEqual(p.backlog_blocks, 3)  # block 1 (first after start), blocks 2 and 3 (completed together)
        self.assertAlmostEqual(ests[0].fix.x, 1.5, delta=0.02)

    def test_held_output_arriving_fast_is_skipped(self):
        from proximesh_ros.ugv_uwb import UwbPipeline
        clock = FakeClock()
        p = UwbPipeline(self.cfg, clock)
        got = []
        for i in range(1, 6):  # drained backlog: 30 ms apart
            clock.t += 30
            got += p.feed(block_text(i, (0.5, 0.5)))
        for i in range(6, 8):  # live: 200 ms apart
            clock.t += 200
            got += p.feed(block_text(i, (1.5, 1.0)))
        self.assertEqual([e.block for e in got], [6, 7])
        self.assertEqual(p.backlog_blocks, 5)

    def test_bridge_sends_pos_and_polls_status(self):
        from proximesh_ros.ugv_uwb import UgvUwbBridge
        clock = FakeClock()
        text = "".join(block_text(i, (1.5, 1.0)) for i in range(1, 6))
        ser = FakeGlyphSerial()
        link = GlyphLink(ser)
        try:
            bridge = UgvUwbBridge(self.cfg, FakeTag(text), link, status_period_s=0.5, clock=clock)
            for _ in range(200):
                clock.t += 40  # about 280 ms per block: live output
                bridge.step()
        finally:
            link.close()
        msgs = ser.messages()
        self.assertTrue(all(m["t"] == "mesh" and m["op"] in ("pos", "status") for m in msgs))
        pos = [m for m in msgs if m["op"] == "pos"]
        self.assertEqual(len(pos), 4)  # five blocks, the first after start skipped
        last = pos[-1]
        self.assertEqual((last["st"], last["f"], last["n"], last["rb"]), (VALID, 1, 3, 0b111))
        self.assertAlmostEqual(last["x"], 1500, delta=20)
        self.assertAlmostEqual(last["y"], 1000, delta=20)
        self.assertLessEqual(last["age"], 20)
        self.assertGreater(last["cxx"], 0)
        self.assertGreaterEqual(sum(1 for m in msgs if m["op"] == "status"), 3)

    def test_no_ranges_is_sent_as_lost(self):
        from proximesh_ros.ugv_uwb import UgvUwbBridge
        clock = FakeClock()
        ser = FakeGlyphSerial()
        link = GlyphLink(ser)
        try:
            text = block_text(1, (1.5, 1.0), fail=(1, 2, 3)) + block_text(2, (1.5, 1.0), fail=(1, 2, 3))
            bridge = UgvUwbBridge(self.cfg, FakeTag(text), link, status_period_s=0, clock=clock)
            for _ in range(50):
                clock.t += 40
                bridge.step()
        finally:
            link.close()
        pos = [m for m in ser.messages() if m["op"] == "pos"]
        self.assertEqual(len(pos), 1)
        self.assertEqual((pos[0]["st"], pos[0]["x"], pos[0]["y"], pos[0]["n"]), (LOST, 0, 0, 0))

    def test_unknown_responder_is_counted_not_used(self):
        from proximesh_ros.ugv_uwb import UwbConfig, UwbPipeline
        cfg = UwbConfig.from_dict({**CONFIG, "anchors": CONFIG["anchors"][:2] + [
            {"mac": "0x0009", "x": 2.0, "y": 3.0, "z": 1.0}]})
        clock = FakeClock()
        p = UwbPipeline(cfg, clock)
        p.feed(block_text(1, (1.5, 1.0)))
        clock.t += 200
        ests = p.feed(block_text(2, (1.5, 1.0)))
        self.assertEqual(p.unknown_peers, 1)  # block 2 only: block 1 was skipped before ingest
        self.assertLessEqual(ests[0].fix.n_used, 2)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(lib_available(), "core/loc library not built (set PM_LOC_LIB)")
class BiasInPipeline(unittest.TestCase):
    def test_bias_is_subtracted_before_solving(self):
        from proximesh_ros.ugv_uwb import UwbConfig, UwbPipeline
        anchors = {1: (0.0, 0.0, 1.0), 2: (4.0, 0.0, 1.0), 3: (2.0, 3.0, 1.0)}
        bias = {1: 0.20, 2: -0.10, 3: 0.15}
        cfg = UwbConfig.from_dict({"frame_id": 1, "tag_z_m": TAG_Z, "anchors": [
            {"mac": m, "x": x, "y": y, "z": z, "bias": bias[m]} for m, (x, y, z) in anchors.items()]})
        self.assertEqual(cfg.bias_m, bias)
        truth = (1.5, 1.0)
        t = [100000]
        pipe = UwbPipeline(cfg, clock=lambda: t[0])

        def block(i):
            lines = [f"SESSION_INFO_NTF: {{session_handle=1, sequence_number={i}, block_index={i}, n_measurements=3"]
            for k, (m, (x, y, z)) in enumerate(sorted(anchors.items())):
                d = math.sqrt((truth[0] - x) ** 2 + (truth[1] - y) ** 2 + (TAG_Z - z) ** 2) + bias[m]
                lines.append(f' [mac_address=0x{m:04x}, status="SUCCESS", distance[cm]={round(d * 100)}]'
                             + (";" if k < 2 else "}"))
            return "\r\r\n\r".join(lines) + "\r\r\n\r"

        est = []
        for i in range(4):
            t[0] += 200
            est += pipe.feed(block(i))
        fix = est[-1].fix
        self.assertAlmostEqual(fix.x, truth[0], delta=0.03)
        self.assertAlmostEqual(fix.y, truth[1], delta=0.03)

    def test_bias_out_of_range_is_refused(self):
        from proximesh_ros.ugv_uwb import UwbConfig
        with self.assertRaises(ValueError):
            UwbConfig.from_dict({"anchors": [{"mac": 1, "x": 0, "y": 0, "z": 1, "bias": 1.5},
                                             {"mac": 2, "x": 1, "y": 0, "z": 1}, {"mac": 3, "x": 0, "y": 1, "z": 1}]})


def noisy_block(index, truth, rng, sigma=0.10, bias=None):
    """One block of CLI output for a tag at `truth`, each range with Gaussian noise (and an optional extra error)."""
    bias = bias or {}
    lines = [f"SESSION_INFO_NTF: {{session_handle=1, sequence_number={index}, block_index={index}, "
             f"n_measurements={len(ANCHORS)}"]
    for i, (mac, (x, y, z)) in enumerate(sorted(ANCHORS.items())):
        d = math.sqrt((truth[0] - x) ** 2 + (truth[1] - y) ** 2 + (TAG_Z - z) ** 2) + rng.gauss(0, sigma)
        d += bias.get(mac, 0.0)
        lines.append(f' [mac_address=0x{mac:04x}, status="SUCCESS", distance[cm]={round(d * 100)}]'
                     + (";" if i < len(ANCHORS) - 1 else "}"))
    return "\r\r\n\r".join(lines) + "\r\r\n\r"


class FilterConfigInUwbConfig(unittest.TestCase):
    def test_filter_is_on_by_default(self):
        from proximesh_ros.ugv_uwb import UwbConfig
        cfg = UwbConfig.from_dict(CONFIG)
        self.assertTrue(cfg.filter.enable)
        self.assertEqual((cfg.filter.process_noise, cfg.filter.gate, cfg.filter.max_gap_s), (0.8, 3.5, 2.0))

    def test_filter_block_is_read_and_checked(self):
        from proximesh_ros.ugv_uwb import UwbConfig
        cfg = UwbConfig.from_dict({**CONFIG, "filter": {"enable": False, "process_noise": 0.8, "gate": 3.0,
                                                        "max_gap_s": 1.5}})
        self.assertEqual((cfg.filter.enable, cfg.filter.process_noise, cfg.filter.gate, cfg.filter.max_gap_s),
                         (False, 0.8, 3.0, 1.5))
        with self.assertRaises(ValueError):
            UwbConfig.from_dict({**CONFIG, "filter": {"gate": 0.1}})

    def test_block_period_range(self):
        from proximesh_ros.ugv_uwb import UwbConfig
        for ok in (100, 200, 1000):
            self.assertEqual(UwbConfig.from_dict({**CONFIG, "block_period_ms": ok}).block_period_ms, ok)
        for bad in (0, 50, 99, 1001, 5000):
            with self.assertRaises(ValueError, msg=bad):
                UwbConfig.from_dict({**CONFIG, "block_period_ms": bad})
        self.assertEqual(UwbConfig.from_dict(CONFIG).block_period_ms, 200)


@unittest.skipUnless(lib_available(), "core/loc library not built (set PM_LOC_LIB)")
class FilterInPipeline(unittest.TestCase):
    def run_track(self, filter_cfg, seed=1, period=200, n=60, outlier_every=0, outlier_m=0.0):
        """Tag driven at 0.8 m/s from x = 0.6 m to 3.4 m inside the anchors, standing 3 s, and back (starts and
        stops are instantaneous), through noisy ranges; returns the estimates and the truth by block."""
        import random
        from proximesh_ros.ugv_uwb import UwbConfig, UwbPipeline
        cfg = UwbConfig.from_dict({**CONFIG, "block_period_ms": period, "filter": filter_cfg})
        clock = FakeClock()
        pipe = UwbPipeline(cfg, clock)
        rng = random.Random(seed)
        ests, truth = [], {}
        for i in range(1, n + 1):
            t = i * period / 1000.0
            x = 0.6 + 0.8 * t if t < 3.5 else 3.4 if t < 6.5 else max(0.6, 3.4 - 0.8 * (t - 6.5))
            pos = (x, 1.2)
            truth[i] = pos
            bias = {1: outlier_m, 2: -outlier_m} if outlier_every and i % outlier_every == 0 else None
            clock.t += period
            ests += pipe.feed(noisy_block(i, pos, rng, bias=bias))
        return ests, truth

    @staticmethod
    def rms(ests, truth, raw):
        se = 0.0
        for e in ests:
            f = e.raw if raw else e.fix
            tx, ty = truth[e.block]
            se += (f.x - tx) ** 2 + (f.y - ty) ** 2
        return math.sqrt(se / len(ests))

    def test_filtered_track_is_closer_to_the_truth_than_raw(self):
        raw = filt = 0.0
        for seed in range(10):
            ests, truth = self.run_track({}, seed=seed)
            self.assertTrue(all(e.filter_state in ("init", "ok", "gated") for e in ests))
            raw += self.rms(ests[3:], truth, raw=True)
            filt += self.rms(ests[3:], truth, raw=False)
        print(f"\npipeline, 200 ms, noisy ranges: raw RMS {raw / 10:.3f} m, filtered {filt / 10:.3f} m")
        self.assertLess(filt, 0.9 * raw)

    def test_100_ms_blocks_are_filtered_too(self):
        raw = filt = 0.0
        for seed in range(10):
            ests, truth = self.run_track({}, seed=seed, period=100, n=120)
            raw += self.rms(ests[6:], truth, raw=True)
            filt += self.rms(ests[6:], truth, raw=False)
        print(f"pipeline, 100 ms, noisy ranges: raw RMS {raw / 10:.3f} m, filtered {filt / 10:.3f} m")
        self.assertLess(filt, 0.9 * raw)

    def test_raw_fix_is_kept_and_differs_from_the_published_one(self):
        ests, _ = self.run_track({})
        e = ests[-1]
        self.assertIsNotNone(e.raw)
        self.assertNotEqual((e.raw.x, e.raw.y), (e.fix.x, e.fix.y))
        self.assertEqual((e.raw.n_used, e.raw.hdop, e.raw.rms_m), (e.fix.n_used, e.fix.hdop, e.fix.rms_m))
        self.assertTrue(0.0 < e.fix.pxx < 1.0 and 0.0 < e.fix.pyy < 1.0)  # the filter's own covariance, m^2

    def test_filter_off_publishes_the_raw_fix(self):
        ests, _ = self.run_track({"enable": False})
        for e in ests:
            self.assertEqual(e.filter_state, "off")
            self.assertEqual(e.fix, e.raw)
            self.assertEqual((e.vx, e.vy), (0.0, 0.0))

    def test_two_bad_ranges_are_refused_and_published_as_degraded_prediction(self):
        ests, truth = self.run_track({}, outlier_every=7, outlier_m=0.5, n=60)
        gated = [e for e in ests if e.filter_state == "gated"]
        self.assertGreaterEqual(len(gated), 3)
        err_pub = err_raw = 0.0
        for e in gated:
            self.assertLessEqual(e.fix.validity, DEGRADED)
            tx, ty = truth[e.block]
            err_pub += math.hypot(e.fix.x - tx, e.fix.y - ty)
            err_raw += math.hypot(e.raw.x - tx, e.raw.y - ty)
        self.assertLess(err_pub, 0.6 * err_raw)  # the prediction is published, not the bad fix

    def test_lost_stays_lost(self):
        from proximesh_ros.ugv_uwb import UwbPipeline, pos_fields, UwbConfig
        clock = FakeClock()
        pipe = UwbPipeline(UwbConfig.from_dict(CONFIG), clock)
        import random
        rng = random.Random(3)
        got = []
        for i in range(1, 12):
            clock.t += 200
            text = noisy_block(i, (1.5, 1.0), rng) if i < 8 else block_text(i, (1.5, 1.0), fail=(1, 2, 3))
            got += pipe.feed(text)
        self.assertEqual(got[-1].fix.validity, LOST)
        self.assertEqual(got[-1].filter_state, "lost")
        f = pos_fields(got[-1], clock.t, 1)
        self.assertEqual((f["state"], f["x_mm"], f["y_mm"], f["cxx"]), (LOST, 0, 0, 0))

    def test_pos_carries_the_filtered_position_and_covariance(self):
        from proximesh_ros.ugv_uwb import pos_fields
        ests, _ = self.run_track({})
        e = ests[-1]
        f = pos_fields(e, e.t_solve_ms, 1)
        self.assertEqual((f["x_mm"], f["y_mm"]), (round(e.fix.x * 1000), round(e.fix.y * 1000)))
        self.assertEqual(f["cxx"], round(e.fix.pxx * 1e6))
        self.assertNotEqual(f["x_mm"], round(e.raw.x * 1000))

    def test_covariance_fits_the_relay_int32_range(self):
        from dataclasses import replace
        from proximesh_ros.ugv_uwb import pos_fields
        ests, _ = self.run_track({})
        e = ests[-1]
        huge = replace(e, fix=replace(e.fix, pxx=1e6, pyy=1e6, pxy=-1e6))
        f = pos_fields(huge, e.t_solve_ms, 1)
        self.assertEqual((f["cxx"], f["cyy"], f["cxy"]), (0x7FFFFFFF, 0x7FFFFFFF, -0x7FFFFFFF - 1 + 0))
