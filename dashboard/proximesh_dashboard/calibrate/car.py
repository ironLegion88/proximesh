"""The car's USB CLI for the lane-reference calibrator (`apps/car/main/cal.c`): allow-list, output capture, parsing."""
from __future__ import annotations

import re
import threading
from collections import deque

# Commands a page may send. `cal mark` takes the mark's route position in metres.
FIXED = {"start 0": "start 0", "cal start": "cal start", "cal solve": "cal solve",
         "cal save": "cal save", "cal": "cal"}
MARK_MAX_M = 200.0

_NUM = r"(-?\d+(?:\.\d+)?)"
_FIT = re.compile(r"fit (\w+): x=" + _NUM + r" m \(sd " + _NUM + r"\) y=" + _NUM + r" m (?:\(sd " + _NUM +
                  r"\) |\(on the lane line[^)]*\) )?bias=" + _NUM + r" m \(sd " + _NUM + r"\) rms=" + _NUM + " m")
_USED = re.compile(r"samples used=(\d+) rejected=(\d+) off-route=(\d+), odo_scale=" + _NUM + r", iterations=(\d+)")
_VALID = re.compile(r"VALID possible on (\d+)% of the route")
_LOG = re.compile(r"log: (\w+), (\d+) samples")
_REF = re.compile(r"reference \(([^)]*)\): x=" + _NUM + " y=" + _NUM + " z=" + _NUM + " m bias=" + _NUM +
                  " m odo_scale=" + _NUM)


def command_line(cmd, arg=None) -> str:
    if cmd == "cal mark":
        try:
            s = float(arg)
        except (TypeError, ValueError):
            raise ValueError("cal mark needs the mark's route position in metres") from None
        if not 0.0 < s <= MARK_MAX_M or s != s:
            raise ValueError(f"route position must be above 0 and at most {MARK_MAX_M:g} m")
        return f"cal mark {s:g}"
    if isinstance(cmd, str) and cmd in FIXED:
        return FIXED[cmd]
    raise ValueError(f"{cmd!r} is not an allowed car command")


def parse(text: str) -> dict:
    """Key numbers from the car's output; the latest occurrence of each line wins. Missing parts are absent."""
    out: dict = {}
    for m in _REF.finditer(text):
        out["reference"] = {"source": m[1], "x": float(m[2]), "y": float(m[3]), "z": float(m[4]),
                            "bias": float(m[5]), "odo_scale": float(m[6])}
    for m in _FIT.finditer(text):
        out["fit"] = {"status": m[1], "x": float(m[2]), "sd_x": float(m[3]), "y": float(m[4]),
                      "sd_y": float(m[5]) if m[5] else None, "bias": float(m[6]), "sd_bias": float(m[7]),
                      "rms": float(m[8]), "ok": m[1] == "OK"}
    for m in _USED.finditer(text):
        out.setdefault("fit", {}).update({"used": int(m[1]), "rejected": int(m[2]), "off_route": int(m[3]),
                                          "odo_scale": float(m[4]), "iterations": int(m[5])})
    for m in _VALID.finditer(text):
        out.setdefault("fit", {})["valid_pct"] = int(m[1])
    for m in _LOG.finditer(text):
        out["log"] = {"state": m[1], "samples": int(m[2])}
    return out


class CarLink:
    """A serial text link: a reader thread keeps the last lines with sequence numbers; writes are whole lines."""

    def __init__(self, ser, port: str):
        self.ser, self.port = ser, port
        self.lines: deque = deque(maxlen=400)
        self.seq = 0
        self.error = ""
        self._buf = ""
        self._lock = threading.Lock()
        self._wlock = threading.Lock()
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                data = self.ser.read(256)
            except Exception as e:
                self.error = str(e)
                return
            if data:
                self._feed(data.decode("utf-8", "replace"))

    def _feed(self, text: str):
        self._buf += text.replace("\r", "")
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._add(line)

    def _add(self, line: str, sent: bool = False):
        with self._lock:
            self.seq += 1
            self.lines.append({"seq": self.seq, "text": line, "sent": sent})

    def send(self, line: str) -> None:
        with self._wlock:
            self._add("> " + line, sent=True)
            self.ser.write((line + "\n").encode("ascii"))
            if hasattr(self.ser, "flush"):
                self.ser.flush()

    def view(self, last: int = 200) -> list:
        with self._lock:
            return list(self.lines)[-last:]

    def text(self) -> str:
        with self._lock:
            return "\n".join(l["text"] for l in self.lines)

    def close(self):
        self._stop.set()
        self._t.join(timeout=1.0)
        try:
            self.ser.close()
        except Exception:
            pass
