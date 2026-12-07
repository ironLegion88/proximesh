"""COBS frame reader for the bridge node's USB serial stream. Receive-only by construction."""
from __future__ import annotations

import asyncio
from typing import Callable

from . import cobs
from .base import FrameDecoder


class ReadOnlyStream:
    """Wraps a byte stream and exposes only `read` and `close`: there is no write path to the mesh."""

    def __init__(self, stream):
        self._s = stream

    def read(self, n: int) -> bytes:
        return self._s.read(n)

    def close(self) -> None:
        close = getattr(self._s, "close", None)
        if close:
            close()


def open_serial(port: str, baud: int = 115200) -> ReadOnlyStream:
    import serial  # pyserial; imported lazily so tests and the mock need no port
    return ReadOnlyStream(serial.Serial(port, baud, timeout=0.2))


class SerialSource:
    def __init__(self, opener: Callable[[], ReadOnlyStream], decoder: FrameDecoder,
                 stop_on_eof: bool = True, chunk: int = 256):
        self.opener, self.decoder, self.stop_on_eof, self.chunk = opener, decoder, stop_on_eof, chunk
        self.stats = {"frames": 0, "cobs_errors": 0, "overflows": 0}

    async def events(self):
        stream = self.opener()
        splitter = cobs.FrameSplitter()
        try:
            while True:
                data = await asyncio.to_thread(stream.read, self.chunk)
                if not data:
                    if self.stop_on_eof:
                        return
                    continue
                for frame in splitter.feed(data):
                    for draft in self._decode(frame):
                        yield draft
                self.stats["overflows"] = splitter.overflows
        finally:
            stream.close()

    def _decode(self, frame: bytes) -> list[dict]:
        try:
            payload = cobs.decode(frame)
        except cobs.CobsError as e:
            self.stats["cobs_errors"] += 1
            return [{"type": "ingest.invalid", "quality": {"status": "INVALID"},
                     "payload": {"reason": "COBS", "detail": str(e), "raw_hex": frame.hex()}}]
        self.stats["frames"] += 1
        return self.decoder.decode(payload)
