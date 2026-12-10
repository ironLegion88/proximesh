"""Regenerate protocol/vectors/*.json from the Python codec.

Run from anywhere: python protocol/python/gen_vectors.py. The vectors are
committed; the C and Python test suites both check them, so a change to either
codec that is not mirrored in the other fails a test.
"""
import json
import os

import pm_wire as w

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vectors")

POSE = dict(pose_mode=3, pose_state=2, pose_x_mm=-1250, pose_y_mm=40, pose_age_ms=85)

REC = dict(obs_seq=513, observer=3, peer=7, source=1, quality=0x13, raw_mm=1534,
           filt_mm=w.INT32_MIN, std_mm=100, age_us=12000, age_unc_us=2500,
           origin_ts_us=4000000000, clock_dom=0)
PREC = dict(target=7, frame_id=1, mode=3, state=2, n_refs=3, ref_bitmap=0x0007,
            x_mm=2400, y_mm=-35, z_mm=120, cov_xx=1600, cov_yy=900, cov_xy=-20,
            age_us=30000, span_us=45000, age_unc_10us=250, estimator_id=2, est_seq=200)

MESSAGES = [
    ("hello_basic", "hello", dict(role_bitmap=0x05, capabilities=0x0003, fw_version=0x0100,
        uptime_s=3600, battery_pct=87, neighbor_count=4, tx_power_dbm=-4, rate=2, channel=6)),
    ("range_obs_one", "range_obs", dict(records=[REC])),
    ("range_obs_batch_full", "range_obs", dict(records=[
        dict(REC, obs_seq=i, raw_mm=1000 * i - 3000, filt_mm=1000 * i) for i in range(7)])),
    ("pose_route_1d", "position_est", dict(records=[PREC])),
    ("pose_pair", "position_est", dict(records=[PREC, dict(PREC, target=8, mode=1, state=1,
        x_mm=-5000, cov_xy=5, est_seq=201)])),
    ("zone_request_basic", "zone_request", dict(req_id=0xDEADBEEF, vehicle=7, zone=1,
        entry_arm=2, exit_arm=4, eta_ms=3500, dwell_ms=1200, held_lease=0,
        req_expiry_ms=2000, **POSE)),
    ("zone_request_held", "zone_request", dict(req_id=77, vehicle=7, zone=1, entry_arm=2,
        exit_arm=4, eta_ms=0, dwell_ms=0, held_lease=0x00030009, req_expiry_ms=2000, **POSE)),
    ("zone_grant", "zone_grant", dict(req_id=0xDEADBEEF, lease_id=0x00010002, lease_ms=8000,
        enter_by_ms=3000, must_exit_by_ms=8000)),
    ("zone_wait", "zone_wait", dict(req_id=0xDEADBEEF, reason=2, queue_pos=1, retry_after_ms=500)),
    ("zone_renew", "zone_renew", dict(held_lease=0x00010002, req_id=78, **POSE)),
    ("zone_release", "zone_release", dict(lease_id=0x00010002, reason=1, **POSE)),
    ("zone_clearance", "zone_clearance", dict(lease_id=0x00010002, basis=1, time_ms=123456)),
    ("zone_clearance_none", "zone_clearance", dict(lease_id=0, basis=3, time_ms=1)),
    ("zone_status_idle", "zone_status", dict(epoch=3, hb_seq=65535, zone_state=0, holder=0,
        lease_id=0, lease_remaining_ms=0, run_enable=0, queue=[], health=[])),
    ("zone_status_busy", "zone_status", dict(epoch=3, hb_seq=1200, zone_state=2, holder=7,
        lease_id=0x00030009, lease_remaining_ms=5400, run_enable=1, queue=[8, 9],
        health=[dict(node=7, health=1), dict(node=8, health=0)])),
    ("ack", "ack", dict(acked_origin=7, epoch=2, acked_id=0x1234, acked_type=0x35, status=0)),
    ("neighbor_report_empty", "NEIGHBOR_REPORT", dict(records=[])),
    ("neighbor_report_three", "NEIGHBOR_REPORT", dict(records=[
        dict(node=2, rssi_ewma_dbm=-47, pdr_q8=250, age_ms=120, hops=1),
        dict(node=3, rssi_ewma_dbm=-71, pdr_q8=0, age_ms=65535, hops=1),
        dict(node=6, rssi_ewma_dbm=w.NR_RSSI_UNKNOWN, pdr_q8=0, age_ms=900, hops=2)])),
    ("neighbor_report_full", "NEIGHBOR_REPORT", dict(records=[
        dict(node=i + 1, rssi_ewma_dbm=-30 - 5 * i, pdr_q8=255 - 10 * i, age_ms=200 * i,
             hops=1 + i % 3) for i in range(16)])),
]

# COMMAND. args are lists of ints in the vectors (JSON has no bytes); the codec decodes them to bytes.
MESSAGES += [
    ("command_stop_all", "COMMAND", dict(command_id=0x2A51, target=w.CMD_TARGET_ALL, opcode=w.OP_STOP,
        args=[w.STOP_EMERGENCY_BUTTON])),
    ("command_stop_car_operator", "COMMAND", dict(command_id=0xFFFF, target=6, opcode=w.OP_STOP,
        args=[w.STOP_OPERATOR])),
    ("command_no_args", "COMMAND", dict(command_id=0, target=7, opcode=0x80, args=[])),
    ("command_max_args", "COMMAND", dict(command_id=0x0102, target=200, opcode=0xFE,
        args=[(7 * i) % 256 for i in range(w.CMD_MAX_ARGS)])),
]

HEADER = dict(net_id=1, type=0x37, flags=0x10, origin=254, dst=255, tx_node=254,
              next_hop=255, hop_count=0, hop_limit=6, seq=0xBEEF, age_ms=12,
              lifetime_ms=500, origin_epoch=4)

SERIAL = [
    ("empty", 1, 0, b""),
    ("mesh_frame_with_zeros", 1, 0x02, bytes([0, 1, 0, 0, 2, 0xFF, 0])),
    ("no_zeros", 4, 0, bytes(range(1, 40))),
    ("long_run_254", 5, 0, bytes([0x55] * 254)),
    ("long_run_300", 5, 1, bytes([(i % 255) + 1 for i in range(300)])),
]


def hx(b):
    return bytes(b).hex()


def dump(name, obj):
    with open(os.path.join(OUT, name), "w", newline="\n") as f:
        json.dump(obj, f, indent=1)
        f.write("\n")


def main():
    msgs, frames = [], []
    for name, kind, fields in MESSAGES:
        p = w.encode_message(kind, fields)
        msgs.append(dict(name=name, msg=kind, type=w.MESSAGES[kind][0], fields=fields,
                         payload_hex=hx(p)))
    dump("messages.json", msgs)

    for name, kind, fields in [m for m in MESSAGES if m[0] in
                               ("hello_basic", "zone_status_busy", "ack", "zone_grant",
                                "command_stop_all")]:
        t, p = w.MESSAGES[kind][0], w.encode_message(kind, fields)
        h = dict(HEADER, type=t, seq=0x1000 + len(frames))
        frames.append(dict(name="frame_" + name, header=h, payload_hex=hx(p),
                           frame_hex=hx(w.encode_frame(h, p))))
    h = dict(HEADER, flags=0x0B, hop_count=2, age_ms=65535)
    frames.append(dict(name="frame_empty_payload", header=h, payload_hex="",
                       frame_hex=hx(w.encode_frame(h, b""))))
    big = bytes(range(230))
    frames.append(dict(name="frame_max_payload", header=HEADER, payload_hex=hx(big),
                       frame_hex=hx(w.encode_frame(HEADER, big))))
    dump("frames.json", frames)

    dump("serial.json", [dict(name=n, link_type=lt, flags=fl, payload_hex=hx(p),
                              wire_hex=hx(w.serial_encode(lt, fl, p)))
                          for n, lt, fl, p in SERIAL])

    good = w.encode_frame(HEADER, b"abc")
    sw = bytearray(w.serial_encode(1, 0, b"hello"))
    bad_crc = bytearray(sw)
    bad_crc[-5] ^= 0x40
    errs = [
        dict(name="bad_magic", kind="frame", hex=hx(bytes([0x59]) + good[1:]), error="magic"),
        dict(name="bad_version", kind="frame", hex=hx(good[:2] + bytes([1]) + good[3:]), error="version"),
        dict(name="truncated_payload", kind="frame", hex=hx(good[:-1]), error="len"),
        dict(name="trailing_bytes", kind="frame", hex=hx(good + b"\x00"), error="len"),
        dict(name="short_header", kind="frame", hex=hx(good[:10]), error="short"),
        dict(name="zero_lifetime", kind="frame", hex=hx(good[:16] + b"\x00\x00" + good[18:]), error="field"),
        dict(name="zero_origin", kind="frame", hex=hx(good[:6] + b"\x00" + good[7:]), error="field"),
        dict(name="serial_bad_crc", kind="serial", hex=hx(bad_crc), error="crc"),
        dict(name="serial_embedded_zero", kind="serial", hex=hx(sw[:3] + b"\x00" + sw[4:]), error="cobs"),
    ]
    dump("errors.json", errs)
    dump("enums.json", w.ENUMS)


if __name__ == "__main__":
    main()
