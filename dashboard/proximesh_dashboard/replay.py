"""Replay of recorded JSONL sessions (the recorder's format), one session per browser connection.

A replay never touches live ingest: each replaying client gets its own `DashboardState`, fed from the
file on a loop at its own clock, so other clients stay live. Replayed events carry their original
provenance plus `provenance.replay` (run id, file), which is what the RECORDED band shows.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import time
from pathlib import Path

from .model import DashboardState

SAMPLES = Path(__file__).parent / "samples"
SAMPLE_NAME = "sample-mock.jsonl"
HOLD_MS = 1500        # pause after the last event before the loop restarts
MIN_EVENTS = 10       # a file with fewer events is not offered as the default


def _events(path: Path):
    """Valid events of a recording in file order; blank or damaged lines are skipped."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
                e["time"]["host_rx_mono_ns"]
                e["type"]
            except (ValueError, KeyError, TypeError):
                continue
            yield e


def load_events(path: Path) -> list[dict]:
    """Parse a recording. Sorted by host receive time."""
    out = list(_events(path))
    out.sort(key=lambda e: e["time"]["host_rx_mono_ns"])
    return out


def has_events(path: Path, n: int) -> bool:
    """True when the recording holds at least n valid events; reads only as far as it needs to."""
    return sum(1 for _ in itertools.islice(_events(path), n)) >= n


class Catalog:
    """The recordings a client may replay: the record directory plus the bundled MOCK sample."""

    def __init__(self, record_dir=None, active=None, samples: Path = SAMPLES):
        self.record_dir = Path(record_dir) if record_dir else None
        self.active = Path(active).name if active else None   # file the live recorder is writing
        self.samples = samples

    def _files(self) -> list[Path]:
        files = []
        if self.record_dir and self.record_dir.is_dir():
            files = [p for p in self.record_dir.glob("*.jsonl") if p.is_file()]
            files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        sample = self.samples / SAMPLE_NAME
        if sample.is_file() and all(p.name != SAMPLE_NAME for p in files):
            files.append(sample)
        return files

    def list(self) -> list[dict]:
        return [{"file": p.name, "size": p.stat().st_size, "mtime": p.stat().st_mtime,
                 "live": p.name == self.active, "sample": p.parent == self.samples}
                for p in self._files()]

    def resolve(self, name: str | None) -> Path | None:
        """Path for a listed file name; anything else (paths, traversal, unknown) gives None."""
        if not name:
            return None
        for p in self._files():
            if p.name == name:
                return p
        return None

    def default(self) -> Path | None:
        """Newest recording in the record directory (not the file being written), else the sample."""
        for p in self._files():
            if p.parent != self.samples and p.name != self.active and p.stat().st_size > 0:
                if has_events(p, MIN_EVENTS):
                    return p
        return self.resolve(SAMPLE_NAME)


class ReplaySession:
    def __init__(self, path: Path, speed: float = 1.0, loop: bool = True, clock=time.monotonic):
        self.events = load_events(path)
        if not self.events:
            raise ValueError(f"{path.name}: no events")
        t0 = self.events[0]["time"]["host_rx_mono_ns"]
        self.offsets_ms = [(e["time"]["host_rx_mono_ns"] - t0) / 1e6 for e in self.events]
        self.duration_ms = self.offsets_ms[-1] + HOLD_MS
        first = self.events[0]
        self.file = path.name
        self.run_id = first.get("run_id") or first.get("session_id") or path.stem
        self.origin = (first.get("provenance") or {}).get("origin")
        self.speed, self.loop, self.clock = speed, loop, clock
        self._start = clock()
        self._cycle, self._state, self._next = -1, DashboardState(), 0

    def _feed(self, i: int) -> dict:
        e = self.events[i]
        prov = dict(e.get("provenance") or {})
        prov["replay"] = {"run_id": self.run_id, "file": self.file, "origin": prov.get("origin")}
        return {**e, "provenance": prov,
                "time": {**e["time"], "host_rx_mono_ns": int(self.offsets_ms[i] * 1e6)}}

    def snapshot(self) -> dict:
        elapsed = (self.clock() - self._start) * 1000 * self.speed
        if self.loop:
            cycle, pos = divmod(elapsed, self.duration_ms)
        else:
            cycle, pos = 0, min(elapsed, self.duration_ms)
        if cycle != self._cycle:
            self._cycle, self._state, self._next = cycle, DashboardState(), 0
        while self._next < len(self.events) and self.offsets_ms[self._next] <= pos:
            self._state.ingest(self._feed(self._next))
            self._next += 1
        s = self._state.snapshot(pos)
        s.update({"banner": "", "session_id": self.run_id, "recording": None, "mode": "replay",
                  "replay": {"file": self.file, "run_id": self.run_id, "origin": self.origin,
                             "speed": self.speed, "loop": self.loop, "position_ms": round(pos),
                             "duration_ms": round(self.duration_ms), "cycle": int(cycle)}})
        return s


async def serve_replay(sock, session: ReplaySession, period_s: float) -> None:
    while True:
        await sock.send_json(session.snapshot())
        await asyncio.sleep(period_s)
