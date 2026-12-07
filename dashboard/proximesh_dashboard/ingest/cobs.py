"""COBS decoding and 0x00-delimited frame splitting (encode is for tests and loopback)."""
from __future__ import annotations


class CobsError(ValueError):
    pass


def encode(data: bytes) -> bytes:
    out, block, code = bytearray(), bytearray(), 1
    for b in data:
        if b == 0:
            out.append(code); out += block; block.clear(); code = 1
        else:
            block.append(b); code += 1
            if code == 0xFF:
                out.append(code); out += block; block.clear(); code = 1
    out.append(code); out += block
    return bytes(out)


def decode(frame: bytes) -> bytes:
    out, i, n = bytearray(), 0, len(frame)
    while i < n:
        code = frame[i]
        if code == 0:
            raise CobsError("zero byte inside frame")
        end = i + code
        if end > n:
            raise CobsError("block overruns frame")
        out += frame[i + 1:end]
        i = end
        if code != 0xFF and i < n:
            out.append(0)
    return bytes(out)


class FrameSplitter:
    """Accumulates stream bytes and yields complete (still COBS-encoded) frames."""

    def __init__(self, max_frame: int = 1024):
        self.buf, self.max_frame, self.overflows = bytearray(), max_frame, 0

    def feed(self, data: bytes):
        for b in data:
            if b == 0:
                if self.buf:
                    yield bytes(self.buf)
                self.buf.clear()
            else:
                self.buf.append(b)
                if len(self.buf) > self.max_frame:   # runaway frame: drop, resync on next 0x00
                    self.buf.clear(); self.overflows += 1
