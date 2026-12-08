"""JSON-line link to the UGV controller Glyph (UGV firmware built with the ProxiMesh mesh link).

Uses the Glyph's own USB port, which the UGV firmware serves as a separate JSON link; the J6 UART
to the Jetson's own software is not touched. The link may only send `mesh` commands with the ops
in ALLOWED_OPS: never drive, arm, settings or anything else that the UGV firmware accepts.

    {"t":"mesh","op":"pos","f":1,"st":2,"x":1234,"y":-560,"cxx":900,"cyy":900,"cxy":0,"n":3,"rb":7,"age":12,"seq":5}
    {"t":"mesh","op":"status"}

A forwarded `pos` gets no reply; a refused one gets {"t":"mesh","op":"pos","ok":false,"msg":...}.
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from typing import Callable, Optional

ALLOWED_OPS = ("pos", "status")


class GlyphLink:
    def __init__(self, ser, on_status: Optional[Callable[[dict], None]] = None):
        """`ser` is an open pyserial-like object (write, readline, close)."""
        self._ser = ser
        self._lock = threading.Lock()
        self._on_status = on_status
        self.status: Optional[dict] = None  # last mesh status reply
        self.status_rx: Optional[float] = None  # time.monotonic() of that reply
        self.refusals: deque = deque(maxlen=20)  # recent refused pos messages
        self.sent = {op: 0 for op in ALLOWED_OPS}
        self.refused = 0
        self.lines_rx = 0
        self.write_errors = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._read_loop, name="glyph-link", daemon=True)
        self._thread.start()

    @classmethod
    def open(cls, port: str, **kw) -> "GlyphLink":
        import serial  # pyserial
        # Open with the port's default control lines and never change them: on the ESP32-S3 USB
        # Serial/JTAG port a DTR/RTS toggle is the auto-reset sequence.
        return cls(serial.Serial(port, 115200, timeout=0.1), **kw)

    def send(self, msg: dict) -> bool:
        if msg.get("t") != "mesh" or msg.get("op") not in ALLOWED_OPS:
            raise ValueError(f"not allowed on the UGV link: {msg.get('t')}/{msg.get('op')}")
        line = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        try:
            with self._lock:
                self._ser.write(line)
        except Exception:  # unplugged or closed: counted, the caller keeps running
            self.write_errors += 1
            return False
        self.sent[msg["op"]] += 1
        return True

    def send_pos(self, *, x_mm: int, y_mm: int, state: int, cxx: int, cyy: int, cxy: int, n_refs: int,
                 ref_bitmap: int, age_ms: int, seq: int, frame_id: int) -> bool:
        return self.send({"t": "mesh", "op": "pos", "f": frame_id, "st": state, "x": x_mm, "y": y_mm,
                          "cxx": cxx, "cyy": cyy, "cxy": cxy, "n": n_refs, "rb": ref_bitmap,
                          "age": age_ms, "seq": seq & 0xFF})

    def request_status(self) -> bool:
        return self.send({"t": "mesh", "op": "status"})

    def status_age_s(self) -> Optional[float]:
        return None if self.status_rx is None else time.monotonic() - self.status_rx

    def close(self):
        self._stop.set()
        try:
            self._ser.close()
        except Exception:
            pass
        self._thread.join(timeout=1.0)

    def _read_loop(self):
        while not self._stop.is_set():
            try:
                raw = self._ser.readline()
            except Exception:
                if self._stop.is_set():
                    return
                time.sleep(0.2)
                continue
            if not raw:
                continue
            self.lines_rx += 1
            line = raw.strip()
            if not line.startswith(b"{"):
                continue  # text-mode output, boot messages
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("t") != "mesh":
                continue  # logs and anything else the firmware sends to every link
            if msg.get("op") == "pos":
                self.refused += 1
                self.refusals.append(msg.get("msg", ""))
            elif msg.get("op") == "status":
                self.status, self.status_rx = msg, time.monotonic()
                if self._on_status:
                    self._on_status(msg)
