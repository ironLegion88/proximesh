"""Tests for the relay transport (proximesh_ros.glyph_link.RelayGlyphLink) and the teleop drop-in module
(integration/teleop_mesh_relay.py). No ROS, no serial port, no hardware: loopback UDP only.

    cd platform/ros2/proximesh_ros && PYTHONPATH=. python -m pytest test/test_relay.py
"""
import importlib.util
import json
import os
import socket
import time
import unittest

from proximesh_ros.glyph_link import (MAX_DATAGRAM, RELAY_RX_PORT, RELAY_TX_PORT, GlyphLink, RelayGlyphLink,
                                      open_link)

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "teleop_mesh_relay", os.path.join(HERE, "..", "integration", "teleop_mesh_relay.py"))
relay_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(relay_mod)
TeleopMeshRelay = relay_mod.TeleopMeshRelay

POS = {"t": "mesh", "op": "pos", "f": 1, "st": 2, "x": 1234, "y": -560, "cxx": 900, "cyy": 900, "cxy": 0,
       "n": 3, "rb": 7, "age": 12, "seq": 5}
STATUS_REPLY = {"t": "mesh", "op": "status", "ok": True, "en": True, "zone": True, "node": 30, "permit": True,
                "held": False, "zs": {"age": 20, "state": 2, "run": 1}, "cnt": {"pos": 10, "pos_drop": 0},
                "pos_age": 30}


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_for(cond, secs=2.0):
    end = time.time() + secs
    while not cond() and time.time() < end:
        time.sleep(0.01)
    return cond()


def udp_to(port, data):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(data if isinstance(data, bytes) else json.dumps(data).encode(), ("127.0.0.1", port))
    finally:
        s.close()


class FakeSend:
    """teleop's Rover.send: records the object, returns whether the board is connected."""

    def __init__(self, connected=True):
        self.connected = connected
        self.got = []

    def __call__(self, obj):
        self.got.append(obj)
        return self.connected


class RelayLinkTests(unittest.TestCase):
    def setUp(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.settimeout(2.0)
        self.link = RelayGlyphLink(tx_port=self.listener.getsockname()[1], rx_port=free_port())

    def tearDown(self):
        self.link.close()
        self.listener.close()

    def test_pos_is_one_datagram(self):
        self.assertTrue(self.link.send_pos(x_mm=1234, y_mm=-560, state=2, cxx=900, cyy=900, cxy=0, n_refs=3,
                                           ref_bitmap=7, age_ms=12, seq=261, frame_id=1))
        data, _ = self.listener.recvfrom(4096)
        self.assertEqual(json.loads(data), dict(POS, seq=5))  # seq wraps to 0-255
        self.assertEqual(self.link.sent["pos"], 1)

    def test_only_mesh_pos_and_status(self):
        for bad in ({"t": "drive", "y": 1}, {"t": "arm"}, {"t": "mesh", "op": "hold"}, {"t": "mesh", "op": "off"}):
            with self.assertRaises(ValueError):
                self.link.send(bad)
        self.listener.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.listener.recvfrom(4096)

    def test_replies_set_status_and_refusals_junk_is_counted(self):
        udp_to(self.link.rx_port, {"t": "log", "msg": "x"})
        udp_to(self.link.rx_port, b"not json")
        udp_to(self.link.rx_port, b"[1,2]")
        udp_to(self.link.rx_port, b'{"t":"mesh","op":"status"' + b" " * (MAX_DATAGRAM + 10) + b"}")
        udp_to(self.link.rx_port, {"t": "mesh", "op": "pos", "ok": False, "msg": "position too old"})
        udp_to(self.link.rx_port, STATUS_REPLY)
        self.assertTrue(wait_for(lambda: self.link.status is not None and self.link.refused == 1))
        self.assertEqual(self.link.status["node"], 30)
        self.assertEqual(list(self.link.refusals), ["position too old"])
        self.assertTrue(wait_for(lambda: self.link.rx_bad == 3))
        self.assertGreater(self.link.status_age_s(), -1)

    def test_nobody_listening_is_dropped_not_raised(self):
        link = RelayGlyphLink(tx_port=free_port(), rx_port=free_port())
        try:
            for i in range(50):
                link.send_pos(x_mm=i, y_mm=0, state=2, cxx=1, cyy=1, cxy=0, n_refs=3, ref_bitmap=7, age_ms=0,
                              seq=i, frame_id=1)
                time.sleep(0.002)
            st = link.stats()
            self.assertEqual(st["sent"]["pos"] + st["dropped"], 50)  # every call either went out or was counted
        finally:
            link.close()

    def test_full_buffer_never_blocks(self):
        t0 = time.time()
        for i in range(20000):
            self.link.send({"t": "mesh", "op": "status"})  # nobody reads the listener: its buffer fills
        self.assertLess(time.time() - t0, 5.0)
        st = self.link.stats()
        self.assertEqual(st["sent"]["status"] + st["dropped"], 20000)

    def test_send_after_close_is_dropped(self):
        link = RelayGlyphLink(tx_port=free_port(), rx_port=free_port())
        link.close()
        self.assertFalse(link.request_status())
        self.assertEqual(link.dropped, 1)

    def test_rx_port_in_use_raises_at_construction(self):
        with self.assertRaises(OSError):
            RelayGlyphLink(tx_port=free_port(), rx_port=self.link.rx_port)


class OpenLinkTests(unittest.TestCase):
    def test_selection(self):
        self.assertIsNone(open_link("none", "/dev/ttyACM1"))
        self.assertIsNone(open_link("serial", ""))  # default: serial without a port forwards nothing
        link = open_link("relay", tx_port=free_port(), rx_port=free_port())
        try:
            self.assertIsInstance(link, RelayGlyphLink)
            self.assertNotIsInstance(link, GlyphLink)
        finally:
            link.close()
        with self.assertRaises(ValueError):
            open_link("usb")

    def test_default_ports(self):
        self.assertEqual((RELAY_TX_PORT, RELAY_RX_PORT), (47830, 47831))


class DropInTests(unittest.TestCase):
    def make(self, send=None, **kw):
        send = send or FakeSend()
        relay = TeleopMeshRelay(send, listen_port=0, reply_port=self.reply.getsockname()[1], **kw)
        self.relays.append(relay)
        return relay, send

    def setUp(self):
        self.relays = []
        self.reply = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.reply.bind(("127.0.0.1", 0))
        self.reply.settimeout(2.0)

    def tearDown(self):
        for r in self.relays:
            r.stop()
        self.reply.close()

    def test_valid_pos_and_status_reach_send(self):
        relay, send = self.make()
        udp_to(relay.listen_port, POS)
        udp_to(relay.listen_port, {"t": "mesh", "op": "status"})
        self.assertTrue(wait_for(lambda: len(send.got) == 2))
        self.assertEqual(send.got[0], POS)
        self.assertEqual(send.got[1], {"t": "mesh", "op": "status"})
        self.assertEqual(relay.stats()["sent"], 2)

    def test_nothing_that_drives_is_accepted(self):
        relay, send = self.make()
        bad = [{"t": "drive", "y": 1, "x": 0}, {"t": "arm"}, {"t": "stop"}, {"t": "estop"}, {"t": "disarm"},
               {"t": "cfg", "set": {}}, {"t": "hello", "stream": 20}, {"t": "mesh", "op": "hold", "ms": 5000},
               {"t": "mesh", "op": "release"}, {"t": "mesh", "op": "off"}, {"t": "mesh", "op": "zone_off"},
               {"t": "mesh", "op": "on"}, {"t": "mesh"}, {"op": "pos", "x": 1, "y": 1, "st": 2}]
        for b in bad:
            udp_to(relay.listen_port, b)
        udp_to(relay.listen_port, POS)  # a good one last, so that all the bad ones were seen
        self.assertTrue(wait_for(lambda: len(send.got) == 1))
        self.assertEqual(send.got, [POS])
        self.assertEqual(relay.stats()["bad"], len(bad))

    def test_malformed_pos_is_refused(self):
        relay, send = self.make()
        base = {"t": "mesh", "op": "pos", "x": 1, "y": 2, "st": 2}
        bad = [dict(base, x="1"), dict(base, y=None), dict(base, st=3), dict(base, st=-1), dict(base, st=True),
               dict(base, x=1.5), dict(base, x=2 ** 40), dict(base, age=-1), dict(base, n=[1]),
               {k: v for k, v in base.items() if k != "x"}, {k: v for k, v in base.items() if k != "st"}]
        for b in bad:
            udp_to(relay.listen_port, b)
        for raw in (b"", b"not json", b"[1]", b"\xff\xfe", b'{"t":"mesh","op":"pos"', b"[" * 5000):
            udp_to(relay.listen_port, raw)
        udp_to(relay.listen_port, base)
        self.assertTrue(wait_for(lambda: len(send.got) == 1))
        self.assertEqual(send.got, [base])

    def test_unknown_fields_are_not_passed_on(self):
        relay, send = self.make()
        udp_to(relay.listen_port, dict(POS, extra="x", drive=1, ms=99999))
        self.assertTrue(wait_for(lambda: len(send.got) == 1))
        self.assertEqual(send.got[0], POS)

    def test_oversized_datagram_is_refused(self):
        relay, send = self.make()
        udp_to(relay.listen_port, json.dumps(dict(POS, pad="x" * (relay_mod.MAX_DATAGRAM + 1))).encode())
        udp_to(relay.listen_port, POS)
        self.assertTrue(wait_for(lambda: len(send.got) == 1))
        self.assertEqual(relay.stats()["bad"], 1)

    def test_rate_limit(self):
        relay, send = self.make(max_rate_hz=25.0)
        for i in range(100):
            udp_to(relay.listen_port, dict(POS, seq=i % 256))
        self.assertTrue(wait_for(lambda: relay.stats()["rx"] == 100))
        st = relay.stats()
        self.assertEqual(st["sent"] + st["rate_dropped"], 100)
        self.assertLessEqual(st["sent"], 5 + 25)  # burst plus what accrued during the burst
        self.assertGreater(st["rate_dropped"], 60)

    def test_disconnected_board_drops_and_counts(self):
        relay, send = self.make(FakeSend(connected=False))
        udp_to(relay.listen_port, POS)
        self.assertTrue(wait_for(lambda: relay.stats()["disconnected"] == 1))
        self.assertEqual(relay.stats()["sent"], 0)

    def test_errors_in_send_never_escape(self):
        def boom(obj):
            raise RuntimeError("serial exploded")

        relay, _ = self.make(boom)
        udp_to(relay.listen_port, POS)
        self.assertTrue(wait_for(lambda: relay.stats()["send_errors"] == 1))
        udp_to(relay.listen_port, POS)  # the listener thread survived
        self.assertTrue(wait_for(lambda: relay.stats()["send_errors"] == 2))
        self.assertTrue(relay.stats()["listening"])

    def test_slow_send_is_counted(self):
        def slow(obj):
            time.sleep(0.05)
            return True

        relay, _ = self.make(slow)
        udp_to(relay.listen_port, POS)
        self.assertTrue(wait_for(lambda: relay.stats()["sent"] == 1))
        st = relay.stats()
        self.assertEqual(st["slow_sends"], 1)
        self.assertGreaterEqual(st["send_max_ms"], 40)

    def test_fast_send_is_not_counted_slow(self):
        relay, _ = self.make()
        udp_to(relay.listen_port, POS)
        self.assertTrue(wait_for(lambda: relay.stats()["sent"] == 1))
        self.assertEqual(relay.stats()["slow_sends"], 0)

    def test_stop_returns_at_once(self):
        for _ in range(5):  # without the wake, each stop waits up to the 0.2 s receive timeout
            relay, _ = self.make()
            time.sleep(0.02)  # the receive thread is waiting in recvfrom
            t0 = time.monotonic()
            relay.stop()
            self.assertLess(time.monotonic() - t0, 0.05)
            self.assertEqual(relay.stats()["rx"], 0)  # the wake datagram is not counted

    def test_nothing_reaches_send_after_stop(self):
        relay, send = self.make()
        relay.stop()
        relay._handle(json.dumps(POS).encode(), ("127.0.0.1", 40000))  # a datagram already read when stop() ran
        self.assertEqual(send.got, [])
        self.assertEqual(relay.stats()["sent"], 0)

    def test_feed_forwards_only_mesh_messages(self):
        relay, _ = self.make()
        relay.feed({"t": "tel", "m": {}})
        relay.feed({"t": "log", "msg": "x"})
        relay.feed({"t": "ack", "of": "drive", "ok": True})
        relay.feed("junk")
        relay.feed(None)
        relay.feed(STATUS_REPLY)
        data, _ = self.reply.recvfrom(4096)
        self.assertEqual(json.loads(data), STATUS_REPLY)
        self.reply.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.reply.recvfrom(4096)  # nothing else was sent

    def test_feed_with_nobody_listening_does_not_raise(self):
        relay = TeleopMeshRelay(FakeSend(), listen_port=0, reply_port=free_port())
        self.relays.append(relay)
        for _ in range(100):
            relay.feed(STATUS_REPLY)
        relay.feed({"t": "mesh", "op": "pos", "ok": False, "msg": "x", "self": relay})  # not JSON serialisable

    def test_port_in_use_disables_the_relay_quietly(self):
        relay, _ = self.make()
        logs = []
        second = TeleopMeshRelay(FakeSend(), listen_port=relay.listen_port, reply_port=free_port(),
                                 log=lambda m, lvl="i": logs.append((m, lvl)))
        self.relays.append(second)
        self.assertIsNotNone(second.error)
        self.assertFalse(second.stats()["listening"])
        second.feed(STATUS_REPLY)  # still safe to call
        second.stop()
        self.assertEqual(logs[-1][1], "w")

    def test_stop_is_idempotent_and_releases_the_port(self):
        relay, _ = self.make()
        port = relay.listen_port
        relay.stop()
        relay.stop()
        relay.feed(STATUS_REPLY)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind(("127.0.0.1", port))
        finally:
            s.close()

    def test_logger_failure_is_ignored(self):
        def bad_log(m, lvl="i"):
            raise RuntimeError("log")

        relay = TeleopMeshRelay(FakeSend(), listen_port=0, reply_port=free_port(), log=bad_log)
        self.relays.append(relay)
        self.assertIsNone(relay.error)


class RoundTrip(unittest.TestCase):
    """RelayGlyphLink <-> TeleopMeshRelay <-> a fake board, as proximesh_ros and teleop would run."""

    def test_round_trip(self):
        relay_port, link_port = free_port(), free_port()
        board = []

        def send(obj):  # teleop's Rover.send, and the board answers a status request
            board.append(obj)
            if obj["op"] == "status":
                relay.feed(STATUS_REPLY)
            elif obj["op"] == "pos" and obj["age"] > 1000:
                relay.feed({"t": "mesh", "op": "pos", "ok": False, "msg": "position too old"})
            return True

        relay = TeleopMeshRelay(send, listen_port=relay_port, reply_port=link_port)
        link = RelayGlyphLink(tx_port=relay_port, rx_port=link_port)
        try:
            link.send_pos(x_mm=10, y_mm=20, state=2, cxx=1, cyy=1, cxy=0, n_refs=3, ref_bitmap=7, age_ms=5, seq=1,
                          frame_id=1)
            link.send_pos(x_mm=10, y_mm=20, state=2, cxx=1, cyy=1, cxy=0, n_refs=3, ref_bitmap=7, age_ms=5000,
                          seq=2, frame_id=1)
            link.request_status()
            self.assertTrue(wait_for(lambda: link.status is not None and link.refused == 1))
            self.assertEqual([m["op"] for m in board], ["pos", "pos", "status"])
            self.assertEqual(link.status["zs"]["state"], 2)
            self.assertEqual(list(link.refusals), ["position too old"])
            self.assertEqual(link.stats()["dropped"], 0)
        finally:
            link.close()
            relay.stop()


if __name__ == "__main__":
    unittest.main()
