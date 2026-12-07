"""JSONL recorder: one envelope per line, flushed on every event."""
from __future__ import annotations

import json
from pathlib import Path


class Recorder:
    def __init__(self, directory: str | Path, session_id: str):
        self.path = Path(directory) / f"events-{session_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.path, "a", encoding="utf-8")
        self.count = 0

    def write(self, event: dict) -> None:
        self._f.write(json.dumps(event, separators=(",", ":"), ensure_ascii=False) + "\n")
        self._f.flush()
        self.count += 1

    def close(self) -> None:
        self._f.close()
