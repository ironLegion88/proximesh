#!/usr/bin/env python3
"""Bench injection of POSITION_EST records into the mesh through a node's USB link.

For bench tests without UWB only. The node (relay or bridge role) broadcasts each record with
its `tx` command, so the coordinator and the car receive it like an estimate from the spatial
pipeline: ROUTE_1D for the car (x = along-route s), MULTILAT_2D for the UGV.

    python apps/node/tools/pm_inject_pose.py COM5 --s 2.5
    python apps/node/tools/pm_inject_pose.py COM5 --s 2.5 --ugv 1.0,0.5

While it runs, type a line and press Enter:
    <metres>                  new car position s, e.g. 2.95
    valid | degraded | lost   state of the car estimate
    ugv <x>,<y> | ugv off     move the UGV estimate (metres) or stop sending it
    pause | resume            stop or restart sending (estimates go stale)
    q                         quit

Needs pyserial (pip install pyserial) and the repository's protocol/python mirror. Defaults
follow apps/common/demo_registration.h (car 6, UGV 30, registration version 1).
"""
import argparse
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "protocol", "python"))
import pm_wire  # noqa: E402

MODE_MULTILAT_2D, MODE_ROUTE_1D = 1, 3  # POSITION_EST modes (protocol/README.md)
STATES = {"lost": pm_wire.STATE_LOST, "degraded": pm_wire.STATE_DEGRADED, "valid": pm_wire.STATE_VALID}


def tx_frame(target, frame_id, mode, state, x_mm, y_mm, sigma_mm, seq):
    """One POSITION_EST record as a HOST_CMD frame carrying `tx 17 255 <hex>`."""
    var = int(sigma_mm) ** 2
    rec = {"target": target, "frame_id": frame_id, "mode": mode, "state": state, "n_refs": 0, "ref_bitmap": 0,
           "x_mm": int(x_mm), "y_mm": int(y_mm), "z_mm": 0, "cov_xx": var, "cov_yy": var, "cov_xy": 0,
           "age_us": 0, "span_us": 0, "age_unc_10us": 0, "estimator_id": 0, "est_seq": seq & 0xFF}
    payload = pm_wire.encode_message("position_est", {"records": [rec]})
    cmd = f"tx {pm_wire.T_POSITION_EST} 255 {payload.hex()}"
    return pm_wire.serial_encode(pm_wire.LINK_HOST_CMD, 0, cmd.encode())


def parse_xy(text):
    x, y = (float(v) for v in text.split(","))
    return x, y


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("port")
    ap.add_argument("--s", type=float, required=True, help="car route position s in metres")
    ap.add_argument("--state", choices=sorted(STATES), default="valid")
    ap.add_argument("--sigma", type=float, default=0.03, help="1-sigma in metres (default 0.03)")
    ap.add_argument("--car", type=int, default=6, help="car node ID (default 6)")
    ap.add_argument("--ugv", help="also send a VALID 2-D estimate for the UGV at x,y metres")
    ap.add_argument("--ugv-id", type=int, default=30)
    ap.add_argument("--frame-id", type=int, default=1, help="registration version (default 1)")
    ap.add_argument("--rate", type=float, default=10.0, help="records per second and target (default 10)")
    a = ap.parse_args()
    st = {"s": a.s, "state": STATES[a.state], "ugv": parse_xy(a.ugv) if a.ugv else None, "send": True,
          "quit": False}

    def read_stdin():
        for line in sys.stdin:
            w = line.strip().lower()
            try:
                if w == "q":
                    break
                if w in STATES:
                    st["state"] = STATES[w]
                elif w in ("pause", "resume"):
                    st["send"] = w == "resume"
                elif w == "ugv off":
                    st["ugv"] = None
                elif w.startswith("ugv "):
                    st["ugv"] = parse_xy(w[4:])
                else:
                    st["s"] = float(w)
            except ValueError:
                print("? <metres> | valid | degraded | lost | ugv <x>,<y> | ugv off | pause | resume | q")
                continue
            print(f"car s={st['s']:.3f} m state={st['state']} ugv={st['ugv']} sending={st['send']}")
        st["quit"] = True

    import serial
    threading.Thread(target=read_stdin, daemon=True).start()
    seq = 0
    with serial.Serial(a.port, 115200, timeout=0) as port:
        print(f"sending car {a.car} s={st['s']:.3f} m at {a.rate} Hz; type a new s, a state, ugv, pause, resume or q")
        while not st["quit"]:
            if st["send"]:
                port.write(tx_frame(a.car, a.frame_id, MODE_ROUTE_1D, st["state"], st["s"] * 1000, 0,
                                    a.sigma * 1000, seq))
                ugv = st["ugv"]
                if ugv:
                    port.write(tx_frame(a.ugv_id, a.frame_id, MODE_MULTILAT_2D, pm_wire.STATE_VALID,
                                        ugv[0] * 1000, ugv[1] * 1000, a.sigma * 1000, seq))
                seq += 1
            data = port.read(4096)  # the node's replies: only failures carry "error"
            if b"error" in data:
                print(data[data.index(b"error"):].split(b"\n")[0].split(b"\x00")[0].decode("ascii", "replace"))
            time.sleep(1.0 / a.rate)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
