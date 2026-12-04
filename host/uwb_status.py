#!/usr/bin/env python3
"""Inspect ProxiMesh v0.3 UWB distance and UART frame diagnostics."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime
import sys
import time

try:
    import serial
except ImportError:
    print("Install pyserial: python -m pip install pyserial", file=sys.stderr)
    raise SystemExit(2)


def capture(ser, sentinel="SERIAL_UWB_DONE", seconds=3.0):
    lines = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        data = ser.readline()
        if not data:
            continue
        line = data.decode("utf-8", "replace").strip()
        if line:
            lines.append(line)
            if line == sentinel:
                break
    return lines


def fields(line):
    return {k: v for k, v in (item.split("=", 1) for item in line.split()[1:] if "=" in item)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", required=True, help="ESP32 USB serial port (not BU03 USB port)")
    p.add_argument("--baud", default=115200, type=int)
    p.add_argument("--interval", default=1.0, type=float)
    p.add_argument("--count", default=1, type=int, help="Number of samples; 0 for continuous")
    p.add_argument("--csv", help="Optional output CSV for later experiment analysis")
    p.add_argument("--raw", action="store_true", help="Enable periodic hex frame dumps on anchor")
    args = p.parse_args()
    if args.interval < 0.2:
        p.error("--interval must be at least 0.2 seconds")

    out = open(args.csv, "w", newline="", encoding="utf-8") if args.csv else None
    writer = csv.DictWriter(out, fieldnames=["timestamp", "role", "distance_m", "fresh", "age_ms",
                                                  "uart_bytes", "good_frames", "bad_format", "bad_checksum", "raw_mm"]) if out else None
    if writer:
        writer.writeheader()

    try:
        with serial.Serial(args.port, args.baud, timeout=0.2, write_timeout=5) as ser:
            time.sleep(2)
            ser.reset_input_buffer()
            if args.raw:
                ser.write(b"PC_UWB_RAW ON\n")
                ser.flush()
                time.sleep(0.2)
                ser.reset_input_buffer()
            sample = 0
            while args.count == 0 or sample < args.count:
                ser.write(b"PC_DISTANCES\n")
                ser.flush()
                lines = capture(ser)
                data = next((fields(line) for line in lines if line.startswith("SERIAL_UWB ROLE=")), None)
                diag = next((fields(line) for line in lines if line.startswith("SERIAL_UWB_DIAG ")), {})
                for line in lines:
                    if line.startswith("UWB_UART2_HEX "):
                        print(line)
                if not data:
                    print("No v0.3 distance response; check that firmware was patched and flashed")
                else:
                    timestamp = datetime.now().isoformat(timespec="seconds")
                    print(f"{timestamp} role={data.get('ROLE')} fresh={data.get('FRESH')} "
                          f"distance={data.get('DIST_M')}m age={data.get('AGE_MS')}ms "
                          f"frames={diag.get('GOOD_FRAMES', '-')} "
                          f"crc_warn={diag.get('BAD_CHECKSUM', '-')}")
                    if writer:
                        writer.writerow({
                            "timestamp": timestamp, "role": data.get("ROLE"),
                            "distance_m": data.get("DIST_M"), "fresh": data.get("FRESH"),
                            "age_ms": data.get("AGE_MS"), "uart_bytes": diag.get("UART_BYTES"),
                            "good_frames": diag.get("GOOD_FRAMES"), "bad_format": diag.get("BAD_FORMAT"),
                            "bad_checksum": diag.get("BAD_CHECKSUM"), "raw_mm": diag.get("RAW_MM")
                        })
                        out.flush()
                sample += 1
                if args.count == 0 or sample < args.count:
                    time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if out:
            out.close()


if __name__ == "__main__":
    main()
