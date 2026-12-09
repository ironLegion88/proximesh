"""Contract tests for host/uwb parsers.

Most BU03 samples below are SYNTHETIC: constructed from the format notes in the
repository, not captured from hardware. They pin the parsers' behaviour. The BU03
samples marked CAPTURED are verbatim UART2 frames and an AT+DISTANCE reply from a
stock pair on the bench (see README.md). The Qorvo samples marked CAPTURED are
verbatim stock CLI output from the bench.
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import bu03  # noqa: E402
import qorvo  # noqa: E402
import synth  # noqa: E402


def make_frame(slots, length_byte=0x25, version=0x01, bad_sum=False):
    f = bytearray([0xAA, length_byte, version])
    for s in slots + [0] * (8 - len(slots)):
        f += s.to_bytes(4, "little")
    f.append(0)
    f.append(0x55)
    f[35] = (sum(f[:35]) + (1 if bad_sum else 0)) & 0xFF
    return bytes(f)


class Bu03Uart2(unittest.TestCase):
    def test_parse_valid(self):  # synthetic frame
        f = bu03.parse_frame(make_frame([1500, 1490, 0, 0, 0, 0, 0, 0]))
        self.assertEqual(f.range_mm, 1500)
        self.assertEqual(f.slots[1], 1490)
        self.assertTrue(f.checksum_ok)

    def test_both_length_bytes(self):
        for lb in (0x23, 0x25):
            self.assertIsNotNone(bu03.parse_frame(make_frame([1000], length_byte=lb)))
        self.assertIsNone(bu03.parse_frame(make_frame([1000], length_byte=0x24)))

    def test_rejects_malformed(self):
        good = make_frame([1000])
        self.assertIsNone(bu03.parse_frame(good[:-1]))
        self.assertIsNone(bu03.parse_frame(good + b"\x00"))
        self.assertIsNone(bu03.parse_frame(bytes([0x00]) + good[1:]))
        self.assertIsNone(bu03.parse_frame(good[:36] + b"\x54"))
        self.assertIsNone(bu03.parse_frame(make_frame([1000], version=2)))

    def test_checksum_flag(self):
        f = bu03.parse_frame(make_frame([1000], bad_sum=True))
        self.assertFalse(f.checksum_ok)

    def test_stream_resync(self):
        s = bu03.Uart2Stream()
        stream = b"\x01\x02\xAA\x99" + make_frame([1200]) + b"\xAA" + make_frame([1300]) + make_frame([1400])
        out = s.feed(stream[:20]) + s.feed(stream[20:50]) + s.feed(stream[50:])
        self.assertEqual([f.range_mm for f in out], [1200, 1300, 1400])
        self.assertGreaterEqual(s.bad_format, 1)

    def test_strict_checksum_drops(self):
        s = bu03.Uart2Stream(strict_checksum=True)
        out = s.feed(make_frame([1000], bad_sum=True) + make_frame([1100]))
        self.assertEqual([f.range_mm for f in out], [1100])
        self.assertEqual(s.bad_checksum, 1)

    def test_fuzz_never_raises(self):
        rng = random.Random(5)
        s = bu03.Uart2Stream()
        for _ in range(300):
            s.feed(bytes(rng.randrange(256) for _ in range(rng.randrange(1, 80))))
        out = s.feed(make_frame([4242]))
        self.assertEqual(out[-1].range_mm, 4242)

    def test_at_distance(self):  # synthetic reply text
        self.assertEqual(bu03.parse_at_distance(iter(["OK", "distance: 1.234"])), 1.234)
        self.assertEqual(bu03.parse_at_distance(iter(["Distance=-3"])), -3.0)
        self.assertIsNone(bu03.parse_at_distance(iter(["OK", "IIC Error 3"])))


class Bu03Captured(unittest.TestCase):
    # CAPTURED: five consecutive UART2 frames from a stock anchor (firmware V1.0.0, Rate 1)
    # ranging one tag about 0.9 m away, read by the car Glyph on GPIO44.
    FRAMES = [
        "aa 25 01 7a 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 4d 55",
        "aa 25 01 8e 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 61 55",
        "aa 25 01 84 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 57 55",
        "aa 25 01 c0 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 93 55",
        "aa 25 01 ac 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 7f 55",
    ]
    RANGES_MM = [890, 910, 900, 960, 940]

    def test_frames(self):
        for hexs, mm in zip(self.FRAMES, self.RANGES_MM):
            f = bu03.parse_frame(bytes.fromhex(hexs))
            self.assertIsNotNone(f)
            self.assertTrue(f.checksum_ok)  # the documented rule holds on real frames
            self.assertEqual(f.length_byte, 0x25)
            self.assertEqual(f.range_mm, mm)
            self.assertEqual(f.slots[1:], (0,) * 7)  # one tag: the other slots stay zero

    def test_strict_stream(self):
        s = bu03.Uart2Stream(strict_checksum=True)
        out = s.feed(b"".join(bytes.fromhex(h) for h in self.FRAMES))
        self.assertEqual([f.range_mm for f in out], self.RANGES_MM)

    def test_at_distance_reply(self):
        # CAPTURED: AT+DISTANCE on the anchor of the same pair, in metres
        self.assertEqual(bu03.parse_at_distance(iter(["distance: 0.909929", "OK"])), 0.909929)


class QorvoCli(unittest.TestCase):
    # CAPTURED: stock CLI 1.1.0, one initiator and three responders, raw line endings kept.
    BLOCK = ('SESSION_INFO_NTF: {session_handle=1, sequence_number=5, block_index=5, n_measurements=3\r\r\n'
             '\r [mac_address=0x0001, status="SUCCESS", distance[cm]=104];\r\r\n'
             '\r [mac_address=0x0002, status="SUCCESS", distance[cm]=108];\r\r\n'
             '\r [mac_address=0x0003, status="SUCCESS", distance[cm]=364]}\r\r\n')
    # CAPTURED: first block after start, before the peers answered.
    NO_RANGE = ('SESSION_INFO_NTF: {session_handle=1, sequence_number=0, block_index=0, n_measurements=3\r\r\n'
                '\r [mac_address=0x0001, status="Unknown"];\r\r\n'
                '\r [mac_address=0x0002, status="SUCCESS", distance[cm]=2147483647];\r\r\n'
                '\r [mac_address=0x0003, status="SUCCESS", distance[cm]=2147483647]}\r\r\n')
    # CAPTURED: session start on a responder.
    STATUS = ('SESSION_STATUS_NTF: {state="INIT", reason="State change with session management commands"}\r\n'
              'SESSION_STATUS_NTF: {state="ACTIVE", reason="State change with session management commands"}\r\n')

    def test_block(self):
        r = qorvo.QorvoStream().feed(self.BLOCK)
        self.assertEqual([(x.block, x.peer, x.distance_cm) for x in r], [(5, 1, 104), (5, 2, 108), (5, 3, 364)])
        self.assertTrue(all(x.ok for x in r))
        self.assertEqual(r[0].range_mm, 1040)

    def test_no_range_is_not_ok(self):
        r = qorvo.parse_text(self.NO_RANGE)
        self.assertEqual([(x.peer, x.status, x.distance_cm) for x in r],
                         [(1, "Unknown", None), (2, "SUCCESS", 2147483647), (3, "SUCCESS", 2147483647)])
        self.assertFalse(any(x.ok for x in r))
        self.assertEqual([x.range_mm for x in r], [None, None, None])

    def test_any_chunking(self):
        s = qorvo.QorvoStream()
        text = self.STATUS + self.NO_RANGE + self.BLOCK
        out = []
        for ch in text:
            out += s.feed(ch)
        self.assertEqual(out, qorvo.parse_text(text))
        self.assertEqual(len(out), 6)
        self.assertEqual(s.feed(""), [])

    def test_status_lines_ignored(self):
        self.assertEqual(qorvo.parse_text(self.STATUS), [])
        r = qorvo.parse_text(self.BLOCK.replace("\r [mac_address=0x0002", self.STATUS + "\r [mac_address=0x0002"))
        self.assertEqual([x.peer for x in r], [1, 2, 3])  # SYNTHETIC: a status line inside a block

    def test_cut_block_dropped(self):
        s = qorvo.QorvoStream()
        cut = self.BLOCK.split("\r [mac_address=0x0003")[0]  # SYNTHETIC: header plus two peers, no close
        r = s.feed(cut + self.BLOCK.replace("block_index=5", "block_index=6"))
        self.assertEqual([(x.block, x.peer) for x in r], [(6, 1), (6, 2), (6, 3)])
        self.assertEqual(s.cut_blocks, 1)
        self.assertEqual(s.count_mismatch, 0)

    def test_count_mismatch(self):
        s = qorvo.QorvoStream()
        r = s.feed(self.BLOCK.replace("n_measurements=3", "n_measurements=4"))  # SYNTHETIC
        self.assertEqual(len(r), 3)
        self.assertEqual(s.count_mismatch, 1)

    def test_rejects_other_lines(self):
        for line in ("", "ok", "STAT", "{not json", "block_index=3 garbage", " [mac_address=0x0001, status=\"SUCCESS\", distance[cm]=5]}"):
            self.assertEqual(qorvo.parse_text(line), [])


class Synth(unittest.TestCase):
    def test_reproducible_and_labelled(self):
        h1, r1 = synth.multilat(random.Random(3), 50, 0.05, 0.1, 0.1, 0.3, 1.0)
        h2, r2 = synth.multilat(random.Random(3), 50, 0.05, 0.1, 0.1, 0.3, 1.0)
        self.assertEqual(r1, r2)

    def test_dropouts_and_positive_bias(self):
        _, rows = synth.multilat(random.Random(1), 400, 0.0, 0.5, 0.2, 0.5, 1.0)
        self.assertLess(len(rows), 400 * 3)
        errs = []
        for t, i, r, x, y in rows:
            ax, ay, az = synth.ANCHORS[i]
            true = ((x / 1000 - ax) ** 2 + (y / 1000 - ay) ** 2 + (az - synth.TAG_Z) ** 2) ** 0.5
            errs.append(r / 1000 - true)
        self.assertGreaterEqual(min(errs), -0.002)       # sigma 0: never shorter than truth
        self.assertGreater(max(errs), 0.4)               # some NLOS bias present


if __name__ == "__main__":
    unittest.main()
