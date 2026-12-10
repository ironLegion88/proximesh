"""The event log shows real events: bridge LOG records are kept apart and no entry has empty text."""
from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.pm_wire_decoder import PmWireDecoder, pw
from proximesh_dashboard.model import DashboardState

F = EventFactory("S-log", "LIVE_HARDWARE", "pm-wire")


def link_frame(link_type, body):
    raw = bytes([link_type, 0]) + len(body).to_bytes(2, "little") + body
    return raw + pw.crc16(raw).to_bytes(2, "little")


def feed(state, drafts, t0=0):
    for i, d in enumerate(drafts):
        state.ingest(F.make(d, int((t0 + i) * 1e6)))


def test_bridge_log_records_stay_out_of_the_event_log():
    text = b"rx type=0x37 from=7 hops=0 via=7 len=21"
    drafts = PmWireDecoder().decode(link_frame(pw.LINK_LOG, text))
    assert drafts[0]["type"] == "ingest.unknown"                       # as decoded: nothing is dropped upstream
    s = DashboardState()
    feed(s, drafts * 5)
    s.ingest(F.make({"type": "zone.grant", "payload": {"mobile": "6", "lease_id": "1:1"}}, 10 * 10**6))
    snap = s.snapshot(20)
    assert [l["type"] for l in snap["log"]] == ["zone.grant"]
    assert len(snap["bridge_log"]) == 5
    assert snap["bridge_log"][0]["text"] == "rx type=0x37 from=7 hops=0 via=7 len=21"
    assert snap["events"] == 6                                         # still counted (and recorded by the app)


def test_bridge_log_is_bounded():
    s = DashboardState()
    feed(s, [{"type": "ingest.unknown", "payload": {"link": "LOG", "text": f"line {i}"}} for i in range(200)])
    snap = s.snapshot(500)
    assert len(snap["bridge_log"]) == 60 and snap["bridge_log"][0]["text"] == "line 199" and snap["log"] == []


def test_other_unknown_and_invalid_frames_never_give_empty_text():
    dec = PmWireDecoder()
    drafts = (dec.decode(link_frame(pw.LINK_BRIDGE_STATUS, b"\x01\x02\x03"))
              + dec.decode(pw.encode_frame({"net_id": 1, "type": 0x7F, "flags": 0, "origin": 4, "dst": 255, "tx_node": 4,
                                            "next_hop": 255, "hop_count": 0, "hop_limit": 2, "seq": 1, "age_ms": 0,
                                            "lifetime_ms": 1000, "origin_epoch": 1}, b"\xaa\xbb"))
              + dec.decode(b"\x00\x01"))                                # not a frame at all
    assert [d["type"] for d in drafts] == ["ingest.unknown", "ingest.unknown", "ingest.invalid"]
    s = DashboardState()
    feed(s, drafts)
    log = s.snapshot(100)["log"]
    assert len(log) == 3 and all(l["text"].strip() for l in log)
    texts = {l["text"] for l in log}
    assert "link=BRIDGE_STATUS len=3" in texts and "type=0x7f len=2" in texts


def test_log_record_without_text_is_not_an_empty_event_line():
    s = DashboardState()
    feed(s, [{"type": "ingest.unknown", "payload": {"link": "LOG", "len": 0}}])
    snap = s.snapshot(10)
    assert snap["log"] == [] and snap["bridge_log"][0]["text"] == ""


def test_bridge_host_telemetry_stays_out_of_the_event_log():
    drafts = PmWireDecoder().decode(link_frame(pw.LINK_HOST_TELEMETRY, bytes(32)))
    assert drafts[0]["type"] == "ingest.unknown" and drafts[0]["payload"]["link"] == "HOST_TELEMETRY"
    s = DashboardState()
    feed(s, drafts * 20)
    snap = s.snapshot(100)
    assert snap["log"] == []
    assert len(snap["bridge_log"]) == 20 and snap["bridge_log"][0]["text"] == "link=HOST_TELEMETRY len=32"
