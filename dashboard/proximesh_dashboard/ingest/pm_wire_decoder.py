"""`pm-wire` adapter: IF-WIRE frame payloads (MESH_FRAME) to dashboard draft events.

The codec is `protocol/python/pm_wire.py` (standard library only, issue #15). This module
imports it from the repository's protocol directory and maps each decoded message onto the
event types and payload keys that `model.py` reads. Identifiers on the wire are numeric; they
are shown as decimal strings (`"7"`) because the codec defines no name registry.

Numeric enumerations that the protocol docs list without numbers are assumed to follow the
order of the listing (ZONE_STATES, WAIT_REASONS). They are flagged below and must be confirmed
against the firmware before the dashboard is trusted on hardware.
"""
from __future__ import annotations

import math
import struct
import sys
from collections import OrderedDict
from pathlib import Path

_PROTOCOL_PY = Path(__file__).resolve().parents[3] / "protocol" / "python"
if str(_PROTOCOL_PY) not in sys.path:
    sys.path.insert(0, str(_PROTOCOL_PY))
import pm_wire as pw  # noqa: E402

POSE_MODES = {1: "MULTILAT_2D", 2: "HALFPLANE_2D", 3: "ROUTE_1D", 4: "SNAPSHOT_ONLY", 5: "SURROGATE"}
POSE_QUALITY = {0: "LOST", 1: "DEGRADED", 2: "VALID"}
ROUTE_1D = 3
# ASSUMED numbering (listing order of protocol/IF-COORDINATION): zone_state 0..4.
ZONE_STATES = ("BOOT_GRACE", "FREE", "GRANTED", "CLEARING", "UNCERTAIN")
# WAIT reasons as numbered in protocol/README.md and pm_wire.ENUMS (0..5).
WAIT_REASONS = {v: k for k, v in pw.ENUMS["wait_reason"].items()}
RELEASE_REASONS = {1: "EXITED", 2: "ABORTED_BEFORE_ENTRY"}
CLEARANCE_BASIS = {1: "RELEASE+POSITION", 2: "RESTART+POSITION", 3: "OPERATOR"}

# NEIGHBOR_REPORT (0x02) and COMMAND (0x34), IF-WIRE 4.2. The codec's NEIGHBOR_REPORT support may not be in the
# protocol directory yet; until it is, the fixed layout below is parsed here (same result as the codec's
# {"records": [...]} shape). Entries: node u8, rssi_ewma_dbm i8 (-128 unknown), pdr_q8 u8 (0 unknown),
# age_ms u16, hops u8 (1 direct neighbour, 2+ routing-table entry).
T_NEIGHBOR_REPORT = getattr(pw, "T_NEIGHBOR_REPORT", 0x02)
T_COMMAND = getattr(pw, "T_COMMAND", 0x34)
RSSI_UNKNOWN = -128
OP_STOP = 1
_NBR_ENTRY = struct.Struct("<BbBHB")


def _neighbor_records(body: bytes) -> list[dict]:
    if "NEIGHBOR_REPORT" in getattr(pw, "MESSAGES", {}):
        return pw.decode_message("NEIGHBOR_REPORT", body)["records"]
    if not body:
        raise pw.WireError("short")
    n = body[0]
    if n > 16 or len(body) != 1 + n * _NBR_ENTRY.size:
        raise pw.WireError("bad length")
    return [dict(zip(("node", "rssi_ewma_dbm", "pdr_q8", "age_ms", "hops"),
                     _NBR_ENTRY.unpack_from(body, 1 + i * _NBR_ENTRY.size))) for i in range(n)]


_MEMORY = 64  # bound on the req_id -> mobile and lease_id -> mobile maps
# The bridge wraps each heard frame in the IF-WIRE 4.7 envelope: rx time (u32 us), queue delay (u16 us), sender MAC
# (6), RSSI (i8), channel (u8) and the frame length (u8), then the frame (apps/node/tools/pm_bridge_dump.py reads it).
_ENVELOPE = 15
MAGIC_BYTES = pw.MAGIC.to_bytes(2, "little")
LINK_NAMES = {pw.LINK_MESH_FRAME: "MESH_FRAME", pw.LINK_BRIDGE_STATUS: "BRIDGE_STATUS",
              pw.LINK_HOST_CMD: "HOST_CMD", pw.LINK_HOST_TELEMETRY: "HOST_TELEMETRY",
              pw.LINK_LOG: "LOG"}


def _link_body(raw: bytes):
    """Parse the serial link layer `[link_type][flags][len u16][payload][crc16]` (already COBS-decoded).

    Returns (link_type, flags, payload) when the length and CRC are consistent, else raises WireError
    with the reason.
    """
    if len(raw) < 6:
        raise pw.WireError("link: short")
    link_type, flags, n = raw[0], raw[1], int.from_bytes(raw[2:4], "little")
    if len(raw) != n + 6:
        raise pw.WireError("link: bad length")
    if int.from_bytes(raw[-2:], "little") != pw.crc16(raw[:-2]):
        raise pw.WireError("link: bad crc")
    return link_type, flags, raw[4:4 + n]


def _lease_str(lease: int) -> str | None:
    """u32 lease_id = epoch << 16 | counter, shown as "epoch:counter" (0 is NONE)."""
    return None if lease == 0 else f"{lease >> 16}:{lease & 0xFFFF}"


def _remember(table: OrderedDict, key, value) -> None:
    if key is None or value is None:
        return
    table[key] = value
    table.move_to_end(key)
    while len(table) > _MEMORY:
        table.popitem(last=False)


class PmWireDecoder:
    name = "pm-wire"

    def __init__(self):
        self._req_mobile: OrderedDict[int, str] = OrderedDict()    # req_id -> vehicle
        self._lease_mobile: OrderedDict[int, str] = OrderedDict()  # lease_id -> mobile

    def decode(self, payload: bytes) -> list[dict]:
        """Accept a COBS-decoded serial body (link header) or, for tests and loopback, a bare IF-WIRE frame."""
        raw = bytes(payload)
        try:
            return self._decode_serial(raw) if not raw.startswith(MAGIC_BYTES) or self._has_link(raw) \
                else self._decode_frame(raw)
        except (pw.WireError, IndexError) as e:
            return [self._invalid("WIRE" if raw.startswith(MAGIC_BYTES) else "SERIAL", str(e), raw)]

    @staticmethod
    def _has_link(raw: bytes) -> bool:
        try:
            _link_body(raw)
            return True
        except pw.WireError:
            return False

    @staticmethod
    def _invalid(reason: str, detail: str, raw: bytes) -> dict:
        return {"type": "ingest.invalid", "quality": {"status": "INVALID"},
                "payload": {"reason": reason, "detail": detail, "raw_hex": raw.hex(), "len": len(raw)}}

    def _decode_serial(self, raw: bytes) -> list[dict]:
        link_type, _flags, body = _link_body(raw)
        if link_type == pw.LINK_MESH_FRAME:
            return self._decode_frame(self._unwrap(body))
        if link_type == pw.LINK_BRIDGE_STATUS or link_type == pw.LINK_HOST_TELEMETRY:
            # No payload layout is defined for these link types yet; keep them visible, unparsed.
            return [{"type": "ingest.unknown", "payload": {
                "link_type": link_type, "link": LINK_NAMES[link_type], "raw_hex": body.hex(), "len": len(body)}}]
        if link_type == pw.LINK_LOG:
            return [{"type": "ingest.unknown", "payload": {
                "link_type": link_type, "link": "LOG", "text": body.decode("utf-8", errors="replace"),
                "len": len(body)}}]
        return [{"type": "ingest.unknown", "payload": {
            "link_type": link_type, "link": LINK_NAMES.get(link_type, f"LINK_{link_type}"),
            "raw_hex": body.hex(), "len": len(body)}}]

    @staticmethod
    def _unwrap(body: bytes) -> bytes:
        """The frame inside a bridge envelope; a body that is already a bare frame is returned as it is."""
        if (len(body) > _ENVELOPE and body[_ENVELOPE - 1] == len(body) - _ENVELOPE
                and body[_ENVELOPE:_ENVELOPE + 2] == MAGIC_BYTES):
            return body[_ENVELOPE:]
        return body

    def _decode_frame(self, payload: bytes) -> list[dict]:
        try:
            header, body = pw.decode_frame(payload)
            return self._map(header, body)
        except (pw.WireError, IndexError) as e:
            return [self._invalid("WIRE", str(e), payload)]

    def _map(self, header: dict, body: bytes) -> list[dict]:
        t, origin = header["type"], header["origin"]
        src = {"node_id": origin, "role": None, "hop_count": header["hop_count"]}
        if t == T_NEIGHBOR_REPORT:
            return [self._neighbors(origin, _neighbor_records(body), src)]
        if t == T_COMMAND and "COMMAND" in getattr(pw, "MESSAGES", {}):
            return [self._command(origin, pw.decode_message("COMMAND", body), src)]
        if t == pw.T_HELLO:
            m = pw.decode_message("hello", body)
            fw = m["fw_version"]
            return [{"type": "node.status", "source": src, "payload": {
                "node_id": origin, "fw_build": f"{fw >> 8}.{fw & 0xFF}",
                "role_bitmap": m["role_bitmap"], "capabilities": m["capabilities"],
                "uptime_s": m["uptime_s"], "battery_pct": m["battery_pct"],
                "neighbor_count": m["neighbor_count"], "tx_power_dbm": m["tx_power_dbm"],
                "rate": m["rate"], "channel": m["channel"]}}]
        if t == pw.T_POSITION_EST:
            return [self._pose(r, src) for r in pw.decode_message("position_est", body)["records"]]
        if t == pw.T_ZONE_REQUEST:
            m = pw.decode_message("zone_request", body)
            mobile = str(m["vehicle"])
            _remember(self._req_mobile, m["req_id"], mobile)
            return [{"type": "zone.request", "source": src, "payload": {
                "zone_id": f"Z{m['zone']}", "mobile": mobile, "req_id": m["req_id"],
                "entry_arm": m["entry_arm"], "exit_arm": m["exit_arm"], "eta_ms": m["eta_ms"],
                "dwell_ms": m["dwell_ms"], "held_lease": _lease_str(m["held_lease"]),
                "req_expiry_ms": m["req_expiry_ms"]}}]
        if t == pw.T_ZONE_GRANT_WAIT:
            if not body:
                raise pw.WireError("short")
            if body[0] == pw.ZK_GRANT:
                return [self._grant(pw.decode_message("zone_grant", body), src)]
            if body[0] == pw.ZK_WAIT:
                return [self._wait(pw.decode_message("zone_wait", body), src)]
            raise pw.WireError("unknown grant/wait kind")
        if t == pw.T_ZONE_RELEASE:
            m = pw.decode_message("zone_release", body)
            lease = _lease_str(m["lease_id"])
            return [{"type": "zone.release", "source": src, "payload": {
                "lease_id": lease, "mobile": self._lease_mobile.get(m["lease_id"]),
                "reason": RELEASE_REASONS.get(m["reason"], f"REASON_{m['reason']}")}}]
        if t == pw.T_ZONE_CLEARANCE:
            m = pw.decode_message("zone_clearance", body)
            return [{"type": "zone.clearance", "source": src, "payload": {
                "lease_id": _lease_str(m["lease_id"]),
                "basis": CLEARANCE_BASIS.get(m["basis"], f"BASIS_{m['basis']}"),
                "time_ms": m["time_ms"]}}]
        if t == pw.T_ZONE_STATUS:
            return [self._status(pw.decode_message("zone_status", body), src)]
        return [{"type": "ingest.unknown", "source": src,
                 "payload": {"type": t, "raw_hex": body.hex(), "len": len(body)}}]

    @staticmethod
    def _neighbors(origin: int, records: list[dict], src: dict) -> dict:
        return {"type": "node.neighbors", "source": src, "payload": {
            "node": str(origin),
            "entries": [{"node": str(r["node"]),
                         "rssi_dbm": None if r["rssi_ewma_dbm"] == RSSI_UNKNOWN else r["rssi_ewma_dbm"],
                         "pdr": round(r["pdr_q8"] / 255, 3) if r["pdr_q8"] else None,
                         "age_ms": r["age_ms"], "hops": r["hops"]} for r in records]}}

    @staticmethod
    def _command(origin: int, m: dict, src: dict) -> dict:
        args = m.get("args", b"")
        return {"type": "node.command", "source": src, "payload": {
            "origin": str(origin), "command_id": m["command_id"], "target": str(m["target"]),
            "opcode": m["opcode"], "stop": m["opcode"] == OP_STOP,
            "args_hex": bytes(args).hex() if isinstance(args, (bytes, bytearray, list, tuple)) else None}}

    def _pose(self, r: dict, src: dict) -> dict:
        route = r["mode"] == ROUTE_1D
        return {"type": "pose.est", "source": src,
                "quality": {"status": POSE_QUALITY.get(r["state"], "INVALID")},
                "age_reported_ms": r["age_us"] / 1000,
                "payload": {"mobile": str(r["target"]),
                            "mode": POSE_MODES.get(r["mode"], f"MODE_{r['mode']}"),
                            "x_mm": r["x_mm"], "y_mm": None if route else r["y_mm"],
                            "sigma_mm": round(math.sqrt(max(r["cov_xx"], r["cov_yy"])), 1)}}

    def _grant(self, m: dict, src: dict) -> dict:
        mobile = self._req_mobile.get(m["req_id"])
        _remember(self._lease_mobile, m["lease_id"], mobile)
        return {"type": "zone.grant", "source": src, "payload": {
            "zone_id": "Z1", "mobile": mobile, "req_id": m["req_id"],
            "lease_id": _lease_str(m["lease_id"]), "lease_ms": m["lease_ms"],
            "enter_by_ms": m["enter_by_ms"], "must_exit_by_ms": m["must_exit_by_ms"]}}

    def _wait(self, m: dict, src: dict) -> dict:
        return {"type": "zone.deny", "source": src, "payload": {
            "zone_id": "Z1", "mobile": self._req_mobile.get(m["req_id"]), "req_id": m["req_id"],
            "reason": WAIT_REASONS.get(m["reason"], f"REASON_{m['reason']}"),
            "queue_pos": m["queue_pos"], "retry_after_ms": m["retry_after_ms"]}}

    def _status(self, m: dict, src: dict) -> dict:
        zs = m["zone_state"]
        holder = str(m["holder"]) if m["holder"] else None
        has_lease = m["lease_id"] != 0
        if has_lease:
            _remember(self._lease_mobile, m["lease_id"], holder)
        return {"type": "zone.state", "source": src, "payload": {
            "zone_id": "Z1", "state": ZONE_STATES[zs] if zs < len(ZONE_STATES) else f"STATE_{zs}",
            "epoch": m["epoch"], "hb_seq": m["hb_seq"], "holder": holder,
            "lease_id": _lease_str(m["lease_id"]),
            "lease_remaining_ms": m["lease_remaining_ms"] if has_lease else None,
            "queue": [str(q) for q in m["queue"]], "run_enable": bool(m["run_enable"]),
            "health": [{"node": h["node"], "health": h["health"]} for h in m["health"]]}}
