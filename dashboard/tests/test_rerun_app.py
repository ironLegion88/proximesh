import tempfile
import time
import unittest

from fastapi.testclient import TestClient

from proximesh_dashboard.app import create_app
from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.mock import MockSource




class RerunWiringTests(unittest.TestCase):
    def test_sink_receives_events_and_closes(self):
        class Rec:
            n, closed = 0, False
            def write(self, ev): Rec.n += 1
            def close(self): Rec.closed = True
        sink = Rec()
        app = create_app(MockSource(seed=1, speed=500, loop=False), EventFactory("S", "MOCK", "mock"), rerun=sink)
        with TestClient(app):
            time.sleep(0.5)
        self.assertGreater(sink.n, 0)
        self.assertTrue(sink.closed)
