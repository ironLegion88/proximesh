"""Run the UGV UWB pipeline without ROS: tag -> 2-D fix -> UGV Glyph `pos`, with a one-line summary per second.

    python -m proximesh_ros.bench --tag /dev/ttyACM0 --glyph /dev/ttyACM1 --config ugv_uwb.json
    python -m proximesh_ros.bench --tag COM29 --config ugv_uwb.json            (no Glyph: solve and print only)
    python -m proximesh_ros.bench --tag /dev/ttyACM0 --glyph-link relay --config ugv_uwb.json   (through teleop --mesh-relay)

`--log FILE` writes one JSON line per block with the raw solver fix and the filtered one.

Needs pyserial and the core/loc library (PM_LOC_LIB or a colcon install).
"""
from __future__ import annotations

import argparse
import json
import time

from .glyph_link import GLYPH_LINKS, RELAY_RX_PORT, RELAY_TX_PORT, open_link
from .pmloc import VALIDITY_NAMES
from .ugv_uwb import UgvUwbBridge, UwbConfig


def estimate_record(e, wall_s: float) -> dict:
    """One log line: the raw solver fix and the published (filtered) one, in metres."""
    r, f = e.raw or e.fix, e.fix
    return {"t": round(wall_s, 3), "block": e.block, "seq": e.seq, "validity": f.validity_name,
            "n": f.n_used, "hdop": round(f.hdop, 2), "rms_m": round(f.rms_m, 3), "reasons": f.reasons,
            "filter": e.filter_state,
            "raw": {"validity": r.validity_name, "x": round(r.x, 3), "y": round(r.y, 3)},
            "x": round(f.x, 3), "y": round(f.y, 3), "vx": round(e.vx, 3), "vy": round(e.vy, 3),
            "pxx": round(f.pxx, 5), "pxy": round(f.pxy, 5), "pyy": round(f.pyy, 5)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", required=True, help="Qorvo tag serial port (the DWM3001CDK's J20 USB)")
    ap.add_argument("--glyph", help="UGV controller Glyph USB port; omit to only solve and print")
    ap.add_argument("--glyph-link", choices=GLYPH_LINKS, default="serial",
                    help="serial (--glyph port), relay (UDP to jetson/teleop.py) or none")
    ap.add_argument("--relay-tx-port", type=int, default=RELAY_TX_PORT, help="relay: UDP port teleop listens on")
    ap.add_argument("--relay-rx-port", type=int, default=RELAY_RX_PORT, help="relay: UDP port to listen on")
    ap.add_argument("--config", required=True, help="anchor configuration (JSON)")
    ap.add_argument("--log", help="write one JSON line per ranging block (raw and filtered fix) to this file")
    ap.add_argument("--secs", type=float, default=0, help="stop after this many seconds (0 = run until Ctrl+C)")
    a = ap.parse_args(argv)

    import serial  # pyserial
    cfg = UwbConfig.load(a.config)
    tag = serial.Serial(a.tag, 115200, timeout=0.02)
    glyph = open_link(a.glyph_link, a.glyph or "", a.relay_tx_port, a.relay_rx_port)
    counts = {name: 0 for name in VALIDITY_NAMES.values()}
    log = open(a.log, "w", encoding="utf-8") if a.log else None

    def on_estimate(e, now):
        counts[e.fix.validity_name] += 1
        if log is not None:
            log.write(json.dumps(estimate_record(e, time.time())) + "\n")
            log.flush()

    bridge = UgvUwbBridge(cfg, tag, glyph, on_estimate=on_estimate)
    t0 = time.monotonic()
    next_print = t0 + 1.0
    try:
        while not a.secs or time.monotonic() - t0 < a.secs:
            bridge.step()
            now = time.monotonic()
            if now >= next_print:
                next_print += 1.0
                e = bridge.last
                fix = (f"{e.fix.validity_name:8s} x={e.fix.x:6.2f} y={e.fix.y:6.2f} hdop={e.fix.hdop:4.1f} "
                       f"rms={e.fix.rms_m:4.2f} n={e.fix.n_used} filter={e.filter_state} "
                       f"{','.join(e.fix.reasons)}") if e else "no block yet"
                line = f"{now - t0:6.1f}s {fix} | {counts}"
                if glyph is not None:
                    st = glyph.status or {}
                    zs, cnt = st.get("zs", {}), st.get("cnt", {})
                    age = glyph.status_age_s()
                    line += (f" | glyph node={st.get('node')} permit={st.get('permit')} zone_state={zs.get('state')}"
                             f" pos_fwd={cnt.get('pos')} pos_drop={cnt.get('pos_drop')} refused={glyph.refused}"
                             f" status_age={'none' if age is None else f'{age:.1f}s'}")
                print(line, flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        print(json.dumps({"tag_bytes": bridge.tag_bytes, "blocks": bridge.pipeline.blocks,
                          "validity": counts, "parser": bridge.pipeline.parser_counters,
                          "glyph_sent": glyph.sent if glyph else None,
                          "glyph_link": glyph.stats() if glyph else None,
                          "glyph_refusals": list(glyph.refusals) if glyph else None}))
        tag.close()
        if log is not None:
            log.close()
        if glyph is not None:
            glyph.close()


if __name__ == "__main__":
    main()
