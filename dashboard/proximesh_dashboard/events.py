"""Build `proximesh.event/1` envelopes around decoded or scripted drafts.

A draft is `{type, payload, source?, quality?, age_reported_ms?}`. The host adds
metadata only and never rewrites source fields (IF-EVENT-EVIDENCE 4.1).
"""
from __future__ import annotations

import datetime as _dt


class EventFactory:
    def __init__(self, session_id: str, origin: str, adapter: str, derivation: str = "RAW",
                 sim: dict | None = None):
        self.session_id, self.origin, self.adapter = session_id, origin, adapter
        self.derivation, self.sim = derivation, sim
        self.host_seq = 0

    def make(self, draft: dict, mono_ns: int, wall: _dt.datetime | None = None) -> dict:
        self.host_seq += 1
        wall = wall or _dt.datetime.now(_dt.timezone.utc)
        src = dict(draft.get("source") or {})
        src.setdefault("node_id", None)
        src.setdefault("role", None)
        # hops: the frame header's hop_count when the decoder had one (0 = heard directly from the origin)
        src["via"] = {"gateway": None, "adapter": self.adapter, "hops": src.pop("hop_count", None)}
        return {
            "schema": "proximesh.event/1", "schema_minor": 0,
            "event_id": f"{self.session_id}:{self.host_seq:09d}",
            "session_id": self.session_id, "run_id": None, "host_seq": self.host_seq,
            "type": draft["type"], "source": src,
            "provenance": {"origin": self.origin, "derivation": self.derivation,
                           "derived_by": None, "derived_from": None, "sim": self.sim, "replay": None},
            "time": {"host_rx_mono_ns": mono_ns,
                     "host_rx_wall": wall.isoformat().replace("+00:00", "Z"),
                     "age_reported_ms": draft.get("age_reported_ms"),
                     "age_basis": "ACQUISITION" if draft.get("age_reported_ms") is not None else "UNKNOWN"},
            "quality": draft.get("quality") or {"status": "VALID"},
            "payload": draft.get("payload") or {},
        }
