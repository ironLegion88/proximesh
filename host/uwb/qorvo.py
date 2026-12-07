"""Stock Qorvo DWM3001CDK ranging-output parser (PROVISIONAL).

No sample of the stock CLI/UCI output exists in the repository or the project
archive, so the two line grammars below are UNCONFIRMED recollections of the
vendor demo output and exist only so the downstream chain can be built and
tested. They must be checked against a real capture (BENCH-CHECKLIST.md) and
adjusted. Fields the project documents as available from stock firmware: block
index, per-peer address, status, distance in cm (IF-UWB-HOST).

Grammar A (text, UNCONFIRMED):
  ...block_index=<int>... measurements=[{mac_address=0x<hex>, status="<text>", distance[cm]=<int>}, ...]
Grammar B (JSON object on one line, optional prefix before the first '{', UNCONFIRMED):
  {"Block":<int>,"results":[{"Addr":"0x<hex>","Status":"<text>","D_cm":<int>}, ...]}
"""
import json
import re
from dataclasses import dataclass
from typing import List

_BLOCK = re.compile(r"block_index\s*=\s*(\d+)")
_MEAS = re.compile(
    r"mac_address\s*=\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*status\s*=\s*\"?([A-Za-z_]+)\"?\s*,"
    r"\s*distance\[cm\]\s*=\s*(-?\d+)")
OK_STATUSES = ("SUCCESS", "OK")


@dataclass(frozen=True)
class QorvoRange:
    block: int
    peer: int
    status: str
    distance_cm: int

    @property
    def ok(self) -> bool:
        return self.status.upper() in OK_STATUSES and self.distance_cm >= 0

    @property
    def range_mm(self) -> int:
        return self.distance_cm * 10


def _addr(text) -> int:
    return int(str(text), 0)


def parse_line(line: str) -> List[QorvoRange]:
    """All range records on one output line; empty list when the line is not one."""
    line = line.strip()
    if not line:
        return []
    if "block_index" in line:
        b = _BLOCK.search(line)
        if not b:
            return []
        return [QorvoRange(int(b.group(1)), _addr(m.group(1)), m.group(2), int(m.group(3)))
                for m in _MEAS.finditer(line)]
    i = line.find("{")
    if i >= 0:
        try:
            obj = json.loads(line[i:])
            block = int(obj["Block"])
            return [QorvoRange(block, _addr(r["Addr"]), str(r["Status"]), int(r["D_cm"]))
                    for r in obj["results"]]
        except (ValueError, KeyError, TypeError):
            return []
    return []
