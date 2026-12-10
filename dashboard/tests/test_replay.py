import json
import tempfile
import threading
import time
import unittest
from unittest import mock
from pathlib import Path

from fastapi.testclient import TestClient

from proximesh_dashboard.app import create_app
from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.mock import MockSource
from proximesh_dashboard.recorder import Recorder
from proximesh_dashboard import app as app_module
from proximesh_dashboard.replay import SAMPLE_NAME, SAMPLES, Catalog, ReplaySession, has_events, load_events


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def write_run(path: Path, origin="LIVE_HARDWARE", n=12, run_id="R-test"):
    f = EventFactory("S-" + run_id, origin, "test")
    with open(path, "w", encoding="utf-8") as out:
        for i in range(n):
            ev = f.make({"type": "pose.est", "source": {"node_id": 4},
                         "payload": {"mobile": "ugv", "mode": "MULTILAT_2D", "x_mm": 1000 + i, "y_mm": 500, "sigma_mm": 50}},
                        int(i * 500 * 1e6))
            ev["run_id"] = run_id
            out.write(json.dumps(ev) + "\n")


class SampleTests(unittest.TestCase):
    def test_bundled_sample_is_all_mock(self):
        events = load_events(SAMPLES / SAMPLE_NAME)
        self.assertGreater(len(events), 100)
        self.assertEqual({e["provenance"]["origin"] for e in events}, {"MOCK"})


class SessionTests(unittest.TestCase):
    def test_replays_at_1x_and_loops(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "events-x.jsonl"
            write_run(p)
            clk = FakeClock()
            s = ReplaySession(p, clock=clk)
            first = s.snapshot()
            self.assertEqual(first["mode"], "replay")
            self.assertEqual(first["provenance"]["replay"]["run_id"], "R-test")
            self.assertEqual(first["provenance"]["origin"], "LIVE_HARDWARE")
            self.assertEqual(first["poses"]["ugv"]["x_mm"], 1000)
            clk.t += 2.0                      # 2 s later: events at 0..2000 ms have played
            self.assertEqual(s.snapshot()["poses"]["ugv"]["x_mm"], 1004)
            clk.t += s.duration_ms / 1000     # one full cycle later: restarted from the beginning
            snap = s.snapshot()
            self.assertEqual(snap["replay"]["cycle"], 1)
            self.assertEqual(snap["poses"]["ugv"]["x_mm"], 1004)

    def test_no_loop_holds_at_end(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.jsonl"
            write_run(p)
            clk = FakeClock()
            s = ReplaySession(p, loop=False, clock=clk)
            clk.t += 1000
            self.assertEqual(s.snapshot()["poses"]["ugv"]["x_mm"], 1011)


class CatalogTests(unittest.TestCase):
    def test_default_is_newest_closed_recording_else_sample(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(Catalog(d).default().name, SAMPLE_NAME)
            write_run(d / "old.jsonl")
            time.sleep(0.02)
            write_run(d / "new.jsonl")
            time.sleep(0.02)
            write_run(d / "live.jsonl")
            self.assertEqual(Catalog(d, active=d / "live.jsonl").default().name, "new.jsonl")

    def test_default_reads_only_the_start_of_the_newest_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            write_run(d / "big.jsonl", n=12)
            with open(d / "big.jsonl", "a", encoding="utf-8") as f:
                f.write(("not json" + chr(10)) * 3)
            with mock.patch("proximesh_dashboard.replay.load_events", side_effect=AssertionError("parsed it all")):
                self.assertEqual(Catalog(d).default().name, "big.jsonl")
            self.assertTrue(has_events(d / "big.jsonl", 10))
            self.assertFalse(has_events(d / "big.jsonl", 13))

    def test_default_skips_a_file_with_too_few_events(self):
        with tempfile.TemporaryDirectory() as d:
            write_run(Path(d) / "short.jsonl", n=3)
            self.assertEqual(Catalog(d).default().name, SAMPLE_NAME)

    def test_resolve_rejects_paths(self):
        with tempfile.TemporaryDirectory() as d:
            write_run(Path(d) / "a.jsonl")
            c = Catalog(d)
            self.assertIsNotNone(c.resolve("a.jsonl"))
            for bad in ("../a.jsonl", "..\a.jsonl", "missing.jsonl", "/etc/passwd", ""):
                self.assertIsNone(c.resolve(bad))


class AppReplayTests(unittest.TestCase):
    def make(self, d):
        rec = Recorder(d, "S-live")
        return create_app(MockSource(seed=1, speed=500, loop=False), EventFactory("S-live", "MOCK", "mock"),
                          rec, banner="MOCK DATA - interface test only", record_dir=d), rec

    def test_replay_client_is_separate_from_live_client(self):
        with tempfile.TemporaryDirectory() as d:
            write_run(Path(d) / "run.jsonl", run_id="R-hw")
            app, rec = self.make(d)
            with TestClient(app) as c:
                lst = c.get("/api/recordings").json()
                self.assertEqual(lst["default"], "run.jsonl")
                self.assertTrue(any(f["live"] for f in lst["files"]))
                time.sleep(0.4)
                with c.websocket_connect("/ws?mode=replay&rec=run.jsonl") as r, c.websocket_connect("/ws") as live:
                    rs, ls = r.receive_json(), live.receive_json()
                self.assertEqual(rs["mode"], "replay")
                self.assertEqual(rs["provenance"]["replay"]["run_id"], "R-hw")
                self.assertNotIn("mode", ls)
                self.assertEqual(ls["provenance"]["origin"], "MOCK")
                self.assertIn("car", ls["poses"])          # live ingest kept running
            rec.close()

    def test_snapshot_endpoint_answers_while_a_slow_replay_loads(self):
        slow = threading.Event()

        class SlowSession(ReplaySession):
            def __init__(self, *a, **kw):
                slow.set()
                time.sleep(1.5)          # stands in for parsing a recording of hundreds of MB
                super().__init__(*a, **kw)

        with tempfile.TemporaryDirectory() as d:
            write_run(Path(d) / "run.jsonl")
            app, rec = self.make(d)
            with mock.patch.object(app_module, "ReplaySession", SlowSession), TestClient(app) as c:
                got = {}

                def open_replay():
                    with c.websocket_connect("/ws?mode=replay&rec=run.jsonl") as r:
                        got["snap"] = r.receive_json()

                t = threading.Thread(target=open_replay)
                t.start()
                self.assertTrue(slow.wait(5))
                started = time.monotonic()
                self.assertEqual(c.get("/api/snapshot").status_code, 200)
                self.assertLess(time.monotonic() - started, 0.5)
                self.assertTrue(t.is_alive())        # the replay is still loading
                t.join(10)
                self.assertEqual(got["snap"]["mode"], "replay")
            rec.close()

    def test_default_replay_falls_back_to_sample_and_bad_name_reports(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec = self.make(d)
            with TestClient(app) as c:
                with c.websocket_connect("/ws?mode=replay") as r:
                    s = r.receive_json()
                self.assertEqual(s["replay"]["file"], SAMPLE_NAME)
                self.assertEqual(s["provenance"]["origin"], "MOCK")
                with c.websocket_connect("/ws?mode=replay&rec=../x.jsonl") as r:
                    self.assertIn("replay_error", r.receive_json())
            rec.close()


class StaticMountTests(unittest.TestCase):
    def test_style_files_and_assets_are_served(self):
        with tempfile.TemporaryDirectory() as d:
            rec = Recorder(d, "S-s")
            app = create_app(MockSource(seed=1, speed=500), EventFactory("S-s", "MOCK", "mock"), rec)
            with TestClient(app) as c:
                for url, needle in (("/tokens.css", "--maroon"), ("/fonts.css", "Londrina"),
                                    ("/assets/fonts/README.md", ""), ("/static/dashboard.css", "")):
                    r = c.get(url)
                    self.assertEqual(r.status_code, 200, url)
                    self.assertIn(needle, r.text, url)
                self.assertTrue(c.get("/tokens.css").headers["content-type"].startswith("text/css"))
                self.assertEqual(c.get("/assets/%2e%2e/tokens.css").status_code, 404)
            rec.close()


if __name__ == "__main__":
    unittest.main()
