"""Adapter interfaces between the transport and the dashboard.

`FrameDecoder` is the seam for the protocol workstream's wire codec
(`protocol/python/pm_wire.py`, issue #15): it turns one decoded frame payload
into draft events. `EventSource` is anything that yields drafts (mock feed,
serial reader, replay). Nothing in this package can write to the mesh.
"""
from __future__ import annotations

from typing import AsyncIterator, Protocol


class FrameDecoder(Protocol):
    name: str

    def decode(self, payload: bytes) -> list[dict]:
        """Return draft events `{type, payload, source?, quality?, age_reported_ms?}`."""


class EventSource(Protocol):
    def events(self) -> AsyncIterator[dict]:
        """Yield draft events until exhausted or cancelled."""


class UnavailableDecoder:
    """Used until the wire codec lands: keeps the raw bytes as `ingest.invalid`, never drops silently."""
    name = "unavailable"

    def decode(self, payload: bytes) -> list[dict]:
        return [{"type": "ingest.invalid",
                 "payload": {"reason": "NO_DECODER", "raw_hex": payload.hex(), "len": len(payload)},
                 "quality": {"status": "INVALID"}}]


def load_decoder(name: str) -> FrameDecoder:
    if name == "none":
        return UnavailableDecoder()
    if name == "pm-wire":
        # Plugs in here once protocol/python/pm_wire.py exists (issue #15).
        raise RuntimeError("the pm-wire adapter is not available yet (waiting for issue #15)")
    raise ValueError(f"unknown decoder {name!r}")
