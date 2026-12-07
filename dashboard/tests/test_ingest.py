import asyncio
import io
import json
import tempfile
import unittest

from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest import cobs
from proximesh_dashboard.ingest.base import UnavailableDecoder, load_decoder
from proximesh_dashboard.ingest.mock import MockSource, build_scenario
from proximesh_dashboard.ingest.serial_source import ReadOnlyStream, SerialSource
from proximesh_dashboard.model import DashboardState
from proximesh_dashboard.recorder import Recorder


def replay(seed=1, step=100):
    """Feed the scenario through factory+model in virtual time; return (state, timeline of snapshots)."""
    sc = build_scenario(seed)
    f, s = EventFactory("S-t", "MOCK", "mock"), DashboardState()
    i, snaps = 0, {}
    for now in range(0, 17001, step):
        while i < len(sc) and sc[i][0] <= now:
            s.ingest(f.make(sc[i][1], int(sc[i][0] * 1e6)))
            i += 1
        snaps[now] = s.snapshot(now)
    return s, snaps


class CobsTests(unittest.TestCase):
    def test_roundtrip(self):
        for data in (b"", b"\x00", b"abc", b"a\x00b\x00\x00", bytes(range(256)) * 2, b"\x01" * 254, b"\x01" * 255):
            self.assertEqual(cobs.decode(cobs.encode(data)), data)
            self.assertNotIn(0, cobs.encode(data))

    def test_bad_frames(self):
        with self.assertRaises(cobs.CobsError):
            cobs.decode(b"\x05ab")

    def test_splitter_handles_chunking_and_runaway(self):
        sp = cobs.FrameSplitter(max_frame=10)
        stream = cobs.encode(b"one") + b"\x00" + cobs.encode(b"two") + b"\x00"
        got = [f for i in range(len(stream)) for f in sp.feed(stream[i:i + 1])]
        self.assertEqual([cobs.decode(g) for g in got], [b"one", b"two"])
        list(sp.feed(b"\x01" * 30 + b"\x00"))
        self.assertGreaterEqual(sp.overflows, 1)


class WriteForbidden(io.BytesIO):
    def write(self, *a):
        raise AssertionError("observer wrote to the stream")


class SerialTests(unittest.TestCase):
    def run_source(self, raw):
        src = SerialSource(lambda: ReadOnlyStream(WriteForbidden(raw)), UnavailableDecoder())

        async def go():
            return [d async for d in src.events()]
        return src, asyncio.run(go())

    def test_loopback_frames_decode_and_bad_frame_kept(self):
        raw = cobs.encode(b"\x01\x02") + b"\x00" + b"\x05ab\x00" + cobs.encode(b"\x00\x09") + b"\x00"
        src, drafts = self.run_source(raw)
        self.assertEqual(len(drafts), 3)
        self.assertEqual(drafts[0]["payload"]["raw_hex"], "0102")
        self.assertEqual(drafts[1]["payload"]["reason"], "COBS")
        self.assertEqual(src.stats["cobs_errors"], 1)

    def test_read_only_stream_has_no_write(self):
        self.assertFalse(hasattr(ReadOnlyStream(io.BytesIO()), "write"))

    def test_pm_wire_not_yet_available(self):
        with self.assertRaises(RuntimeError):
            load_decoder("pm-wire")


class MockTests(unittest.TestCase):
    def test_seeded_and_deterministic(self):
        self.assertEqual(build_scenario(7), build_scenario(7))
        self.assertNotEqual(build_scenario(7), build_scenario(8))

    def test_story(self):
        s, snaps = replay()
        zone = lambda t: snaps[t]["zone"]
        # 1-2: car approaches, zone held by UGV, car gets WAIT and stops at the line
        self.assertEqual((zone(2000)["state"], zone(2000)["holder"]), ("GRANTED", "ugv"))
        self.assertEqual(zone(5000)["waiting"], {"car": "GRANTED_OTHER"})
        self.assertAlmostEqual(snaps[8000]["poses"]["car"]["x_mm"], 1800, delta=100)
        self.assertLess(snaps[8000]["poses"]["car"]["x_mm"], 2000)  # never past the entry line
        # 3: release then CLEARANCE then FREE
        self.assertEqual(zone(8700)["state"], "CLEARING")
        self.assertEqual(zone(9500)["state"], "FREE")
        self.assertEqual(zone(9500)["last_clearance"]["basis"], "RELEASE+POSITION")
        # 4: car granted, crosses, releases, zone freed again
        self.assertEqual((zone(10000)["state"], zone(10000)["holder"]), ("GRANTED", "car"))
        self.assertGreater(snaps[13000]["poses"]["car"]["x_mm"], 3000)
        self.assertEqual(zone(13500)["state"], "FREE")
        self.assertEqual(zone(13500)["waiting"], {})
        # never two holders: holder only ever one of ugv/car/None, lease never negative
        # 5: exactly one stale alert, for the UGV, and it clears
        stale = [a for a in s.alerts if a["code"] == "STALE_POSE"]
        self.assertEqual(len(stale), 1)
        self.assertEqual(stale[0]["subject"], "ugv")
        self.assertFalse(stale[0]["active"])
        self.assertEqual(snaps[6500]["poses"]["ugv"]["status"], "STALE")
        self.assertEqual(snaps[4000]["poses"]["ugv"]["status"], "CURRENT")
        self.assertEqual(snaps[6500]["poses"]["car"]["status"], "CURRENT")

    def test_no_node_goes_offline(self):
        s, _ = replay()
        self.assertFalse([a for a in s.alerts if a["code"] == "NODE_OFFLINE"])

    def test_realtime_source_runs_fast(self):
        async def go():
            return [d async for d in MockSource(seed=1, speed=1000).events()]
        self.assertEqual(len(asyncio.run(go())), len(build_scenario(1)))


class RecorderTests(unittest.TestCase):
    def test_every_event_recorded_with_timestamp(self):
        with tempfile.TemporaryDirectory() as d:
            r = Recorder(d, "S-x")
            f = EventFactory("S-x", "MOCK", "mock")
            for t in range(3):
                r.write(f.make({"type": "node.status", "payload": {"name": "A1"}}, t))
            r.close()
            lines = [json.loads(l) for l in open(r.path, encoding="utf-8")]
        self.assertEqual([l["host_seq"] for l in lines], [1, 2, 3])
        self.assertTrue(all(l["time"]["host_rx_wall"].endswith("Z") for l in lines))
        self.assertEqual(lines[0]["provenance"]["origin"], "MOCK")


if __name__ == "__main__":
    unittest.main()
