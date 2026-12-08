"""Stock Qorvo DWM3001CDK CLI ranging-output parser.

Checked against the stock CLI firmware ("DWM3001CDK - DW3_QM33_SDK - FreeRTOS",
version 1.1.0, UWB stack R12.7.0) with one initiator ranging three responders
(BENCH-CHECKLIST.md, section 1). The initiator prints each ranging block over
several lines:

    SESSION_INFO_NTF: {session_handle=1, sequence_number=5, block_index=5, n_measurements=3
     [mac_address=0x0001, status="SUCCESS", distance[cm]=104];
     [mac_address=0x0002, status="SUCCESS", distance[cm]=108];
     [mac_address=0x0003, status="SUCCESS", distance[cm]=364]}

- Lines end in "\\r\\r\\n\\r"; every carriage return is dropped.
- SESSION_STATUS_NTF lines (session state changes) appear between blocks and are ignored.
- A peer that did not range prints status="Unknown" with no distance, or
  status="SUCCESS" with distance[cm]=2147483647 (INT32_MAX). Neither is a range.
- The output carries no acquisition time: stamp records with host receipt time.
"""
import re
from dataclasses import dataclass
from typing import List, Optional

NO_DISTANCE_CM = 2**31 - 1  # printed with status SUCCESS when a peer did not range

_HEADER = re.compile(r"SESSION_INFO_NTF:\s*\{.*?\bblock_index\s*=\s*(\d+)(?:.*?\bn_measurements\s*=\s*(\d+))?")
_PEER = re.compile(
    r"\[\s*mac_address\s*=\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*status\s*=\s*\"([^\"]*)\""
    r"(?:\s*,\s*distance\[cm\]\s*=\s*(-?\d+))?\s*\]")
_BLOCK_END = re.compile(r"(?:^|\])\s*\}\s*$")


@dataclass(frozen=True)
class QorvoRange:
    block: int
    peer: int
    status: str
    distance_cm: Optional[int]  # None when the line has no distance field

    @property
    def ok(self) -> bool:
        return (self.status.upper() == "SUCCESS" and self.distance_cm is not None
                and 0 <= self.distance_cm < NO_DISTANCE_CM)

    @property
    def range_mm(self) -> Optional[int]:
        return self.distance_cm * 10 if self.ok else None


class QorvoStream:
    """Feed serial text in any chunking; each call returns the records of the blocks it completed."""

    def __init__(self):
        self._buf = ""
        self._block: Optional[int] = None
        self._expected: Optional[int] = None
        self._recs: List[QorvoRange] = []
        self.cut_blocks = 0  # blocks interrupted by a new header before their closing brace
        self.count_mismatch = 0  # completed blocks whose peer count differs from n_measurements

    def feed(self, text: str) -> List[QorvoRange]:
        self._buf += text.replace("\r", "")
        out: List[QorvoRange] = []
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            out += self.feed_line(line)
        return out

    def feed_line(self, line: str) -> List[QorvoRange]:
        line = line.strip()
        h = _HEADER.search(line)
        if h:
            if self._block is not None:
                self.cut_blocks += 1
            self._block = int(h.group(1))
            self._expected = int(h.group(2)) if h.group(2) else None
            self._recs = []
            line = line[h.end():]
        if self._block is None:
            return []
        for m in _PEER.finditer(line):
            dist = int(m.group(3)) if m.group(3) is not None else None
            self._recs.append(QorvoRange(self._block, int(m.group(1), 0), m.group(2), dist))
        if not _BLOCK_END.search(line):
            return []
        recs = self._recs
        if self._expected is not None and len(recs) != self._expected:
            self.count_mismatch += 1
        self._block, self._expected, self._recs = None, None, []
        return recs


def parse_text(text: str) -> List[QorvoRange]:
    """All complete blocks in a captured text."""
    return QorvoStream().feed(text + "\n")
