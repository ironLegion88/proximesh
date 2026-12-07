#!/usr/bin/env python3
"""Keeps src/pm_wire.[ch] identical to the canonical codec in protocol/pm_wire.

    python tools/sync_pm_wire.py          copy the canonical sources into src/
    python tools/sync_pm_wire.py --check  exit 1 if they differ (line endings ignored)

An Arduino library must be self-contained, so the codec is vendored rather than referenced across the
repository. The copy is never edited by hand.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIB_SRC = HERE.parent / "src"
CANON = HERE.parents[2] / "protocol" / "pm_wire"
FILES = [(CANON / "include" / "pm_wire.h", LIB_SRC / "pm_wire.h"),
         (CANON / "src" / "pm_wire.c", LIB_SRC / "pm_wire.c")]


def norm(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n")


def main() -> int:
    check = "--check" in sys.argv[1:]
    bad = 0
    for src, dst in FILES:
        want = norm(src.read_bytes())
        have = norm(dst.read_bytes()) if dst.exists() else None
        if have == want:
            continue
        bad += 1
        if check:
            print("differs: %s" % dst.name)
        else:
            dst.write_bytes(src.read_bytes())
            print("updated: %s" % dst.name)
    if check and bad:
        print("run tools/sync_pm_wire.py to refresh the vendored codec")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
