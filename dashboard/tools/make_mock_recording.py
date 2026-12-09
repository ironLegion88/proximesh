"""Write the bundled MOCK sample recording from the seeded mock scenario (no real-time wait).

Run from dashboard/:  python tools/make_mock_recording.py
Output: proximesh_dashboard/samples/sample-mock.jsonl. Every event has origin MOCK.
"""
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from proximesh_dashboard.events import EventFactory       # noqa: E402
from proximesh_dashboard.ingest.mock import build_scenario  # noqa: E402

RUN_ID = "MOCK-SAMPLE"
OUT = HERE.parent / "proximesh_dashboard" / "samples" / "sample-mock.jsonl"


def main() -> None:
    factory = EventFactory("S-" + RUN_ID, "MOCK", "mock")
    wall0 = dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for t_ms, draft in build_scenario(seed=1):
            ev = factory.make(draft, int(t_ms * 1e6), wall0 + dt.timedelta(milliseconds=t_ms))
            ev["run_id"] = RUN_ID
            f.write(json.dumps(ev, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
