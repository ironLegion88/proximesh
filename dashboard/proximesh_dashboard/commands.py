"""PIN-gated, allow-listed bridge-local commands (WS01/WS11 amendment of 2026-12-09).

The dashboard may send `ping`, `flood`, `neighbors` and `status` to the bridge node as HOST_CMD frames
(`protocol/python/pm_wire.py` serial framing, payload = the text command). Never on the allow-list: zone
grants, run_enable, positions, or anything that moves a vehicle. Every attempt is logged to the recorder as a
`dashboard.command` event with its time, client address and result; the PIN is never recorded.

Contract: `presentation/README.md`, "Dashboard command API".
"""
from __future__ import annotations

import hmac
import os
import threading
import time
from typing import Any
from collections import deque
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .ingest import cobs

LINK_HOST_CMD = 3
MAX_REPLY_CHARS = 600
REPLY_WINDOW_S = 3.0   # LOG records within this time of a command are its reply (until the next command)
KEEP = 20

# class: C0 read-only, C1 bridge-local traffic. C2 and C3 are not representable here.
COMMANDS = [
    {"id": "ping", "label": "Ping a node", "class": "C1",
     "args": [{"name": "node", "type": "int", "min": 1, "max": 239}]},
    {"id": "flood", "label": "Flood a test frame", "class": "C1",
     "args": [{"name": "hops", "type": "int", "min": 1, "max": 16, "optional": True}]},
    {"id": "neighbors", "label": "List neighbours", "class": "C0", "args": []},
    {"id": "status", "label": "Bridge status", "class": "C0", "args": []},
]
_BY_ID = {c["id"]: c for c in COMMANDS}


def pin_from(arg: str | None) -> str | None:
    return arg or os.environ.get("PROXIMESH_PIN") or None


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def host_cmd_frame(text: str) -> bytes:
    """`[HOST_CMD][flags 0][len u16][text][crc16]`, COBS-encoded and terminated by 0x00 (IF-WIRE serial framing)."""
    body = text.encode("ascii")
    raw = bytes([LINK_HOST_CMD, 0]) + len(body).to_bytes(2, "little") + body
    return cobs.encode(raw + crc16(raw).to_bytes(2, "little")) + b"\x00"


class PinGate:
    """Constant-time PIN check; with no PIN configured nothing passes."""

    def __init__(self, pin: str | None, fail_delay_s: float = 0.5):
        self.pin, self.fail_delay_s = pin, fail_delay_s

    @property
    def configured(self) -> bool:
        return bool(self.pin)

    def ok(self, given) -> bool:
        if isinstance(given, int) and not isinstance(given, bool):
            given = str(given)
        if not self.pin or not isinstance(given, str):
            return False
        return hmac.compare_digest(given.encode(), self.pin.encode())


def validate(cmd, args) -> str:
    """The command line for an allow-listed command, or ValueError."""
    spec = _BY_ID.get(cmd) if isinstance(cmd, str) else None
    if spec is None:
        raise ValueError(f"{cmd!r} is not an allowed command")
    args = args or {}
    if not isinstance(args, dict):
        raise ValueError("args must be an object")
    known = {a["name"]: a for a in spec["args"]}
    extra = set(args) - set(known)
    if extra:
        raise ValueError(f"unknown argument {sorted(extra)[0]!r}")
    parts = [cmd]
    for name, a in known.items():
        if name not in args or args[name] is None:
            if a.get("optional"):
                continue
            raise ValueError(f"missing argument {name!r}")
        v = args[name]
        if isinstance(v, bool) or not isinstance(v, (int, str)):
            raise ValueError(f"{name} must be an integer")
        try:
            v = int(v) if isinstance(v, int) else int(v.strip(), 10)
        except ValueError:
            raise ValueError(f"{name} must be an integer") from None
        if not a["min"] <= v <= a["max"]:
            raise ValueError(f"{name} must be {a['min']} to {a['max']}")
        parts.append(str(v))
    return " ".join(parts)


class SharedSerial:
    """The bridge's serial port, opened lazily by the reader and shared with the command writer."""

    def __init__(self, port: str, baud: int = 115200):
        self.port, self.baud, self._s = port, baud, None
        self._wlock = threading.Lock()

    def open(self):
        import serial
        self._s = serial.Serial(self.port, self.baud, timeout=0.2)
        return self._s

    def write(self, data: bytes) -> None:
        s = self._s
        if s is None:
            raise RuntimeError("bridge port is not open")
        with self._wlock:
            s.write(data)
            s.flush()


class CommandBody(BaseModel):
    cmd: Any = None
    args: Any = None
    pin: Any = None


class CommandService:
    def __init__(self, writer=None, pin: str | None = None, clock=time.monotonic, fail_delay_s: float = 0.5):
        self.writer, self.gate, self.clock = writer, PinGate(pin, fail_delay_s), clock
        self.emit = lambda draft: None   # set by create_app: records the event and feeds the state
        self._seq = 0
        self._recent: deque = deque(maxlen=KEEP)
        self._open_cmd: dict | None = None   # the command whose LOG replies are being collected

    @property
    def enabled(self) -> bool:
        return self.writer is not None and self.gate.configured

    # ---- replies ----
    def on_draft(self, draft: dict) -> None:
        p = draft.get("payload") or {}
        c = self._open_cmd
        if p.get("link") != "LOG" or c is None or self.clock() - c["_t0"] > REPLY_WINDOW_S:
            return
        text = (p.get("text") or "").strip()
        if text and len(c["reply"]) < MAX_REPLY_CHARS:
            c["reply"] = (c["reply"] + "\n" + text).strip()[:MAX_REPLY_CHARS]
            c["status"] = "replied"

    def recent(self) -> list[dict]:
        now = self.clock()
        out = []
        for c in self._recent:
            status = "no_reply" if c["status"] == "sent" and now - c["_t0"] > REPLY_WINDOW_S else c["status"]
            out.append({"id": c["id"], "cmd": c["cmd"], "t": c["t"], "status": status, "reply": c["reply"]})
        return out

    # ---- requests ----
    def listing(self) -> dict:
        return {"enabled": self.enabled, "commands": COMMANDS}

    def _log(self, request, cmd, args, result, sent=None, cid=None):
        self.emit({"type": "dashboard.command", "payload": {
            "id": cid, "cmd": cmd, "args": args, "sent": sent, "result": result,
            "client": request.client.host if request.client else None,
            "time": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}})

    async def handle(self, request: Request, body: CommandBody) -> dict:
        import asyncio
        if self.writer is None:
            self._log(request, body.cmd, body.args, "unavailable")
            raise HTTPException(503, "no serial bridge (mock or replay mode)")
        if not self.gate.ok(body.pin):
            self._log(request, body.cmd, body.args, "bad_pin" if self.gate.configured else "disabled")
            if self.gate.fail_delay_s:
                await asyncio.sleep(self.gate.fail_delay_s)
            raise HTTPException(403, "wrong PIN" if self.gate.configured else "commands are off: no PIN configured")
        try:
            line = validate(body.cmd, body.args)
        except ValueError as e:
            self._log(request, body.cmd, body.args, f"rejected: {e}")
            raise HTTPException(400, str(e)) from None
        self._seq += 1
        cid = f"cmd-{self._seq:06d}"
        try:
            self.writer(host_cmd_frame(line))
        except Exception as e:   # port closed, unplugged
            self._log(request, body.cmd, body.args, f"write failed: {e}", line, cid)
            raise HTTPException(503, f"bridge write failed: {e}") from None
        now = self.clock()
        rec = {"id": cid, "cmd": line, "status": "sent", "reply": "", "_t0": now,
               "t": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
        self._recent.appendleft(rec)
        self._open_cmd = rec
        self._log(request, body.cmd, body.args, "sent", line, cid)
        return {"ok": True, "id": cid, "sent": line}

    def router(self) -> APIRouter:
        r = APIRouter()

        @r.get("/api/commands")
        def commands():
            return self.listing()

        @r.post("/api/cmd")
        async def cmd(request: Request, body: CommandBody):
            return await self.handle(request, body)

        return r
