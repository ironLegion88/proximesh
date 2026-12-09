import json
import math
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from proximesh_dashboard.app import create_app
from proximesh_dashboard.calibrate import Calibrator
from proximesh_dashboard.calibrate import car as carmod
from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.mock import MockSource
from proximesh_dashboard.recorder import Recorder

TAG_Z = 0.3
TRUE = {1: (0.0, 0.0, 1.0, 0.08), 2: (4.0, 0.0, 1.0, -0.05), 3: (2.0, 3.0, 1.2, 0.15)}
CFG = {"frame_id": 1, "tag_z_m": TAG_Z, "block_period_ms": 20,
       "anchors": [{"mac": f"0x{m:04x}", "x": 0.0, "y": 0.0, "z": z} for m, (_, _, z, _) in TRUE.items()]}
POINTS = [{"name": n, "x": x, "y": y} for n, x, y in
          [("P1", 0.5, 0.5), ("P2", 3.5, 0.5), ("P3", 3.5, 2.5), ("P4", 0.5, 2.5), ("P5", 2.0, 1.5)]]


class FakeTag:
    """A Qorvo tag in the stock CLI output format, replaying noisy ranges for the point it is held at."""

    def __init__(self):
        self.pos, self.block, self.rng, self.closed = (0.0, 0.0), 0, random.Random(5), False
        self.in_waiting = 0

    def read(self, n):
        time.sleep(0.025)
        if self.closed:
            return b""
        self.block += 1
        parts = []
        for m, (ax, ay, az, b) in TRUE.items():
            d = math.hypot(math.hypot(self.pos[0] - ax, self.pos[1] - ay), az - TAG_Z) + b + self.rng.gauss(0, 0.02)
            parts.append(f'[mac_address=0x{m:04x}, status="SUCCESS", distance[cm]={int(d * 100)}]')
        txt = (f"SESSION_INFO_NTF: {{session_handle=1, sequence_number={self.block}, block_index={self.block}, "
               f"n_measurements=3\r\r\n\r " + ";\r\r\n\r ".join(parts) + "}\r\r\n\r")
        return txt.encode()

    def close(self):
        self.closed = True


class FakeCar:
    def __init__(self):
        self.written, self.out, self.closed = [], [], False

    def read(self, n):
        time.sleep(0.01)
        if self.out:
            return self.out.pop(0).encode()
        return b""

    def write(self, data):
        self.written.append(data.decode())

    def flush(self):
        pass

    def close(self):
        self.closed = True


def build(d, pin="1234", enabled=True, ports=None):
    tag, car, opened = FakeTag(), FakeCar(), []

    def opener(port, baud, timeout):
        opened.append(port)
        if port.startswith("TAG"):
            return tag
        if port.startswith("CAR"):
            return car
        raise OSError("no such port")

    cal = Calibrator(pin, opener=opener, exclude=["BRIDGE1"], settle_s=0.05, enabled=enabled)
    cal.gate.fail_delay_s = 0
    cal.cfg = json.loads(json.dumps(CFG))
    cal.points = [dict(p) for p in POINTS]
    rec = Recorder(d, "S-cal")
    app = create_app(MockSource(seed=1, speed=1, loop=False), EventFactory("S-cal", "MOCK", "mock"), rec,
                     calibrator=cal)
    return app, rec, cal, tag, car, opened


class Anchor(unittest.TestCase):
    def test_nothing_opens_until_connect_and_connect_needs_pin(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, cal, tag, car, opened = build(d)
            with TestClient(app) as c:
                self.assertEqual(opened, [])
                self.assertEqual(c.get("/calibrate").status_code, 200)
                self.assertFalse(c.get("/api/cal/state").json()["tag"]["connected"])
                self.assertEqual(c.post("/api/cal/tag/connect", json={"port": "TAG1"}).status_code, 403)
                self.assertEqual(c.post("/api/cal/tag/connect", json={"port": "TAG1", "pin": "no"}).status_code, 403)
                self.assertEqual(c.post("/api/cal/tag/connect", json={"port": "BRIDGE1", "pin": "1234"}).status_code, 400)
                self.assertEqual(c.post("/api/cal/tag/connect", json={"port": "NOPE", "pin": "1234"}).status_code, 400)
                self.assertEqual(opened, ["NOPE"])
                self.assertEqual(c.post("/api/cal/car/cmd", json={"cmd": "cal", "pin": "x"}).status_code, 403)
            rec.close()

    def test_off_without_pin_and_in_mock(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, *_ = build(d, pin=None)
            with TestClient(app) as c:
                self.assertEqual(c.post("/api/cal/tag/connect", json={"port": "TAG1"}).status_code, 403)
                self.assertEqual(c.post("/api/cal/save", json={"path": "x.json"}).status_code, 403)
            rec.close()
            app, rec, *_ = build(d, enabled=False)
            with TestClient(app) as c:
                self.assertEqual(c.post("/api/cal/tag/connect", json={"port": "TAG1", "pin": "1234"}).status_code, 503)
            rec.close()

    def test_capture_solve_save_with_a_fake_tag(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, cal, tag, car, opened = build(d)
            with TestClient(app) as c:
                self.assertEqual(c.post("/api/cal/capture", json={"point": "P1"}).status_code, 400)  # not connected
                self.assertEqual(c.post("/api/cal/tag/connect", json={"port": "TAG1", "pin": "1234"}).status_code, 200)
                time.sleep(0.3)
                live = c.get("/api/cal/state").json()["tag"]["ranges"]
                self.assertEqual(set(live), {"0x0001", "0x0002", "0x0003"})
                for p in POINTS:
                    tag.pos = (p["x"], p["y"])
                    time.sleep(0.15)
                    r = c.post("/api/cal/capture", json={"point": p["name"], "secs": 0.5})
                    self.assertEqual(r.status_code, 200, r.text)
                    self.assertEqual(set(r.json()["medians"]), {"0x0001", "0x0002", "0x0003"})
                    self.assertTrue(all(n >= 5 for n in r.json()["counts"].values()))
                s = c.post("/api/cal/solve").json()
                self.assertTrue(s["all_ok"], s)
                for a in s["anchors"]:
                    ax, ay, _, b = TRUE[int(a["mac"], 16)]
                    self.assertAlmostEqual(a["x"], ax, delta=0.12)
                    self.assertAlmostEqual(a["y"], ay, delta=0.12)
                    self.assertAlmostEqual(a["bias"], b, delta=0.08)
                    self.assertTrue(a["rms_ok"] and a["sd_ok"])
                    self.assertEqual(set(a["residuals"]), {p["name"] for p in POINTS})
                self.assertEqual(s["limits"], {"rms_m": 0.15, "sd_m": 0.2})
                out = Path(d) / "ugv.json"
                capf = Path(d) / "cap.json"
                self.assertEqual(c.post("/api/cal/save", json={"path": str(out), "pin": "x"}).status_code, 403)
                self.assertEqual(c.post("/api/cal/save", json={"path": str(Path(d) / "x.txt"), "pin": "1234"}).status_code, 400)
                r = c.post("/api/cal/save", json={"path": str(out), "capture_path": str(capf), "pin": "1234"})
                self.assertEqual(r.status_code, 200, r.text)
                saved = json.loads(out.read_text())
                self.assertIn("calibration", saved)
                self.assertAlmostEqual(saved["anchors"][1]["x"], 4.0, delta=0.12)
                self.assertEqual(c.get("/api/cal/download").json(), saved)
                # the saved capture refits without the tag (same format as calibrate.py --capture)
                cap = json.loads(capf.read_text())
                c.post("/api/cal/tag/disconnect")
                self.assertTrue(tag.closed)
                cal.capture.clear()
                s2 = c.post("/api/cal/refit", json={"capture": cap}).json()
                self.assertTrue(s2["all_ok"])
                self.assertAlmostEqual(s2["anchors"][2]["y"], 3.0, delta=0.12)
            rec.close()

    def test_refit_reuses_the_ros_fit_and_flags_a_bad_point(self):
        from proximesh_ros import calibrate as pcal
        cap = {"points": POINTS, "medians": {}}
        for p in POINTS:
            cap["medians"][p["name"]] = {
                f"0x{m:04x}": math.hypot(math.hypot(p["x"] - ax, p["y"] - ay), az - TAG_Z) + b
                for m, (ax, ay, az, b) in TRUE.items()}
        for m in cap["medians"]["P3"]:
            cap["medians"]["P3"][m] += 0.6
        with tempfile.TemporaryDirectory() as d:
            app, rec, *_ = build(d)
            with TestClient(app) as c:
                s = c.post("/api/cal/refit", json={"capture": cap}).json()
                self.assertFalse(s["all_ok"])
                self.assertTrue(any(not a["rms_ok"] for a in s["anchors"]))
                self.assertEqual(c.post("/api/cal/save", json={"path": str(Path(d) / "o.json"), "pin": "1234"}).status_code, 409)
                self.assertEqual(c.post("/api/cal/refit", json={"capture": {"points": []}}).status_code, 400)
            rec.close()
        self.assertEqual(pcal.MAX_RMS_M, 0.15)

    def test_setup_validation_and_too_few_points(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, *_ = build(d)
            with TestClient(app) as c:
                self.assertEqual(c.post("/api/cal/setup", json={"points": [{"name": "A", "x": 1, "y": 1}] * 2}).status_code, 400)
                self.assertEqual(c.post("/api/cal/setup", json={"config": {"anchors": []}}).status_code, 400)
                self.assertEqual(c.post("/api/cal/solve").status_code, 400)
                ok = c.post("/api/cal/setup", json={"points": [{"name": "A", "x": 1, "y": 1}]})
                self.assertEqual(ok.status_code, 200)
            rec.close()


class Car(unittest.TestCase):
    SOLVED = ("solved 212 samples in 677 ms\nfit OK: x=7.604 m (sd 0.012) y=0.200 m (sd 0.150) bias=0.100 m (sd 0.020) "
              "rms=0.020 m\n  samples used=210 rejected=2 off-route=0, odo_scale=1.0000, iterations=7\n"
              "  geometry: min |dh/ds|=0.45, VALID possible on 100% of the route\n")

    def test_parse(self):
        p = carmod.parse(self.SOLVED + "log: RECORDING, 212 samples over s 0.00..4.20 m\n"
                         "reference (calibrated, NVS): x=7.500 y=0.200 z=0.300 m bias=0.100 m odo_scale=1.0000\n")
        self.assertEqual(p["fit"]["status"], "OK")
        self.assertEqual((p["fit"]["x"], p["fit"]["bias"], p["fit"]["rms"], p["fit"]["used"], p["fit"]["valid_pct"]),
                         (7.604, 0.1, 0.02, 210, 100))
        self.assertEqual(p["log"], {"state": "RECORDING", "samples": 212})
        self.assertEqual(p["reference"]["source"], "calibrated, NVS")
        self.assertIn("fit", carmod.parse("fit SPAN: x=1.000 m (sd 0.100) y=0.000 m (on the lane line, offset not observable) "
                                          "bias=0.000 m (sd 0.1) rms=0.5 m"))

    def test_allow_list(self):
        self.assertEqual(carmod.command_line("cal mark", 5), "cal mark 5")
        self.assertEqual(carmod.command_line("start 0"), "start 0")
        for bad in (("cal clear", None), ("reboot", None), ("cal mark", None), ("cal mark", "x"), ("cal mark", -1),
                    ("cal mark", 1e9), ("start 5", None), ("cal; reboot", None)):
            with self.assertRaises(ValueError, msg=bad):
                carmod.command_line(*bad)

    def test_commands_over_the_car_link(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, cal, tag, car, opened = build(d)
            with TestClient(app) as c:
                self.assertEqual(c.post("/api/cal/car/connect", json={"port": "CAR1", "pin": "1234"}).status_code, 200)
                self.assertEqual(c.post("/api/cal/car/cmd", json={"cmd": "start 0", "pin": "no"}).status_code, 403)
                self.assertEqual(c.post("/api/cal/car/cmd", json={"cmd": "reboot", "pin": "1234"}).status_code, 400)
                for cmd, arg in (("start 0", None), ("cal start", None), ("cal mark", 6.5), ("cal solve", None)):
                    self.assertEqual(c.post("/api/cal/car/cmd", json={"cmd": cmd, "arg": arg, "pin": "1234"}).status_code, 200)
                car.out.append(self.SOLVED.replace("\n", "\r\n"))
                time.sleep(0.2)
                st = c.get("/api/cal/state").json()["car"]
                self.assertEqual(car.written, ["start 0\n", "cal start\n", "cal mark 6.5\n", "cal solve\n"])
                self.assertEqual(st["parsed"]["fit"]["status"], "OK")
                self.assertTrue(any(l["text"].startswith("fit OK") for l in st["lines"]))
                c.post("/api/cal/car/disconnect")
                self.assertTrue(car.closed)
            rec.close()


if __name__ == "__main__":
    unittest.main()
