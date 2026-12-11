"""FastAPI app: pumps an event source into recorder + state model and serves the browser UI.

Observer by default: reads only. The only write paths are the PIN-gated, allow-listed bridge commands
(`commands.py`) and the calibrators (`calibrate/`), both off without a PIN and a serial port.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .commands import CommandService
from .config import ARENA
from .events import EventFactory
from .model import DashboardState
from .replay import Catalog, ReplaySession, serve_replay

STATIC = Path(__file__).parent / "static"
PRESENTATION = Path(__file__).resolve().parents[2] / "presentation"   # shared presentation style (tokens, fonts, assets)
PUSH_PERIOD_S = 0.2


def create_app(source, factory: EventFactory, recorder=None, state: DashboardState | None = None,
               clock_ns=time.monotonic_ns, banner: str = "", rerun=None, commands: CommandService | None = None,
               calibrator=None, record_dir=None, presentation_dir: Path = PRESENTATION) -> FastAPI:
    state = state or DashboardState()
    catalog = Catalog(record_dir or (recorder.path.parent if recorder else None),
                      recorder.path if recorder else None)
    commands = commands or CommandService()   # no bridge: listed as disabled, /api/cmd answers 503

    def emit(draft):
        ev = factory.make(draft, clock_ns())
        if recorder:
            recorder.write(ev)
        state.ingest(ev)
        return ev

    commands.emit = emit

    async def pump():
        async for draft in source.events():
            commands.on_draft(draft)
            ev = emit(draft)
            if rerun:
                rerun.write(ev)   # non-blocking; the sink disables itself on failure

    @contextlib.asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(pump())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        if recorder:
            recorder.close()
        if rerun:
            rerun.close()

    app = FastAPI(title="ProxiMesh observer dashboard", lifespan=lifespan)
    app.state.model = state
    app.include_router(commands.router())
    if calibrator is not None:
        app.include_router(calibrator.router())

    def snap():
        s = state.snapshot(clock_ns() / 1e6)
        s["banner"] = banner
        s["session_id"] = factory.session_id
        s["recording"] = getattr(recorder, "path", None) and recorder.path.name
        s["commands"] = commands.recent()
        return s

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/config")
    def config():
        return ARENA

    @app.get("/api/snapshot")
    def snapshot():
        return snap()

    @app.get("/api/recordings")
    def recordings():
        d = catalog.default()
        return {"default": d.name if d else None, "files": catalog.list()}

    @app.get("/tokens.css")
    def tokens():
        return FileResponse(presentation_dir / "tokens.css", media_type="text/css")

    @app.get("/fonts.css")
    def fonts():
        return FileResponse(presentation_dir / "fonts.css", media_type="text/css")

    def open_replay(rec, speed):
        path = catalog.resolve(rec) if rec else catalog.default()
        if path is None:
            raise ValueError("no such recording")
        return ReplaySession(path, speed=speed)

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        try:
            if sock.query_params.get("mode") == "replay":   # this client only; live ingest is untouched
                try:
                    speed = float(sock.query_params.get("speed") or 1)
                    # Parsing a large recording takes seconds: off the event loop, so live serving continues.
                    session = await asyncio.to_thread(open_replay, sock.query_params.get("rec"),
                                                      min(max(speed, 0.1), 8.0))
                except ValueError as exc:
                    await sock.send_json({"replay_error": str(exc)})
                else:
                    await serve_replay(sock, session, PUSH_PERIOD_S)
                    return
            while True:   # receive-only server push; client messages are ignored
                await sock.send_json(snap())
                await asyncio.sleep(PUSH_PERIOD_S)
        except (WebSocketDisconnect, RuntimeError):
            pass

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    if (presentation_dir / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=presentation_dir / "assets"), name="assets")
    return app
