"""CLI: python -m proximesh_sim list | build | run <scenario|all> [--seed N]"""
from __future__ import annotations

import argparse
import os
import sys
import time

from . import core
from .scenarios import SCENARIOS, module, run as run_scenario
from .trace import write, write_index

SIM_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(os.path.dirname(SIM_DIR), "sim-view", "data")
OUT_DIR = os.path.join(SIM_DIR, "out")
NOTE = "Every trace is SIMULATED or ILLUSTRATIVE; nothing it writes is a measurement."


def main(argv=None):
    ap = argparse.ArgumentParser(prog="proximesh_sim", description="ProxiMesh scenario simulator. " + NOTE)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list the scenarios")
    b = sub.add_parser("build", help="compile core/coord into build/ for the SIMULATED scenarios")
    b.add_argument("--cc", default=None, help="C compiler (default: $CC or gcc)")
    r = sub.add_parser("run", help="run scenarios and write their traces")
    r.add_argument("scenario", help="scenario id or 'all'")
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--data", default=DATA_DIR, help="viewer data folder (default: presentation/sim-view/data)")
    r.add_argument("--out", default=OUT_DIR, help="JSON output folder (default: presentation/sim/out)")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for sid, (_, desc) in SCENARIOS.items():
            print("%-16s %s" % (sid, desc))
        return 0
    if a.cmd == "build":
        path = core.build(a.cc)
        print("built %s (core %s)" % (os.path.relpath(path, SIM_DIR), core.build_info().get("core_rev")))
        return 0
    names = list(SCENARIOS) if a.scenario == "all" else [a.scenario]
    for sid in names:
        if sid not in SCENARIOS:
            print("unknown scenario %r; try: python -m proximesh_sim list" % sid, file=sys.stderr)
            return 2
    for sid in names:
        t0 = time.time()
        tr = run_scenario(sid, a.seed)
        size = write(tr, a.data, a.out)
        print("%-16s %-12s seed %d  %6.1f kB  %d events  %d messages  %.1f s" % (
            sid, tr["label"], a.seed, size / 1024.0, len(tr["events"]), len(tr["messages"]), time.time() - t0))
        for s in tr["metrics"]["summary"]:
            print("    %-44s %s" % (s["label"], s["value"]))
    write_index(list(SCENARIOS), a.data, {sid: module(sid).TITLE for sid in SCENARIOS})
    print(NOTE)
    return 0
