import asyncio
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from proximesh_dashboard.app import create_app
from proximesh_dashboard.commands import CommandService, host_cmd_frame, validate
from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest import cobs
from proximesh_dashboard.ingest.mock import MockSource
from proximesh_dashboard.recorder import Recorder

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "protocol" / "python"))
import pm_wire  # noqa: E402


class QuietSource:
    """Yields queued drafts, then waits."""

    def __init__(self):
        self.q = None
        self.pending = []

    async def events(self):
        while True:
            while self.pending:
                yield self.pending.pop(0)
            await asyncio.sleep(0.01)


def make(d, pin="1234", writer="fake", source=None):
    sent = []
    svc = CommandService(sent.append if writer == "fake" else writer, pin, fail_delay_s=0)
    rec = Recorder(d, "S-cmd")
    app = create_app(source or QuietSource(), EventFactory("S-cmd", "LIVE_HARDWARE", "pm-wire"), rec, commands=svc)
    return app, rec, sent, svc


def post(c, cmd, args=None, pin="1234"):
    return c.post("/api/cmd", json={"cmd": cmd, "args": args or {}, "pin": pin})


class Framing(unittest.TestCase):
    def test_frame_decodes_as_host_cmd(self):
        wire = host_cmd_frame("ping 12")
        self.assertEqual(wire[-1], 0)
        self.assertNotIn(0, wire[:-1])
        link, flags, payload = pm_wire.serial_decode(wire[:-1])
        self.assertEqual((link, flags, payload), (pm_wire.LINK_HOST_CMD, 0, b"ping 12"))

    def test_matches_the_shared_vector_encoder(self):
        for text in ("status", "flood 16", "neighbors"):
            self.assertEqual(host_cmd_frame(text), pm_wire.serial_encode(pm_wire.LINK_HOST_CMD, 0, text.encode()))

    def test_splitter_sees_one_frame(self):
        frames = list(cobs.FrameSplitter().feed(host_cmd_frame("neighbors")))
        self.assertEqual(len(frames), 1)


class Validation(unittest.TestCase):
    def test_allowed(self):
        self.assertEqual(validate("ping", {"node": 12}), "ping 12")
        self.assertEqual(validate("ping", {"node": "239"}), "ping 239")
        self.assertEqual(validate("flood", {}), "flood")
        self.assertEqual(validate("flood", {"hops": 3}), "flood 3")
        self.assertEqual(validate("neighbors", None), "neighbors")
        self.assertEqual(validate("status", {}), "status")

    def test_refused(self):
        bad = [("reboot", {}), ("set", {"k": 1}), ("tx", {}), ("grant", {}), ("run_enable", {}), (None, {}),
               ("ping", {}), ("ping", {"node": 0}), ("ping", {"node": 240}), ("ping", {"node": 1.5}),
               ("ping", {"node": True}), ("ping", {"node": "1; reboot"}), ("ping", {"node": "1 2"}),
               ("ping", {"node": 1, "x": 2}), ("flood", {"hops": 17}), ("status", {"x": 1}), ("ping", [1])]
        for cmd, args in bad:
            with self.assertRaises(ValueError, msg=(cmd, args)):
                validate(cmd, args)


class Api(unittest.TestCase):
    def test_listing(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, _, _ = make(d)
            with TestClient(app) as c:
                j = c.get("/api/commands").json()
            rec.close()
        self.assertTrue(j["enabled"])
        self.assertEqual([x["id"] for x in j["commands"]], ["ping", "flood", "neighbors", "status"])
        self.assertEqual(j["commands"][0]["args"][0], {"name": "node", "type": "int", "min": 1, "max": 239})

    def test_off_without_pin(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, sent, _ = make(d, pin=None)
            with TestClient(app) as c:
                self.assertFalse(c.get("/api/commands").json()["enabled"])
                self.assertEqual(post(c, "status", pin="").status_code, 403)
                self.assertEqual(post(c, "status", pin=None).status_code, 403)
            rec.close()
        self.assertEqual(sent, [])

    def test_send_pin_and_allow_list(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, sent, _ = make(d)
            with TestClient(app) as c:
                r = post(c, "ping", {"node": 12})
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json(), {"ok": True, "id": "cmd-000001", "sent": "ping 12"})
                self.assertEqual(post(c, "ping", {"node": 12}, pin="0000").status_code, 403)
                self.assertEqual(post(c, "ping", {"node": 12}, pin=None).status_code, 403)
                self.assertEqual(post(c, "reboot").status_code, 400)
                self.assertEqual(post(c, "ping", {"node": 999}).status_code, 400)
                self.assertEqual(post(c, "flood", {"hops": 4}).json()["sent"], "flood 4")
                self.assertEqual(c.post("/api/cmd", json={"cmd": "status", "pin": 1234}).status_code, 200)
            rec.close()
        self.assertEqual([pm_wire.serial_decode(w[:-1])[2] for w in sent], [b"ping 12", b"flood 4", b"status"])

    def test_wrong_pin_never_writes_and_unknown_is_checked_after_pin(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, sent, _ = make(d)
            with TestClient(app) as c:
                self.assertEqual(post(c, "reboot", pin="x").status_code, 403)   # PIN first: no allow-list probing
            rec.close()
        self.assertEqual(sent, [])

    def test_503_without_bridge(self):
        with tempfile.TemporaryDirectory() as d:
            rec = Recorder(d, "S-m")
            app = create_app(MockSource(seed=1, speed=1, loop=False), EventFactory("S-m", "MOCK", "mock"), rec)
            with TestClient(app) as c:
                self.assertEqual(post(c, "status").status_code, 503)
                self.assertFalse(c.get("/api/commands").json()["enabled"])
                self.assertEqual(c.get("/api/snapshot").json()["commands"], [])
            rec.close()

    def test_503_when_port_write_fails(self):
        def boom(_):
            raise OSError("unplugged")
        with tempfile.TemporaryDirectory() as d:
            app, rec, _, _ = make(d, writer=boom)
            with TestClient(app) as c:
                self.assertEqual(post(c, "status").status_code, 503)
                self.assertEqual(c.get("/api/snapshot").json()["commands"], [])
            rec.close()

    def test_logged_snapshot_and_reply(self):
        src = QuietSource()
        with tempfile.TemporaryDirectory() as d:
            app, rec, sent, _ = make(d, source=src)
            with TestClient(app) as c:
                post(c, "reboot")
                post(c, "ping", {"node": 5}, pin="bad")
                self.assertEqual(post(c, "neighbors").status_code, 200)
                src.pending.append({"type": "ingest.unknown", "payload": {"link": "LOG", "text": "2 neighbours"}})
                src.pending.append({"type": "ingest.unknown", "payload": {"link": "LOG", "text": "  node 3 rssi=-40"}})
                time.sleep(0.2)
                cmds = c.get("/api/snapshot").json()["commands"]
            rec.close()
            events = [json.loads(l) for l in open(rec.path, encoding="utf-8")]
        self.assertEqual(len(cmds), 1)
        self.assertEqual(cmds[0]["cmd"], "neighbors")
        self.assertEqual(cmds[0]["status"], "replied")
        self.assertEqual(cmds[0]["reply"], "2 neighbours\nnode 3 rssi=-40")
        self.assertEqual(set(cmds[0]), {"id", "cmd", "t", "status", "reply"})
        logged = [e["payload"] for e in events if e["type"] == "dashboard.command"]
        self.assertEqual([p["result"].split(":")[0] for p in logged], ["rejected", "bad_pin", "sent"])
        self.assertTrue(all(p["client"] and p["time"] for p in logged))
        self.assertNotIn("1234", json.dumps(events))
        self.assertNotIn("bad", json.dumps([e for e in events if e["type"] == "dashboard.command"]).replace("bad_pin", ""))

    def test_no_reply_status(self):
        t = [0.0]
        svc = CommandService(lambda b: None, "1", clock=lambda: t[0], fail_delay_s=0)
        with tempfile.TemporaryDirectory() as d:
            rec = Recorder(d, "S-n")
            app = create_app(QuietSource(), EventFactory("S-n", "LIVE_HARDWARE", "x"), rec, commands=svc)
            with TestClient(app) as c:
                post(c, "status", pin="1")
                self.assertEqual(c.get("/api/snapshot").json()["commands"][0]["status"], "sent")
                t[0] = 10.0
                self.assertEqual(c.get("/api/snapshot").json()["commands"][0]["status"], "no_reply")
            rec.close()

    def test_only_expected_write_routes(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec, _, _ = make(d)
            rec.close()
        posts = {p for p, ops in app.openapi()["paths"].items() if "post" in ops}
        self.assertEqual(posts, {"/api/cmd"})


if __name__ == "__main__":
    unittest.main()
