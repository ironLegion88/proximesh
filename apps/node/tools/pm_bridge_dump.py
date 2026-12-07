#!/usr/bin/env python3
"""Dump the bridge node's USB stream: MESH_FRAME records (with decoded mesh header),
HOST_TELEMETRY and LOG lines. Optionally send a CLI command first.

    python apps/node/tools/pm_bridge_dump.py COM5
    python apps/node/tools/pm_bridge_dump.py COM5 --cmd "set role relay"

Needs pyserial (pip install pyserial) and the repository's protocol/python mirror.
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "protocol", "python"))
import pm_wire  # noqa: E402

LINK = {1: "MESH_FRAME", 2: "BRIDGE_STATUS", 3: "HOST_CMD", 4: "HOST_TELEMETRY", 5: "LOG"}


def show(link, payload):
    if link == 1 and len(payload) >= 15:
        t, qd = struct.unpack_from("<IH", payload)
        mac = payload[6:12].hex(":")
        rssi, ch, n = struct.unpack_from("<bBB", payload, 12)
        frame = payload[15:15 + n]
        try:
            h, body = pm_wire.decode_frame(frame)
            hd = " ".join(f"{k}={v}" for k, v in h.items() if k in
                          ("type", "origin", "dst", "tx_node", "next_hop", "hop_count", "hop_limit", "seq", "age_ms"))
            print(f"MESH rx={t}us qd={qd}us mac={mac} rssi={rssi} ch={ch} len={n} {hd}")
        except Exception as e:  # noqa: BLE001
            print(f"MESH rx={t}us mac={mac} rssi={rssi} ch={ch} len={n} (undecodable: {e}) {frame.hex()}")
    elif link == 4 and len(payload) == 32:
        f = struct.unpack("<BBBBIIIIIII", payload)
        print("TELEM node=%d roles=0x%02x ch=%d nbrs=%d up=%ds rx=%d dup=%d dlv=%d fwd=%d tx=%d rxdrop=%d" % f)
    elif link == 5:
        print("LOG", payload.decode("utf-8", "replace"))
    else:
        print(LINK.get(link, link), payload.hex())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("--baud", type=int, default=115200)  # ignored by native USB
    ap.add_argument("--cmd", help="send this CLI command as a HOST_CMD frame first")
    a = ap.parse_args()
    import serial
    with serial.Serial(a.port, a.baud, timeout=0.2) as s:
        if a.cmd:
            s.write(pm_wire.serial_encode(3, 0, a.cmd.encode()))
        buf = b""
        while True:
            buf += s.read(512)
            while b"\x00" in buf:
                frame, buf = buf.split(b"\x00", 1)
                if not frame:
                    continue
                try:
                    link, _flags, payload = pm_wire.serial_decode(frame)
                    show(link, payload)
                except pm_wire.WireError as e:
                    print("bad record:", e)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
