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


class MessageVectors(unittest.TestCase):
    def test_messages(self):
        vecs = load("messages.json")
        self.assertGreaterEqual(len(vecs), 15)
        for v in vecs:
            with self.subTest(v["name"]):
                payload = bytes.fromhex(v["payload_hex"])
                self.assertEqual(w.MESSAGES[v["msg"]][0], v["type"])
                self.assertEqual(w.encode_message(v["msg"], v["fields"]), payload)
                self.assertEqual(w.decode_message(v["msg"], payload), v["fields"])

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
