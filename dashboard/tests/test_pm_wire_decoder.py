"""pm-wire adapter tests: frames from protocol/vectors/*.json, mapped to the events model.py reads."""
import json
import random
import unittest
from pathlib import Path

from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.base import load_decoder
from proximesh_dashboard.ingest.pm_wire_decoder import PmWireDecoder, pw
from proximesh_dashboard.model import DashboardState

VEC = Path(__file__).resolve().parents[2] / "protocol" / "vectors"
MESSAGES = {m["name"]: m for m in json.loads((VEC / "messages.json").read_text(encoding="utf-8"))}
FRAMES = {f["name"]: f for f in json.loads((VEC / "frames.json").read_text(encoding="utf-8"))}
FRAME_ERRORS = [e for e in json.loads((VEC / "errors.json").read_text(encoding="utf-8")) if e["kind"] == "frame"]
HEADER = FRAMES["frame_hello_basic"]["header"]
ALLOWED = {"node.status", "pose.est", "zone.state", "zone.request", "zone.grant", "zone.deny",
           "zone.release", "zone.clearance", "ingest.unknown", "ingest.invalid"}


def frame(msg, payload_hex=None, type_code=None):
    """Wrap a message-vector payload in an IF-WIRE frame with the frames.json header."""
    m = MESSAGES[msg]
    payload = bytes.fromhex(m["payload_hex"] if payload_hex is None else payload_hex)
    return pw.encode_frame(dict(HEADER, type=m["type"] if type_code is None else type_code), payload)


class PmWireDecoderTests(unittest.TestCase):
    def setUp(self):
        self.dec = PmWireDecoder()

    def one(self, raw):
        drafts = self.dec.decode(raw)
        self.assertEqual(len(drafts), 1)
        return drafts[0]

    def test_hello_becomes_node_status_only(self):
        d = self.one(bytes.fromhex(FRAMES["frame_hello_basic"]["frame_hex"]))
        self.assertEqual(d["type"], "node.status")
        self.assertEqual(d["source"]["node_id"], 254)
        self.assertEqual(d["payload"]["node_id"], 254)
        self.assertEqual(d["payload"]["fw_build"], "1.0")
        self.assertEqual(d["payload"]["battery_pct"], 87)
        self.assertEqual(d["payload"]["neighbor_count"], 4)
        self.assertEqual(d["payload"]["tx_power_dbm"], -4)

    def test_position_batch_becomes_one_pose_per_record(self):
        poses = self.dec.decode(frame("pose_pair"))
        self.assertEqual([p["type"] for p in poses], ["pose.est", "pose.est"])
        route, multi = poses
        self.assertEqual(route["payload"], {"mobile": "7", "mode": "ROUTE_1D", "x_mm": 2400,
                                            "y_mm": None, "sigma_mm": 40.0})
        self.assertEqual(route["quality"], {"status": "VALID"})
        self.assertEqual(route["age_reported_ms"], 30.0)
        self.assertEqual(multi["payload"]["mobile"], "8")
        self.assertEqual(multi["payload"]["mode"], "MULTILAT_2D")
        self.assertEqual((multi["payload"]["x_mm"], multi["payload"]["y_mm"]), (-5000, -35))
        self.assertEqual(multi["quality"], {"status": "DEGRADED"})

    def test_zone_request(self):
        d = self.one(frame("zone_request_basic"))
        self.assertEqual(d["type"], "zone.request")
        self.assertEqual(d["payload"]["zone_id"], "Z1")
        self.assertEqual(d["payload"]["mobile"], "7")
        self.assertEqual((d["payload"]["entry_arm"], d["payload"]["exit_arm"]), (2, 4))
        self.assertEqual(d["payload"]["eta_ms"], 3500)
        self.assertIsNone(d["payload"]["held_lease"])

    def test_grant_takes_mobile_from_the_request_it_answers(self):
        self.dec.decode(frame("zone_request_basic"))
        d = self.one(bytes.fromhex(FRAMES["frame_zone_grant"]["frame_hex"]))
        self.assertEqual(d["type"], "zone.grant")
        self.assertEqual(d["payload"], {"zone_id": "Z1", "mobile": "7", "req_id": 0xDEADBEEF,
                                        "lease_id": "1:2", "lease_ms": 8000,
                                        "enter_by_ms": 3000, "must_exit_by_ms": 8000})

    def test_grant_without_known_request_has_no_mobile(self):
        d = self.one(bytes.fromhex(FRAMES["frame_zone_grant"]["frame_hex"]))
        self.assertEqual(d["type"], "zone.grant")
        self.assertIsNone(d["payload"]["mobile"])

    def test_wait_becomes_deny(self):
        self.dec.decode(frame("zone_request_basic"))
        d = self.one(frame("zone_wait"))
        self.assertEqual(d["type"], "zone.deny")
        self.assertEqual(d["payload"]["mobile"], "7")
        self.assertEqual(d["payload"]["reason"], "OCCUPANCY_UNCERTAIN")  # wire reason 2
        self.assertEqual((d["payload"]["queue_pos"], d["payload"]["retry_after_ms"]), (1, 500))

    def test_release_takes_mobile_from_the_grant_of_its_lease(self):
        self.dec.decode(frame("zone_request_basic"))
        self.dec.decode(frame("zone_grant"))
        d = self.one(frame("zone_release"))
        self.assertEqual(d["type"], "zone.release")
        self.assertEqual(d["payload"], {"lease_id": "1:2", "mobile": "7", "reason": "EXITED"})

    def test_clearance_with_lease_and_without(self):
        d = self.one(frame("zone_clearance"))
        self.assertEqual(d["type"], "zone.clearance")
        self.assertEqual(d["payload"], {"lease_id": "1:2", "basis": "RELEASE+POSITION", "time_ms": 123456})
        d = self.one(frame("zone_clearance_none"))
        self.assertEqual(d["payload"], {"lease_id": None, "basis": "OPERATOR", "time_ms": 1})

    def test_zone_status_busy_from_frame_vector(self):
        d = self.one(bytes.fromhex(FRAMES["frame_zone_status_busy"]["frame_hex"]))
        self.assertEqual(d["type"], "zone.state")
        p = d["payload"]
        self.assertEqual((p["state"], p["epoch"], p["holder"], p["lease_id"]), ("GRANTED", 3, "7", "3:9"))
        self.assertEqual(p["lease_remaining_ms"], 5400)
        self.assertEqual(p["queue"], ["8", "9"])
        self.assertTrue(p["run_enable"])
        self.assertEqual(p["health"], [{"node": 7, "health": 1}, {"node": 8, "health": 0}])

    def test_zone_status_idle_has_no_holder_or_lease(self):
        p = self.one(frame("zone_status_idle"))["payload"]
        self.assertEqual(p["state"], "BOOT_GRACE")
        self.assertIsNone(p["holder"])
        self.assertIsNone(p["lease_id"])
        self.assertIsNone(p["lease_remaining_ms"])

    def test_unmapped_types_become_unknown_keeping_raw_type(self):
        d = self.one(frame("zone_renew"))
        self.assertEqual((d["type"], d["payload"]["type"]), ("ingest.unknown", 0x33))
        d = self.one(bytes.fromhex(FRAMES["frame_ack"]["frame_hex"]))
        self.assertEqual((d["type"], d["payload"]["type"]), ("ingest.unknown", 0x3F))
        d = self.one(frame("range_obs_one"))
        self.assertEqual((d["type"], d["payload"]["type"]), ("ingest.unknown", 0x10))

    def test_frame_error_vectors_become_invalid(self):
        self.assertTrue(FRAME_ERRORS)
        for e in FRAME_ERRORS:
            raw = bytes.fromhex(e["hex"])
            d = self.one(raw)
            self.assertEqual(d["type"], "ingest.invalid", e["name"])
            self.assertEqual(d["quality"], {"status": "INVALID"}, e["name"])
            self.assertEqual(d["payload"]["raw_hex"], raw.hex(), e["name"])

    def test_empty_zone_status_payload_is_invalid(self):
        d = self.one(bytes.fromhex(FRAMES["frame_empty_payload"]["frame_hex"]))
        self.assertEqual(d["type"], "ingest.invalid")

    def test_bad_grant_kind_and_truncated_bodies_are_invalid(self):
        grant = MESSAGES["zone_grant"]["payload_hex"]
        self.assertEqual(self.one(frame("zone_grant", "09" + grant[2:]))["type"], "ingest.invalid")
        self.assertEqual(self.one(frame("zone_wait", MESSAGES["zone_wait"]["payload_hex"][:6]))["type"],
                         "ingest.invalid")
        busy = bytes.fromhex(FRAMES["frame_zone_status_busy"]["frame_hex"])
        self.assertEqual(self.one(busy[:-1])["type"], "ingest.invalid")
        self.assertEqual(self.one(b"")["type"], "ingest.invalid")

    def test_corrupted_bytes_never_raise_or_vanish(self):
        raw = bytes.fromhex(FRAMES["frame_zone_status_busy"]["frame_hex"])
        for i in range(len(raw)):
            drafts = PmWireDecoder().decode(raw[:i] + bytes([raw[i] ^ 0xFF]) + raw[i + 1:])
            self.assertEqual(len(drafts), 1, i)
            self.assertIn(drafts[0]["type"], ALLOWED, i)
        rng = random.Random(3)
        for _ in range(300):
            drafts = PmWireDecoder().decode(bytes(rng.randrange(256) for _ in range(rng.randrange(60))))
            self.assertTrue(drafts and drafts[0]["type"] in ALLOWED)


class PmWireModelTests(unittest.TestCase):
    """Decoded drafts go through the same factory and model the mock feeds."""

    def ingest(self, state, raws):
        f = EventFactory("S-wire", "LIVE_HARDWARE", "pm-wire")
        dec = PmWireDecoder()
        for raw in raws:
            for draft in dec.decode(raw):
                state.ingest(f.make(draft, 0))

    def test_status_and_pose_reach_the_model(self):
        s = DashboardState()
        self.ingest(s, [bytes.fromhex(FRAMES["frame_hello_basic"]["frame_hex"]), frame("pose_pair")])
        snap = s.snapshot(0)
        self.assertEqual([n["name"] for n in snap["nodes"]], ["254"])
        self.assertEqual(snap["nodes"][0]["status"], "ONLINE")
        self.assertEqual(snap["poses"]["7"]["status"], "CURRENT")
        self.assertIsNone(snap["poses"]["7"]["y_mm"])

    def test_zone_status_and_grant_reach_the_model(self):
        s = DashboardState()
        self.ingest(s, [frame("zone_request_basic"), frame("zone_grant"),
                        bytes.fromhex(FRAMES["frame_zone_status_busy"]["frame_hex"])])
        zone = s.snapshot(0)["zone"]
        self.assertEqual((zone["state"], zone["holder"], zone["lease_id"]), ("GRANTED", "7", "3:9"))
        self.assertEqual(zone["lease_remaining_ms"], 5400)
        self.assertEqual(zone["coordinator"], "OK")


class LoaderTests(unittest.TestCase):
    def test_load_decoder_returns_pm_wire(self):
        self.assertIsInstance(load_decoder("pm-wire"), PmWireDecoder)


if __name__ == "__main__":
    unittest.main()
