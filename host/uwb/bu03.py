"""Stock BU03-Kit output parsers (UART2 binary frame, AT+DISTANCE text reply).

Confirmed from the legacy firmware and its report: 37-byte frame, start 0xAA,
length byte 0x23 or 0x25, version 0x01, 32 data bytes, checksum byte, end 0x55,
first four data bytes little-endian are the range slot. Everything else is
UNCONFIRMED until bench captures exist (see README.md): the unit (millimetres is
assumed), the checksum rule (sum modulo 256 over bytes 0..34 is the documented
one), the meaning of the other seven data slots, and whether slots are raw or
filtered.
"""
import re
import struct
from dataclasses import dataclass
from typing import Iterator, List, Optional

FRAME_LEN = 37
START = 0xAA
END = 0x55
VERSION = 0x01
LENGTH_BYTES = (0x23, 0x25)
N_SLOTS = 8


@dataclass(frozen=True)
class Uart2Frame:
    length_byte: int
    slots: tuple          # eight unsigned 32-bit values, units UNCONFIRMED (mm assumed)
    checksum_ok: bool     # UNCONFIRMED rule: sum(bytes[0:35]) mod 256

    @property
    def range_mm(self) -> int:
        return self.slots[0]


def checksum(frame: bytes) -> int:
    return sum(frame[:35]) & 0xFF


def parse_frame(frame: bytes) -> Optional[Uart2Frame]:
    """Parse exactly one 37-byte frame; None when the framing is wrong."""
    if len(frame) != FRAME_LEN:
        return None
    if frame[0] != START or frame[36] != END or frame[2] != VERSION:
        return None
    if frame[1] not in LENGTH_BYTES:
        return None
    slots = struct.unpack_from("<8I", frame, 3)
    return Uart2Frame(frame[1], slots, checksum(frame) == frame[35])


class Uart2Stream:
    """Incremental byte-stream parser with resynchronisation; counts bad frames."""

    def __init__(self, strict_checksum: bool = False):
        self.strict = strict_checksum
        self.buf = bytearray()
        self.bad_format = 0
        self.bad_checksum = 0
        self.frames = 0

    def feed(self, data: bytes) -> List[Uart2Frame]:
        out: List[Uart2Frame] = []
        self.buf += data
        while True:
            i = self.buf.find(bytes([START]))
            if i < 0:
                self.buf.clear()
                break
            del self.buf[:i]
            if len(self.buf) < FRAME_LEN:
                break
            f = parse_frame(bytes(self.buf[:FRAME_LEN]))
            if f is None:
                self.bad_format += 1
                del self.buf[:1]      # resync on the next 0xAA
                continue
            del self.buf[:FRAME_LEN]
            if not f.checksum_ok:
                self.bad_checksum += 1
                if self.strict:
                    continue
            self.frames += 1
            out.append(f)
        return out


_DIST = re.compile(r"\bdistance\s*[:=]\s*(-?\d+(?:\.\d+)?)", re.I)


def parse_at_distance(lines: Iterator[str]) -> Optional[float]:
    """Number from an AT+DISTANCE reply (pattern used by the legacy helper).

    The unit is UNCONFIRMED; the legacy helper prints it for comparison with a
    measured separation.
    """
    for line in lines:
        m = _DIST.search(line)
        if m:
            return float(m.group(1))
    return None
