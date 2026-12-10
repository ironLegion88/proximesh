"""NEIGHBOR_REPORT (0x02) and COMMAND (0x34) through the pm-wire adapter.

The NEIGHBOR_REPORT fixture is built here from the IF-WIRE layout (the shared codec vectors may not have it
yet); COMMAND uses a stand-in codec entry because its payload layout lives in the protocol workstream.
"""
import struct

import pytest

from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.pm_wire_decoder import PmWireDecoder, pw

HEADER = {"net_id": 1, "type": 0x02, "flags": 0x10, "origin": 4, "dst": 255, "tx_node": 3, "next_hop": 255,
          "hop_count": 1, "hop_limit": 3, "seq": 9, "age_ms": 12, "lifetime_ms": 2000, "origin_epoch": 1}


def report(entries):
    """count, then {node u8, rssi i8, pdr_q8 u8, age_ms u16, hops u8}."""
    return bytes([len(entries)]) + b"".join(struct.pack("<BbBHB", *e) for e in entries)


ENTRIES = [(3, -61, 255, 120, 1), (7, -128, 0, 900, 1), (2, -80, 128, 40, 2)]


def frame(payload, **hdr):
    return pw.encode_frame(dict(HEADER, **hdr), payload)


@pytest.fixture(params=["layout", "codec"])
def path(request, monkeypatch):
    """The layout fallback, and the shared codec when it knows NEIGHBOR_REPORT."""
    if request.param == "layout":
        monkeypatch.delitem(pw.MESSAGES, "NEIGHBOR_REPORT", raising=False)
    elif "NEIGHBOR_REPORT" not in pw.MESSAGES:
        pytest.skip("codec without NEIGHBOR_REPORT")
    return request.param


def test_neighbor_report_becomes_one_event_with_entries(path):
    (d,) = PmWireDecoder().decode(frame(report(ENTRIES)))
    assert d["type"] == "node.neighbors"
    assert d["source"]["node_id"] == 4
    assert d["payload"]["node"] == "4"
    assert d["payload"]["entries"] == [
        {"node": "3", "rssi_dbm": -61, "pdr": 1.0, "age_ms": 120, "hops": 1},
        {"node": "7", "rssi_dbm": None, "pdr": None, "age_ms": 900, "hops": 1},     # -128 and 0 mean unknown
        {"node": "2", "rssi_dbm": -80, "pdr": 0.502, "age_ms": 40, "hops": 2}]


def test_empty_report_is_valid(path):
    (d,) = PmWireDecoder().decode(frame(report([])))
    assert d["payload"]["entries"] == []


@pytest.mark.parametrize("payload", [b"", report(ENTRIES)[:-1], report(ENTRIES) + b"\0", bytes([17]) + bytes(17 * 6)])
def test_malformed_report_is_kept_as_invalid(payload, path):
    (d,) = PmWireDecoder().decode(frame(payload))
    assert d["type"] == "ingest.invalid"


def test_header_hop_count_reaches_the_event_envelope():
    (d,) = PmWireDecoder().decode(frame(report(ENTRIES), hop_count=2))
    assert d["source"]["hop_count"] == 2
    ev = EventFactory("S", "MOCK", "test").make(d, 0)
    assert ev["source"]["via"]["hops"] == 2
    assert "hop_count" not in ev["source"]
    assert d["source"]["hop_count"] == 2          # the draft is not modified


def test_command_stop_with_a_codec_entry(monkeypatch):
    def dec(b):
        cid, target, op = struct.unpack_from("<HBB", b)
        return {"command_id": cid, "target": target, "opcode": op, "args": bytes(b[4:])}
    monkeypatch.setitem(pw.MESSAGES, "COMMAND", (0x34, None, dec))
    payload = struct.pack("<HBB", 77, 255, 1) + b"\x05"
    (d,) = PmWireDecoder().decode(frame(payload, type=0x34, origin=9, hop_count=0))
    assert d["type"] == "node.command"
    assert d["payload"] == {"origin": "9", "command_id": 77, "target": "255", "opcode": 1, "stop": True,
                            "args_hex": "05"}
    payload = struct.pack("<HBB", 78, 6, 2)
    (d,) = PmWireDecoder().decode(frame(payload, type=0x34, origin=9))
    assert d["payload"]["stop"] is False


def test_command_without_a_codec_entry_stays_visible(monkeypatch):
    monkeypatch.delitem(pw.MESSAGES, "COMMAND", raising=False)
    (d,) = PmWireDecoder().decode(frame(b"\x01\x00\xff\x01", type=0x34))
    assert d["type"] == "ingest.unknown" and d["payload"]["type"] == 0x34


def test_command_stop_with_the_shared_codec():
    payload = pw.encode_message("COMMAND", {"command_id": 0x2A51, "target": pw.CMD_TARGET_ALL, "opcode": pw.OP_STOP,
                                            "args": bytes([pw.STOP_EMERGENCY_BUTTON])})
    (d,) = PmWireDecoder().decode(frame(payload, type=pw.T_COMMAND, origin=2, hop_count=1))
    assert d["type"] == "node.command"
    assert d["payload"] == {"origin": "2", "command_id": 0x2A51, "target": "255", "opcode": 1, "stop": True,
                            "args_hex": "01"}


def test_malformed_command_with_the_shared_codec_is_kept_as_invalid():
    (d,) = PmWireDecoder().decode(frame(b"\x01\x00\xff\x01\x02\x01", type=pw.T_COMMAND))  # args_len 2, one byte
    assert d["type"] == "ingest.invalid"
