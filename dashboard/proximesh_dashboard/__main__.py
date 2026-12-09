"""Run: python -m proximesh_dashboard --mock   (or --serial COMx --decoder pm-wire)."""
from __future__ import annotations

import argparse
import datetime as dt

import uvicorn

from .app import create_app
from .events import EventFactory
from .ingest.base import load_decoder
from .ingest.mock import MockSource
from .ingest.serial_source import SerialSource, open_serial
from .recorder import Recorder
from .rerun_sink import RerunSink, load_rerun


def main(argv=None):
    ap = argparse.ArgumentParser(description="Observer-only ProxiMesh dashboard")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--mock", action="store_true", help="seeded demonstration scenario")
    src.add_argument("--serial", metavar="PORT", help="bridge node serial port (receive-only)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--decoder", default="pm-wire", help="pm-wire or none (keeps raw bytes)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--speed", type=float, default=1.0, help="mock playback speed")
    ap.add_argument("--no-loop", action="store_true", help="play the mock scenario once")
    ap.add_argument("--record-dir", default="recordings")
    rr = ap.add_mutually_exclusive_group()
    rr.add_argument("--rerun-save", metavar="FILE.rrd", help="also record to a Rerun file (needs rerun-sdk)")
    rr.add_argument("--rerun-spawn", action="store_true", help="also stream to a spawned Rerun viewer")
    rr.add_argument("--rerun-connect", metavar="URL", help="also stream to a running Rerun viewer, e.g. rerun+http://127.0.0.1:9876/proxy")
    ap.add_argument("--host", default="127.0.0.1", help="listen address; 0.0.0.0 lets a tablet on the same network connect")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args(argv)

    session = "L-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if a.mock:
        source = MockSource(a.seed, a.speed, loop=not a.no_loop)
        factory, banner = EventFactory(session, "MOCK", "mock"), "MOCK DATA - interface test only"
    else:
        source = SerialSource(lambda: open_serial(a.serial, a.baud), load_decoder(a.decoder), stop_on_eof=False)
        factory, banner = EventFactory(session, "LIVE_HARDWARE", a.decoder), ""
    sink = None
    if a.rerun_save or a.rerun_spawn or a.rerun_connect:
        try:
            sink = RerunSink(load_rerun(), save=a.rerun_save, spawn=a.rerun_spawn, connect=a.rerun_connect)
        except RuntimeError as exc:
            ap.error(str(exc))
    app = create_app(source, factory, Recorder(a.record_dir, session), banner=banner, rerun=sink,
                     record_dir=a.record_dir)
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
