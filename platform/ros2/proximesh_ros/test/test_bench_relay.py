"""The bench runner (proximesh_ros.bench) in relay mode against a stand-in for the UGV program's `--mesh-relay`: a fake
tag that prints ranging blocks in real time, the drop-in relay module (integration/teleop_mesh_relay.py) with a
recording `send` in place of teleop's Rover, and loopback UDP between them. No ROS, no pyserial, no hardware.

    cd platform/ros2/proximesh_ros && PM_LOC_LIB=<libpmloc> PYTHONPATH=. python -m unittest discover -s test -p test_bench_relay.py

Needs the core/loc library; skipped without it.
"""
import contextlib
import importlib.util
import io
import json
import math
import os
import socket
import sys
import tempfile
import time
import types
import unittest
import unittest.mock

from proximesh_ros import pmloc

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "teleop_mesh_relay", os.path.join(HERE, "..", "integration", "teleop_mesh_relay.py"))
relay_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(relay_mod)

ANCHORS = {1: (1.4, 0.0, 1.0), 2: (4.6, 0.0, 1.0), 3: (3.0, 3.0, 1.0)}
TAG_Z = 0.3
TRUTH = (2.5, 1.2)
PERIOD_MS = 100
CONFIG = {"frame_id": 1, "tag_z_m": TAG_Z, "block_period_ms": PERIOD_MS,
          "anchors": [{"mac": f"0x{m:04x}", "x": x, "y": y, "z": z} for m, (x, y, z) in ANCHORS.items()]}
STATUS_REPLY = {"t": "mesh", "op": "status", "ok": True, "en": True, "zone": True, "node": 30, "permit": True,
                "held": False, "zs": {"age": 20, "state": 2, "run": 1}, "cnt": {"pos": 10, "pos_drop": 0},
                "pos_age": 30}


def lib_available():
    try:
        pmloc.load()
        return True
    except OSError:
        return False


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def block_text(index):
    lines = [f"SESSION_INFO_NTF: {{session_handle=1, sequence_number={index}, block_index={index}, "
             f"n_measurements={len(ANCHORS)}"]
    for i, (mac, (x, y, z)) in enumerate(sorted(ANCHORS.items())):
        d = math.sqrt((TRUTH[0] - x) ** 2 + (TRUTH[1] - y) ** 2 + (TAG_Z - z) ** 2)
        lines.append(f' [mac_address=0x{mac:04x}, status="SUCCESS", distance[cm]={round(d * 100)}]'
                     + (";" if i < len(ANCHORS) - 1 else "}"))
    return "\r\r\n\r".join(lines) + "\r\r\n\r"


class LiveTag:
    """pyserial-like Qorvo tag that emits one block every PERIOD_MS of real time."""

    def __init__(self, port, baud, timeout=None, **kw):
        self.port, self.baud, self.timeout = port, baud, timeout
        self._t0 = time.monotonic()
        self._sent = 0
        self._buf = b""
        self.closed = False

    def _fill(self):
        due = int((time.monotonic() - self._t0) * 1000 // PERIOD_MS)
        while self._sent < due:
            self._sent += 1
            self._buf += block_text(self._sent).encode()

    @property
    def in_waiting(self):
        self._fill()
        return len(self._buf)

    def read(self, n=1):
        self._fill()
        if not self._buf:
            time.sleep(0.01)
            self._fill()
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def readline(self):  # the Glyph's side (serial link test): nothing to say
        time.sleep(0.05)
        return b""

    def write(self, data):
        return len(data)

    def reset_input_buffer(self):
        self._buf = b""
        self._t0 = time.monotonic()
        self._sent = 0

    def close(self):
        self.closed = True


def fake_serial_module(opened):
    mod = types.ModuleType("serial")

    def Serial(port, baud=9600, timeout=None, **kw):
        opened.append(port)
        return LiveTag(port, baud, timeout)

    mod.Serial = Serial
    return mod


def run_bench(args, secs):
    """bench.main() with the fake serial module; returns (stdout, ports opened)."""
    from proximesh_ros import bench
    opened = []
    out = io.StringIO()
    with unittest.mock.patch.dict(sys.modules, {"serial": fake_serial_module(opened)}), contextlib.redirect_stdout(out):
        bench.main(args + ["--secs", str(secs)])
    return out.getvalue(), opened


@unittest.skipUnless(lib_available(), "core/loc library not built (set PM_LOC_LIB)")
class BenchThroughRelay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = os.path.join(self.tmp.name, "ugv_uwb.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(CONFIG, f)
        self.log = os.path.join(self.tmp.name, "raw.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_positions_reach_the_relay_and_the_status_comes_back(self):
        tx, rx = free_port(), free_port()
        board = []

        def send(obj):  # teleop's Rover.send; the Glyph answers a status request
            board.append(obj)
            if obj["op"] == "status":
                relay.feed(STATUS_REPLY)
            return True

        relay = relay_mod.TeleopMeshRelay(send, listen_port=tx, reply_port=rx)
        try:
            out, opened = run_bench(["--tag", "FAKE-TAG", "--glyph-link", "relay", "--relay-tx-port", str(tx),
                                     "--relay-rx-port", str(rx), "--config", self.cfg, "--log", self.log], 3.2)
            stats = relay.stats()
        finally:
            relay.stop()
        self.assertEqual(opened, ["FAKE-TAG"])  # the Glyph's serial port is never opened in relay mode
        pos = [m for m in board if m["op"] == "pos"]
        self.assertGreaterEqual(len(pos), 20)  # about 30 blocks in 3.2 s, the first after start skipped
        self.assertTrue(all(m["t"] == "mesh" and m["op"] in ("pos", "status") for m in board))
        self.assertGreaterEqual(sum(1 for m in board if m["op"] == "status"), 3)
        last = pos[-1]
        self.assertEqual((last["st"], last["f"], last["n"], last["rb"]), (2, 1, 3, 0b111))
        self.assertAlmostEqual(last["x"], TRUTH[0] * 1000, delta=30)
        self.assertAlmostEqual(last["y"], TRUTH[1] * 1000, delta=30)
        self.assertLessEqual(last["age"], 200)
        self.assertEqual((stats["bad"], stats["rate_dropped"], stats["disconnected"], stats["slow_sends"]),
                         (0, 0, 0, 0))
        # the status that came back through the relay is shown in the summary line, with its age
        self.assertIn("node=30", out)
        self.assertIn("permit=True", out)
        self.assertNotIn("status_age=none", out.splitlines()[-2])
        summary = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(summary["glyph_sent"]["pos"], len(pos))
        self.assertEqual(summary["glyph_link"]["dropped"], 0)
        self.assertEqual(summary["glyph_refusals"], [])
        # one log line per block, raw next to filtered
        with open(self.log, encoding="utf-8") as f:
            recs = [json.loads(line) for line in f]
        self.assertGreaterEqual(len(recs), len(pos))
        self.assertIn("raw", recs[-1])
        self.assertEqual(recs[-1]["filter"], "ok")

    def test_no_relay_running_does_not_stop_the_runner(self):
        out, opened = run_bench(["--tag", "FAKE-TAG", "--glyph-link", "relay", "--relay-tx-port", str(free_port()),
                                 "--relay-rx-port", str(free_port()), "--config", self.cfg], 1.5)
        summary = json.loads(out.strip().splitlines()[-1])
        self.assertGreaterEqual(summary["blocks"], 8)
        self.assertIn("status_age=none", out)  # nothing came back: visible in the summary line

    def test_serial_link_opens_the_glyph_port(self):
        """The default link still opens the Glyph's port (a second serial.Serial)."""
        out, opened = run_bench(["--tag", "FAKE-TAG", "--glyph", "FAKE-GLYPH", "--config", self.cfg], 0.6)
        self.assertEqual(opened, ["FAKE-TAG", "FAKE-GLYPH"])


if __name__ == "__main__":
    unittest.main()
