"""Run: python -m proximesh_dashboard --mock   (or --serial COMx --decoder pm-wire)."""
from __future__ import annotations

import argparse
import datetime as dt

import uvicorn

from .app import create_app
from .calibrate import Calibrator
from .commands import CommandService, SharedSerial, pin_from
from .config import load_arena
from .events import EventFactory
from .ingest.base import load_decoder
from .ingest.mock import MockSource
from .ingest.serial_source import ReadOnlyStream, SerialSource
from .recorder import Recorder
from .rerun_sink import RerunSink, load_rerun


def main(argv=None):
    ap = argparse.ArgumentParser(description="ProxiMesh dashboard: observer, PIN-gated bridge commands and calibrators")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--mock", action="store_true", help="seeded demonstration scenario")
    src.add_argument("--serial", metavar="PORT", help="bridge node serial port (records in; PIN-gated commands out)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--arena", metavar="FILE",
                    help="arena geometry JSON for the map (anchors, zone, route); see arena.example.json")
    ap.add_argument("--decoder", default="pm-wire", help="pm-wire or none (keeps raw bytes)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--speed", type=float, default=1.0, help="mock playback speed")
    ap.add_argument("--no-loop", action="store_true", help="play the mock scenario once")
    ap.add_argument("--record-dir", default="recordings")
    rr = ap.add_mutually_exclusive_group()
    rr.add_argument("--rerun-save", metavar="FILE.rrd", help="also record to a Rerun file (needs rerun-sdk)")
    rr.add_argument("--rerun-spawn", action="store_true", help="also stream to a spawned Rerun viewer")
    rr.add_argument("--rerun-connect", metavar="URL", help="also stream to a running Rerun viewer, e.g. rerun+http://127.0.0.1:9876/proxy")
    ap.add_argument("--pin", help="operator PIN for bridge commands and the calibrators (or PROXIMESH_PIN); both are off without one")
    ap.add_argument("--tag-port", help="Qorvo tag serial port for the anchor calibrator (opened only when the page connects)")
    ap.add_argument("--car-port", help="car USB serial port for the lane-reference calibrator (opened only when the page connects)")
    ap.add_argument("--cal-config", help="node config JSON the anchor calibrator starts from (default: the example config)")
    ap.add_argument("--host", default="127.0.0.1", help="listen address; 0.0.0.0 lets a tablet on the same network connect")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args(argv)
    if a.arena:
        load_arena(a.arena)

    pin, commands = pin_from(a.pin), None
    session = "L-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if a.mock:
        source = MockSource(a.seed, a.speed, loop=not a.no_loop)
        factory, banner = EventFactory(session, "MOCK", "mock"), "MOCK DATA - interface test only"
    else:
        shared = SharedSerial(a.serial, a.baud)   # the reader opens it; command frames are written to the same port
        source = SerialSource(lambda: ReadOnlyStream(shared.open()), load_decoder(a.decoder), stop_on_eof=False)
        commands = CommandService(shared.write, pin)
        factory, banner = EventFactory(session, "LIVE_HARDWARE", a.decoder), ""
    sink = None
    if a.rerun_save or a.rerun_spawn or a.rerun_connect:
        try:
            sink = RerunSink(load_rerun(), save=a.rerun_save, spawn=a.rerun_spawn, connect=a.rerun_connect)
        except RuntimeError as exc:
            ap.error(str(exc))
    app = create_app(source, factory, Recorder(a.record_dir, session), banner=banner, rerun=sink,
                     commands=commands, record_dir=a.record_dir,
                     calibrator=Calibrator(pin, a.tag_port, a.car_port, exclude=[a.serial], config_path=a.cal_config,
                                           enabled=not a.mock))
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
