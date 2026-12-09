"""Try the relay without teleop, a Glyph or a tag: a fake teleop side (the relay with a printing `send`, answering
status requests like the Glyph does) against this package's RelayGlyphLink.

    cd platform/ros2/proximesh_ros && PYTHONPATH=. python integration/relay_selftest.py

Prints what the "board" received and what came back. Uses the real default ports unless you pass others
(--tx-port, --rx-port); stop the real teleop first or choose other ports.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from teleop_mesh_relay import TeleopMeshRelay  # noqa: E402

from proximesh_ros.glyph_link import RELAY_RX_PORT, RELAY_TX_PORT, RelayGlyphLink  # noqa: E402

STATUS = {"t": "mesh", "op": "status", "ok": True, "en": True, "zone": True, "node": 30, "permit": True,
          "held": False, "pos_age": 40}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tx-port", type=int, default=RELAY_TX_PORT)
    ap.add_argument("--rx-port", type=int, default=RELAY_RX_PORT)
    a = ap.parse_args()

    def board(obj):
        print("board <-", obj)
        if obj["op"] == "status":
            relay.feed(STATUS)  # what teleop's line handler does with the Glyph's reply
        return True

    relay = TeleopMeshRelay(board, listen_port=a.tx_port, reply_port=a.rx_port, log=lambda m, lvl="i": print(m))
    link = RelayGlyphLink(tx_port=a.tx_port, rx_port=a.rx_port)
    try:
        for i in range(3):
            link.send_pos(x_mm=1000 + i, y_mm=500, state=2, cxx=900, cyy=900, cxy=0, n_refs=3, ref_bitmap=7,
                          age_ms=10, seq=i, frame_id=1)
            time.sleep(0.1)
        link.request_status()
        time.sleep(0.3)
        print("status back:", link.status)
        print("link:", link.stats())
        print("relay:", relay.stats())
        ok = link.status is not None and relay.stats()["sent"] == 4
    finally:
        link.close()
        relay.stop()
    print("OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
