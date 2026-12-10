import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pm_wire as w  # noqa: E402

VEC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vectors")


def load(name):
    with open(os.path.join(VEC, name), encoding="utf-8") as f:
        return json.load(f)


def as_json(fields):
    """Decoded fields as the vectors hold them: bytes values (COMMAND args) become lists of ints."""
    return {k: list(v) if isinstance(v, (bytes, bytearray)) else v for k, v in fields.items()}


class MessageVectors(unittest.TestCase):
    def test_messages(self):
        vecs = load("messages.json")
        self.assertGreaterEqual(len(vecs), 15)
        for v in vecs:
            with self.subTest(v["name"]):
                payload = bytes.fromhex(v["payload_hex"])
                self.assertEqual(w.MESSAGES[v["msg"]][0], v["type"])
                self.assertEqual(w.encode_message(v["msg"], v["fields"]), payload)
                self.assertEqual(as_json(w.decode_message(v["msg"], payload)), v["fields"])

    def test_wrong_length_rejected(self):
        for v in load("messages.json"):
            with self.subTest(v["name"]):
                p = bytes.fromhex(v["payload_hex"])
                for bad in (p[:-1], p + b"\x00"):
                    with self.assertRaises(w.WireError):
                        w.decode_message(v["msg"], bad)

    def test_grant_wait_kind_mismatch(self):
        wait = bytes.fromhex(next(v["payload_hex"] for v in load("messages.json")
                                  if v["name"] == "zone_wait"))
        with self.assertRaises(w.WireError):
            w.decode_message("zone_grant", wait)


class NeighborReport(unittest.TestCase):
    ENTRY = dict(node=2, rssi_ewma_dbm=-47, pdr_q8=250, age_ms=120, hops=1)

    def test_registered_under_name(self):
        self.assertEqual(w.MESSAGES["NEIGHBOR_REPORT"][0], 0x02)
        self.assertEqual(w.T_NEIGHBOR_REPORT, 0x02)

    def test_layout(self):
        p = w.encode_message("NEIGHBOR_REPORT", {"records": [self.ENTRY]})
        self.assertEqual(p, bytes([1, 2, 0xD1, 250, 120, 0, 1]))  # rssi -47 = 0xD1
        self.assertEqual(w.decode_message("NEIGHBOR_REPORT", p), {"records": [self.ENTRY]})

    def test_empty_and_full(self):
        self.assertEqual(w.encode_message("NEIGHBOR_REPORT", {"records": []}), b"\x00")
        full = w.encode_message("NEIGHBOR_REPORT", {"records": [self.ENTRY] * 16})
        self.assertEqual(len(full), 97)
        self.assertEqual(len(w.decode_message("NEIGHBOR_REPORT", full)["records"]), 16)

    def test_limits(self):
        with self.assertRaises(w.WireError):
            w.encode_message("NEIGHBOR_REPORT", {"records": [self.ENTRY] * 17})
        with self.assertRaises(w.WireError):
            w.decode_message("NEIGHBOR_REPORT", bytes([17]) + bytes(17 * 6))
        with self.assertRaises(w.WireError):
            w.decode_message("NEIGHBOR_REPORT", b"")
        for bad in (dict(self.ENTRY, rssi_ewma_dbm=-129), dict(self.ENTRY, age_ms=65536),
                    dict(self.ENTRY, pdr_q8=256)):
            with self.assertRaises(w.WireError):
                w.encode_message("NEIGHBOR_REPORT", {"records": [bad]})

    def test_in_frame(self):
        p = w.encode_message("NEIGHBOR_REPORT", {"records": [self.ENTRY]})
        h = dict(net_id=1, type=w.T_NEIGHBOR_REPORT, flags=0x10, origin=2, dst=255,
                 tx_node=2, next_hop=255, hop_count=0, hop_limit=4, seq=1, age_ms=0,
                 lifetime_ms=w.NR_LIFETIME_MS, origin_epoch=0)
        h2, p2 = w.decode_frame(w.encode_frame(h, p))
        self.assertEqual((h2["type"], h2["hop_limit"], p2), (0x02, 4, p))
class CommandMessage(unittest.TestCase):
    def test_stop_layout(self):
        p = w.encode_message("COMMAND", dict(command_id=0x1234, target=w.CMD_TARGET_ALL, opcode=w.OP_STOP,
                                             args=bytes([w.STOP_EMERGENCY_BUTTON])))
        self.assertEqual(p, bytes([0x34, 0x12, 0xFF, 0x01, 0x01, 0x01]))
        m = w.decode_message("COMMAND", p)
        self.assertEqual(m, dict(command_id=0x1234, target=255, opcode=1, args=b"\x01"))
        self.assertEqual(w.MESSAGES["COMMAND"][0], 0x34)

    def test_vectors_present(self):
        names = {v["name"] for v in load("messages.json") if v["msg"] == "COMMAND"}
        self.assertTrue({"command_stop_all", "command_no_args", "command_max_args"} <= names)
        self.assertIn("frame_command_stop_all", {f["name"] for f in load("frames.json")})

    def test_args_bound(self):
        base = dict(command_id=1, target=7, opcode=w.OP_STOP)
        self.assertEqual(len(w.encode_message("COMMAND", dict(base, args=bytes(200)))), 205)
        with self.assertRaises(w.WireError):
            w.encode_message("COMMAND", dict(base, args=bytes(201)))
        too_long = bytes([1, 0, 7, 1, 201]) + bytes(201)
        with self.assertRaises(w.WireError):
            w.decode_message("COMMAND", too_long)

    def test_args_len_must_match(self):
        p = bytes([1, 0, 255, 1, 2, 1])  # args_len 2, one byte present
        with self.assertRaises(w.WireError):
            w.decode_message("COMMAND", p)
        with self.assertRaises(w.WireError):
            w.decode_message("COMMAND", bytes([1, 0, 255, 1]))  # no args_len byte
        self.assertEqual(w.decode_message("COMMAND", bytes([1, 0, 255, 1, 0]))["args"], b"")

    def test_bad_fields(self):
        for bad in (dict(command_id=70000, target=1, opcode=1, args=b""),
                    dict(command_id=1, target=256, opcode=1, args=b""),
                    dict(command_id=1, target=1, opcode=1, args=[300])):
            with self.assertRaises(w.WireError):
                w.encode_message("COMMAND", bad)

    def test_enums(self):
        self.assertEqual(w.ENUMS["command_opcode"], {"STOP": 1})
        self.assertEqual(w.ENUMS["stop_reason"], {"EMERGENCY_BUTTON": 1, "OPERATOR": 2})


class FrameVectors(unittest.TestCase):
    def test_frames(self):
        for v in load("frames.json"):
            with self.subTest(v["name"]):
                frame = bytes.fromhex(v["frame_hex"])
                payload = bytes.fromhex(v["payload_hex"])
                self.assertEqual(w.encode_frame(v["header"], payload), frame)
                h, p = w.decode_frame(frame)
                self.assertEqual(p, payload)
                self.assertEqual(h.pop("payload_len"), len(payload))
                self.assertEqual(h, v["header"])

    def test_header_layout(self):
        h = load("frames.json")[0]["header"]
        b = w.encode_header(h, 0)
        self.assertEqual(b[:3], bytes([0x58, 0x50, 2]))
        self.assertEqual(len(b), 20)

    def test_errors(self):
        for v in load("errors.json"):
            with self.subTest(v["name"]):
                data = bytes.fromhex(v["hex"])
                fn = w.decode_frame if v["kind"] == "frame" else w.serial_decode
                with self.assertRaises(w.WireError):
                    fn(data)


class EnumVectors(unittest.TestCase):
    def test_enums(self):
        vec = load("enums.json")
        self.assertEqual(vec, w.ENUMS)
        self.assertEqual(vec["zone_state"]["UNCERTAIN"], w.ZS_UNCERTAIN)
        self.assertEqual(vec["wait_reason"]["QUEUE"], w.WAIT_QUEUE)


class SerialVectors(unittest.TestCase):
    def test_serial(self):
        for v in load("serial.json"):
            with self.subTest(v["name"]):
                payload = bytes.fromhex(v["payload_hex"])
                wire = bytes.fromhex(v["wire_hex"])
                self.assertEqual(w.serial_encode(v["link_type"], v["flags"], payload), wire)
                self.assertEqual(w.serial_decode(wire), (v["link_type"], v["flags"], payload))
                self.assertEqual(wire.count(0), 1)

    def test_crc_check_value(self):
        self.assertEqual(w.crc16(b"123456789"), 0x29B1)  # CRC-16/CCITT-FALSE

    def test_cobs_roundtrip(self):
        for n in (0, 1, 253, 254, 255, 508, 600):
            for fill in (0, 1, 7):
                d = bytes([fill] * n)
                self.assertEqual(w.cobs_decode(w.cobs_encode(d)), d)


if __name__ == "__main__":
    unittest.main()
