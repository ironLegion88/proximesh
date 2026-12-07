"""FastAPI app: pumps an event source into recorder + state model and serves the browser UI.

Observer-only: GET and WebSocket routes only, and nothing here writes to a source.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import ARENA
from .events import EventFactory
from .model import DashboardState

STATIC = Path(__file__).parent / "static"
PUSH_PERIOD_S = 0.2


def create_app(source, factory: EventFactory, recorder=None, state: DashboardState | None = None,
               clock_ns=time.monotonic_ns, banner: str = "") -> FastAPI:
    state = state or DashboardState()

    async def pump():
        async for draft in source.events():
            ev = factory.make(draft, clock_ns())
            if recorder:
                recorder.write(ev)
            state.ingest(ev)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(pump())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        if recorder:
            recorder.close()

    app = FastAPI(title="ProxiMesh observer dashboard", lifespan=lifespan)
    app.state.model = state

    def snap():
        s = state.snapshot(clock_ns() / 1e6)
        s["banner"] = banner
        s["session_id"] = factory.session_id
        s["recording"] = getattr(recorder, "path", None) and recorder.path.name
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

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        try:
            while True:   # receive-only server push; client messages are ignored
                await sock.send_json(snap())
                await asyncio.sleep(PUSH_PERIOD_S)
        except (WebSocketDisconnect, RuntimeError):
            pass

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
