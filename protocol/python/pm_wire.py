"""ProxiMesh wire codec (IF-WIRE v2), Python mirror of protocol/pm_wire (C99).

Standard library only. Messages are plain dicts using the same field names as
the C structs; the zone pose summary is flattened to pose_* keys. Errors raise
WireError.
"""
import struct

MAGIC = 0x5058
VERSION = 2
HEADER_LEN = 20
MAX_PAYLOAD = 230
INT32_MIN = -(2 ** 31)

T_HELLO, T_RANGE_OBS, T_POSITION_EST = 0x01, 0x10, 0x11
T_ZONE_REQUEST, T_ZONE_GRANT_WAIT, T_ZONE_RENEW = 0x31, 0x32, 0x33
T_ZONE_RELEASE, T_ZONE_CLEARANCE, T_ZONE_STATUS, T_ACK = 0x35, 0x36, 0x37, 0x3F
ZK_GRANT, ZK_WAIT = 1, 2
LEASE_NONE = 0

# Zone enumerations (IF-COORDINATION 4.9/4.10). Values are normative; enums.json
# carries the same table for the C suite.
ZS_BOOT_GRACE, ZS_FREE, ZS_GRANTED, ZS_CLEARING, ZS_UNCERTAIN = 0, 1, 2, 3, 4
WAIT_GRANTED_OTHER, WAIT_OCCUPANCY_UNCERTAIN, WAIT_REQUESTER_POSE_INVALID = 0, 1, 2
WAIT_BOOT_GRACE, WAIT_INTRUSION, WAIT_QUEUE = 3, 4, 5
REL_EXITED, REL_ABORTED_BEFORE_ENTRY = 1, 2
CLR_RELEASE_POSITION, CLR_RESTART_POSITION, CLR_OPERATOR = 1, 2, 3
STATE_LOST, STATE_DEGRADED, STATE_VALID = 0, 1, 2
HEALTH_LOST, HEALTH_DEGRADED, HEALTH_VALID = STATE_LOST, STATE_DEGRADED, STATE_VALID
ACK_OK, ACK_IGNORED = 0, 1

ENUMS = {
    "zone_state": {"BOOT_GRACE": ZS_BOOT_GRACE, "FREE": ZS_FREE, "GRANTED": ZS_GRANTED,
                   "CLEARING": ZS_CLEARING, "UNCERTAIN": ZS_UNCERTAIN},
    "wait_reason": {"GRANTED_OTHER": WAIT_GRANTED_OTHER,
                    "OCCUPANCY_UNCERTAIN": WAIT_OCCUPANCY_UNCERTAIN,
                    "REQUESTER_POSE_INVALID": WAIT_REQUESTER_POSE_INVALID,
                    "BOOT_GRACE": WAIT_BOOT_GRACE, "INTRUSION": WAIT_INTRUSION,
                    "QUEUE": WAIT_QUEUE},
    "release_reason": {"EXITED": REL_EXITED, "ABORTED_BEFORE_ENTRY": REL_ABORTED_BEFORE_ENTRY},
    "clearance_basis": {"RELEASE_POSITION": CLR_RELEASE_POSITION,
                        "RESTART_POSITION": CLR_RESTART_POSITION, "OPERATOR": CLR_OPERATOR},
    "health": {"LOST": HEALTH_LOST, "DEGRADED": HEALTH_DEGRADED, "VALID": HEALTH_VALID},
    "ack_status": {"OK": ACK_OK, "IGNORED": ACK_IGNORED},
}
LINK_MESH_FRAME, LINK_BRIDGE_STATUS, LINK_HOST_CMD = 1, 2, 3
LINK_HOST_TELEMETRY, LINK_LOG = 4, 5
SERIAL_MAX_PAYLOAD = 1024


class WireError(ValueError):
    pass


_HDR_FIELDS = ("net_id", "type", "flags", "origin", "dst", "tx_node", "next_hop",
               "hop_count", "hop_limit", "seq", "age_ms", "lifetime_ms",
               "origin_epoch")
_HDR = struct.Struct("<HBBBBBBBBBBHHHBB")


def encode_header(h, payload_len):
    if payload_len > MAX_PAYLOAD:
        raise WireError("payload too long")
    try:
        return _HDR.pack(MAGIC, VERSION, h["net_id"], h["type"], h["flags"],
                         h["origin"], h["dst"], h["tx_node"], h["next_hop"],
                         h["hop_count"], h["hop_limit"], h["seq"], h["age_ms"],
                         h["lifetime_ms"], h["origin_epoch"], payload_len)
    except struct.error as e:
        raise WireError(str(e))


def decode_header(b):
    if len(b) < HEADER_LEN:
        raise WireError("short header")
    v = _HDR.unpack_from(b)
    if v[0] != MAGIC:
        raise WireError("bad magic")
    if v[1] != VERSION:
        raise WireError("bad version")
    plen = v[15]
    if plen > MAX_PAYLOAD or len(b) != HEADER_LEN + plen:
        raise WireError("bad length")
    h = dict(zip(_HDR_FIELDS, v[2:15]))
    if h["origin"] == 0 or h["lifetime_ms"] == 0:
        raise WireError("invalid field")
    h["payload_len"] = plen
    return h


def encode_frame(h, payload):
    return encode_header(h, len(payload)) + bytes(payload)


def decode_frame(b):
    h = decode_header(b)
    return h, bytes(b[HEADER_LEN:])


# ---- payloads ----
def _fixed(fmt, names):
    s = struct.Struct("<" + fmt)

    def enc(m):
        try:
            return s.pack(*[m[n] for n in names])
        except struct.error as e:
            raise WireError(str(e))

    def dec(b):
        if len(b) != s.size:
            raise WireError("bad length")
        return dict(zip(names, s.unpack(b)))
    return enc, dec, s.size


_POSE = ("pose_mode", "pose_state", "pose_x_mm", "pose_y_mm", "pose_age_ms")
_POSE_FMT = "BBiiH"

_hello = _fixed("BHHIBBbBB", ("role_bitmap", "capabilities", "fw_version", "uptime_s",
                              "battery_pct", "neighbor_count", "tx_power_dbm",
                              "rate", "channel"))
_zone_request = _fixed("IBBBBIII" + _POSE_FMT + "H",
                       ("req_id", "vehicle", "zone", "entry_arm", "exit_arm", "eta_ms",
                        "dwell_ms", "held_lease") + _POSE + ("req_expiry_ms",))
_grant = _fixed("BIIIHI", ("kind", "req_id", "lease_id", "lease_ms", "enter_by_ms",
                           "must_exit_by_ms"))
_wait = _fixed("BIBBH", ("kind", "req_id", "reason", "queue_pos", "retry_after_ms"))
_renew = _fixed("II" + _POSE_FMT, ("held_lease", "req_id") + _POSE)
_release = _fixed("IB" + _POSE_FMT, ("lease_id", "reason") + _POSE)
_clearance = _fixed("IBI", ("lease_id", "basis", "time_ms"))
_ack = _fixed("BBHBB", ("acked_origin", "epoch", "acked_id", "acked_type", "status"))

_RANGE = _fixed("HBBBBiiHIIIB", ("obs_seq", "observer", "peer", "source", "quality",
                                 "raw_mm", "filt_mm", "std_mm", "age_us", "age_unc_us",
                                 "origin_ts_us", "clock_dom"))
_POSEREC = _fixed("BBBBBHiiiIIiIIHBB",
                  ("target", "frame_id", "mode", "state", "n_refs", "ref_bitmap",
                   "x_mm", "y_mm", "z_mm", "cov_xx", "cov_yy", "cov_xy", "age_us",
                   "span_us", "age_unc_10us", "estimator_id", "est_seq"))


def _kinded(codec, kind):
    enc, dec, _ = codec

    def e(m):
        return enc(dict(m, kind=kind))

    def d(b):
        if len(b) >= 1 and b[0] != kind:
            raise WireError("wrong kind")
        m = dec(b)
        del m["kind"]
        return m
    return e, d


def _batch(rec, maxn):
    renc, rdec, rsize = rec

    def e(m):
        recs = m["records"]
        if not 1 <= len(recs) <= maxn:
            raise WireError("bad count")
        return bytes([len(recs), 0]) + b"".join(renc(r) for r in recs)

    def d(b):
        if len(b) < 2:
            raise WireError("short")
        n = b[0]
        if not 1 <= n <= maxn or b[1] != 0:
            raise WireError("bad batch header")
        if len(b) != 2 + n * rsize:
            raise WireError("bad length")
        return {"records": [rdec(b[2 + i * rsize:2 + (i + 1) * rsize]) for i in range(n)]}
    return e, d


def _status_enc(m):
    q, hl = m["queue"], m["health"]
    if len(q) > 4 or len(hl) > 8:
        raise WireError("too many entries")
    try:
        return (struct.pack("<HHBBIIBB", m["epoch"], m["hb_seq"], m["zone_state"],
                            m["holder"], m["lease_id"], m["lease_remaining_ms"],
                            m["run_enable"], len(q)) + bytes(q) + bytes([len(hl)])
                + b"".join(bytes([x["node"], x["health"]]) for x in hl))
    except (struct.error, ValueError) as e:
        raise WireError(str(e))


def _status_dec(b):
    if len(b) < 16:
        raise WireError("short")
    ep, hb, zs, ho, li, lr, re, qn = struct.unpack_from("<HHBBIIBB", b)
    if qn > 4 or len(b) < 16 + qn + 1:
        raise WireError("bad queue")
    q = list(b[16:16 + qn])
    hn = b[16 + qn]
    if hn > 8 or len(b) != 17 + qn + 2 * hn:
        raise WireError("bad health")
    base = 17 + qn
    hl = [{"node": b[base + 2 * i], "health": b[base + 2 * i + 1]} for i in range(hn)]
    return {"epoch": ep, "hb_seq": hb, "zone_state": zs, "holder": ho, "lease_id": li,
            "lease_remaining_ms": lr, "run_enable": re, "queue": q, "health": hl}


# name -> (type code, encode, decode)
MESSAGES = {
    "hello": (T_HELLO, _hello[0], _hello[1]),
    "range_obs": (T_RANGE_OBS,) + _batch(_RANGE, 7),
    "position_est": (T_POSITION_EST,) + _batch(_POSEREC, 2),
    "zone_request": (T_ZONE_REQUEST, _zone_request[0], _zone_request[1]),
    "zone_grant": (T_ZONE_GRANT_WAIT,) + _kinded(_grant, ZK_GRANT),
    "zone_wait": (T_ZONE_GRANT_WAIT,) + _kinded(_wait, ZK_WAIT),
    "zone_renew": (T_ZONE_RENEW, _renew[0], _renew[1]),
    "zone_release": (T_ZONE_RELEASE, _release[0], _release[1]),
    "zone_clearance": (T_ZONE_CLEARANCE, _clearance[0], _clearance[1]),
    "zone_status": (T_ZONE_STATUS, _status_enc, _status_dec),
    "ack": (T_ACK, _ack[0], _ack[1]),
}


# ---- NEIGHBOR_REPORT (0x02, STATE class) ----
# [count u8 (0..16)] then count entries of 6 bytes: node u8, rssi_ewma_dbm i8 (-128 =
# unknown), pdr_q8 u8 (0 = unknown), age_ms u16 (saturating), hops u8 (1 = direct
# neighbour, >= 2 = routing-table entry). Same {"records": [...]} shape as the other
# batches, but no reserved byte and an empty list is valid. Default hop_limit 2, lifetime
# 2000 ms (IF-WIRE 4.2); senders may use a larger hop_limit.
T_NEIGHBOR_REPORT = 0x02
NR_MAX = 16
NR_DEFAULT_HOP_LIMIT = 2
NR_LIFETIME_MS = 2000
NR_RSSI_UNKNOWN = -128

_NBR = _fixed("BbBHB", ("node", "rssi_ewma_dbm", "pdr_q8", "age_ms", "hops"))


def _neighbor_report():
    renc, rdec, rsize = _NBR

    def e(m):
        recs = m["records"]
        if len(recs) > NR_MAX:
            raise WireError("bad count")
        return bytes([len(recs)]) + b"".join(renc(r) for r in recs)

    def d(b):
        if len(b) < 1:
            raise WireError("short")
        n = b[0]
        if n > NR_MAX:
            raise WireError("bad count")
        if len(b) != 1 + n * rsize:
            raise WireError("bad length")
        return {"records": [rdec(b[1 + i * rsize:1 + (i + 1) * rsize]) for i in range(n)]}
    return e, d


MESSAGES["NEIGHBOR_REPORT"] = (T_NEIGHBOR_REPORT,) + _neighbor_report()
# ---- COMMAND (0x34, CONTROL class; IF-WIRE 4.2, 4.6) ----
# command_id u16, target u8 (node ID, 255 = all), opcode u8, args_len u8, args (<= 200 bytes).
# Identity is (header origin, origin_epoch, command_id); a receiver acts on each at most once.
# Opcode 1 STOP: args = reason u8. Other opcodes are unassigned. `args` is bytes when decoded;
# encoding also takes a list of ints.
T_COMMAND = 0x34
CMD_MAX_ARGS = 200
CMD_TARGET_ALL = 255
OP_STOP = 1
STOP_EMERGENCY_BUTTON, STOP_OPERATOR = 1, 2
ENUMS["command_opcode"] = {"STOP": OP_STOP}
ENUMS["stop_reason"] = {"EMERGENCY_BUTTON": STOP_EMERGENCY_BUTTON, "OPERATOR": STOP_OPERATOR}


def _command_enc(m):
    try:
        args = bytes(m["args"])
    except (ValueError, TypeError) as e:
        raise WireError(str(e))
    if len(args) > CMD_MAX_ARGS:
        raise WireError("too many args")
    try:
        return struct.pack("<HBBB", m["command_id"], m["target"], m["opcode"], len(args)) + args
    except struct.error as e:
        raise WireError(str(e))


def _command_dec(b):
    if len(b) < 5:
        raise WireError("short")
    cid, target, opcode, n = struct.unpack_from("<HBBB", b)
    if n > CMD_MAX_ARGS:
        raise WireError("too many args")
    if len(b) != 5 + n:
        raise WireError("bad length")
    return {"command_id": cid, "target": target, "opcode": opcode, "args": bytes(b[5:])}


MESSAGES["COMMAND"] = (T_COMMAND, _command_enc, _command_dec)


def encode_message(name, fields):
    return MESSAGES[name][1](fields)


def decode_message(name, payload):
    return MESSAGES[name][2](bytes(payload))


# ---- serial framing ----
def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def cobs_encode(data):
    """COBS-encode and append the 0x00 delimiter."""
    out = bytearray([0])
    code_at, code = 0, 1
    for b in data:
        if b == 0:
            out[code_at] = code
            code, code_at = 1, len(out)
            out.append(0)
        else:
            out.append(b)
            code += 1
            if code == 0xFF:
                out[code_at] = code
                code, code_at = 1, len(out)
                out.append(0)
    out[code_at] = code
    out.append(0)
    return bytes(out)


def cobs_decode(data):
    data = bytes(data)
    if data and data[-1] == 0:
        data = data[:-1]
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        code = data[i]
        i += 1
        if code == 0:
            raise WireError("cobs: zero code")
        for _ in range(code - 1):
            if i >= n or data[i] == 0:
                raise WireError("cobs: truncated block")
            out.append(data[i])
            i += 1
        if code != 0xFF and i < n:
            out.append(0)
    return bytes(out)


def serial_encode(link_type, flags, payload):
    if len(payload) > SERIAL_MAX_PAYLOAD:
        raise WireError("payload too long")
    raw = struct.pack("<BBH", link_type, flags, len(payload)) + bytes(payload)
    return cobs_encode(raw + struct.pack("<H", crc16(raw)))


def serial_decode(wire):
    raw = cobs_decode(wire)
    if len(raw) < 6:
        raise WireError("short")
    link_type, flags, n = struct.unpack_from("<BBH", raw)
    if len(raw) != n + 6:
        raise WireError("bad length")
    if struct.unpack_from("<H", raw, len(raw) - 2)[0] != crc16(raw[:-2]):
        raise WireError("bad crc")
    return link_type, flags, raw[4:4 + n]
