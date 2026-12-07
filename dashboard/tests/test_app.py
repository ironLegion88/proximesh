import tempfile
import unittest

from fastapi.testclient import TestClient
from fastapi.routing import APIRoute
from starlette.routing import WebSocketRoute

from proximesh_dashboard.app import create_app
from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.mock import MockSource
from proximesh_dashboard.recorder import Recorder


class AppTests(unittest.TestCase):
    def make(self, d):
        rec = Recorder(d, "S-app")
        app = create_app(MockSource(seed=1, speed=500, loop=False), EventFactory("S-app", "MOCK", "mock"),
                         rec, banner="MOCK DATA - interface test only")
        return app, rec

    def test_observer_only_routes(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec = self.make(d)
            rec.close()
        for r in app.routes:
            if isinstance(r, APIRoute):
                self.assertEqual(r.methods, {"GET"}, r.path)
            self.assertNotIsInstance(r, type(None))
        self.assertTrue(any(isinstance(r, WebSocketRoute) for r in app.routes))

    def test_serves_ui_config_snapshot_ws_and_records(self):
        with tempfile.TemporaryDirectory() as d:
            app, rec = self.make(d)
            with TestClient(app) as c:
                self.assertIn("ProxiMesh", c.get("/").text)
                self.assertEqual(len(c.get("/api/config").json()["anchors"]), 3)
                self.assertEqual(c.post("/api/snapshot").status_code, 405)
                import time
                time.sleep(0.5)  # scenario plays at 500x
                with c.websocket_connect("/ws") as ws:
                    s = ws.receive_json()
                self.assertEqual(s["banner"], "MOCK DATA - interface test only")
                self.assertIn("ugv", s["poses"])
                self.assertEqual(s["provenance"]["origin"], "MOCK")
            n = sum(1 for _ in open(rec.path, encoding="utf-8"))
            self.assertGreater(n, 100)


if __name__ == "__main__":
    unittest.main()
