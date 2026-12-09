"""JSON-line link to the UGV controller Glyph (UGV firmware built with the ProxiMesh mesh link).

Two transports with the same interface:

- `GlyphLink`: the Glyph's USB-C serial port, opened by this package. Only one program can open that port.
- `RelayGlyphLink`: UDP on the loopback interface to the UGV owner's `jetson/teleop.py`, which owns the port and
  carries the same JSON through its own link (see integration/TELEOP-INTEGRATION.md).

Either link may only send `mesh` commands with the ops in ALLOWED_OPS: never drive, arm, settings or anything else
that the UGV firmware accepts.

    {"t":"mesh","op":"pos","f":1,"st":2,"x":1234,"y":-560,"cxx":900,"cyy":900,"cxy":0,"n":3,"rb":7,"age":12,"seq":5}
    {"t":"mesh","op":"status"}

A forwarded `pos` gets no reply; a refused one gets {"t":"mesh","op":"pos","ok":false,"msg":...}.
"""
from __future__ import annotations

import errno
import json
import socket
import threading
import time
from collections import deque
from typing import Callable, Optional

ALLOWED_OPS = ("pos", "status")
GLYPH_LINKS = ("serial", "relay", "none")
RELAY_HOST = "127.0.0.1"
RELAY_TX_PORT = 47830  # we send `mesh pos` / `mesh status` datagrams here (teleop listens)
RELAY_RX_PORT = 47831  # teleop sends the Glyph's mesh replies and status here (we listen)
MAX_DATAGRAM = 2048  # larger datagrams are not read as messages


def _is_msgsize(e: OSError) -> bool:
    return e.errno == errno.EMSGSIZE or getattr(e, "winerror", None) == 10040


class _MeshLink:
    """What both transports share: the allowed-ops rule, the `pos` / `status` helpers and the reply bookkeeping."""

    def __init__(self, on_status: Optional[Callable[[dict], None]] = None):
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

    def _transmit(self, msg: dict) -> bool:
        raise NotImplementedError

    def send(self, msg: dict) -> bool:
        if msg.get("t") != "mesh" or msg.get("op") not in ALLOWED_OPS:
            raise ValueError(f"not allowed on the UGV link: {msg.get('t')}/{msg.get('op')}")
        if not self._transmit(msg):
            return False
        self.sent[msg["op"]] += 1
        return True

    def _on_message(self, msg: dict):
        """One JSON object the Glyph sent (directly or through teleop)."""
        if msg.get("t") != "mesh":
            return  # logs and anything else the firmware sends to every link
        if msg.get("op") == "pos":
            self.refused += 1
            self.refusals.append(msg.get("msg", ""))
        elif msg.get("op") == "status":
            self.status, self.status_rx = msg, time.monotonic()
            if self._on_status:
                self._on_status(msg)

    def stats(self) -> dict:
        return {"sent": dict(self.sent), "refused": self.refused, "rx": self.lines_rx,
                "write_errors": self.write_errors}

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
        raise NotImplementedError


class GlyphLink(_MeshLink):
    """The Glyph's USB-C serial port, opened by this package."""

    def __init__(self, ser, on_status: Optional[Callable[[dict], None]] = None):
        """`ser` is an open pyserial-like object (write, readline, close)."""
        super().__init__(on_status)
        self._ser = ser
        self._thread = threading.Thread(target=self._read_loop, name="glyph-link", daemon=True)
        self._thread.start()

    @classmethod
    def open(cls, port: str, **kw) -> "GlyphLink":
        import serial  # pyserial
        # Open with the port's default control lines and never change them: on the ESP32-S3 USB
        # Serial/JTAG port a DTR/RTS toggle is the auto-reset sequence.
        return cls(serial.Serial(port, 115200, timeout=0.1), **kw)

    def _transmit(self, msg: dict) -> bool:
        line = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        try:
            with self._lock:
                self._ser.write(line)
        except Exception:  # unplugged or closed: counted, the caller keeps running
            self.write_errors += 1
            return False
        return True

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
            if isinstance(msg, dict):
                self._on_message(msg)


class RelayGlyphLink(_MeshLink):
    """The same link through the UGV owner's teleop program, over UDP on the loopback interface.

    Each `mesh pos` / `mesh status` object goes out as one datagram to `tx_port`; teleop (which owns the Glyph's
    serial port) writes it to the Glyph. The Glyph's mesh replies come back from teleop as datagrams on `rx_port`.
    Sending never blocks: a datagram that cannot be sent right now is dropped and counted (`dropped`). Nothing is
    queued here; UDP to a program that is not listening is simply lost, which is what a position stream wants.
    """

    def __init__(self, tx_port: int = RELAY_TX_PORT, rx_port: int = RELAY_RX_PORT, host: str = RELAY_HOST,
                 on_status: Optional[Callable[[dict], None]] = None):
        super().__init__(on_status)
        self._dest = (host, int(tx_port))
        self.dropped = 0  # datagrams not sent (socket error or buffer full)
        self.rx_bad = 0  # datagrams received that were not a JSON object or were too large
        self._tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._tx.setblocking(False)
        self._rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._rx.bind((host, int(rx_port)))
        except OSError:
            self._tx.close()
            self._rx.close()
            raise
        self._rx.settimeout(0.1)
        self.rx_port = self._rx.getsockname()[1]
        self._thread = threading.Thread(target=self._read_loop, name="glyph-relay", daemon=True)
        self._thread.start()

    def _transmit(self, msg: dict) -> bool:
        data = json.dumps(msg, separators=(",", ":")).encode()
        try:
            with self._lock:
                self._tx.sendto(data, self._dest)
        except OSError:  # buffer full, nobody listening (ICMP refusal), socket closed: dropped, counted
            self.dropped += 1
            self.write_errors += 1
            return False
        return True

    def stats(self) -> dict:
        d = super().stats()
        d.update(dropped=self.dropped, rx_bad=self.rx_bad)
        return d

    def close(self):
        self._stop.set()
        self._thread.join(timeout=1.0)
        for s in (self._rx, self._tx):
            try:
                s.close()
            except OSError:
                pass

    def _read_loop(self):
        while not self._stop.is_set():
            try:
                data, addr = self._rx.recvfrom(MAX_DATAGRAM + 1)
            except socket.timeout:
                continue
            except OSError as e:
                if self._stop.is_set():
                    return
                if _is_msgsize(e):  # Windows reports a datagram larger than the buffer as an error
                    self.lines_rx += 1
                    self.rx_bad += 1
                    continue
                time.sleep(0.2)  # e.g. ICMP port-unreachable surfacing on Windows
                continue
            self.lines_rx += 1
            if len(data) > MAX_DATAGRAM:
                self.rx_bad += 1
                continue
            try:
                msg = json.loads(data)
            except ValueError:
                self.rx_bad += 1
                continue
            if isinstance(msg, dict):
                self._on_message(msg)
            else:
                self.rx_bad += 1


def open_link(kind: str, port: str = "", tx_port: int = RELAY_TX_PORT, rx_port: int = RELAY_RX_PORT, **kw):
    """The Glyph link for `glyph_link` = serial | relay | none (None for none, or serial without a port)."""
    if kind == "none":
        return None
    if kind == "serial":
        return GlyphLink.open(port, **kw) if port else None
    if kind == "relay":
        return RelayGlyphLink(tx_port, rx_port, **kw)
    raise ValueError(f"glyph_link must be one of {GLYPH_LINKS}, not {kind!r}")
