"""Contract tests for host/uwb parsers.

Every sample below is SYNTHETIC: constructed from the format notes in the
repository, not captured from hardware. They pin the parsers' behaviour; they do
not confirm the real vendor formats (see README.md, UNCONFIRMED list).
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


class QorvoProvisional(unittest.TestCase):
    # Synthetic lines in PROVISIONAL (UNCONFIRMED) grammars.
    A = ('SESSION_INFO_NTF: {session_handle=1, sequence_number=7, block_index=12, n_measurements=2, '
         'measurements=[{mac_address=0x0001, status="SUCCESS", distance[cm]=152}, '
         '{mac_address=0x0002, status="RX_TIMEOUT", distance[cm]=0}]}')
    B = 'JS0042{"Block":13,"results":[{"Addr":"0x0003","Status":"Ok","D_cm":210}]}'

    def test_grammar_a(self):
        r = qorvo.parse_line(self.A)
        self.assertEqual(len(r), 2)
        self.assertEqual((r[0].block, r[0].peer, r[0].distance_cm), (12, 1, 152))
        self.assertTrue(r[0].ok)
        self.assertEqual(r[0].range_mm, 1520)
        self.assertFalse(r[1].ok)

    def test_grammar_b(self):
        r = qorvo.parse_line(self.B)
        self.assertEqual((r[0].block, r[0].peer, r[0].distance_cm), (13, 3, 210))
        self.assertTrue(r[0].ok)

    def test_rejects_other_lines(self):
        for line in ("", "stat: ok", "{not json", '{"Block": 1}', "block_index=3 garbage"):
            self.assertEqual(qorvo.parse_line(line), [])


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
