#!/usr/bin/env python3
"""Computer-side serial tool for ProxiMesh ESP-NOW PoC v0.2."""

from __future__ import annotations
import argparse
import pathlib
import sys
import time
from typing import Iterable

try:
    import serial
except ImportError:
    print("Missing dependency. Install it with: python -m pip install pyserial", file=sys.stderr)
    raise SystemExit(2)

BAUD_DEFAULT = 115200
MAX_FILE_BYTES = 128 * 1024


def open_serial(port: str, baud: int):
    ser = serial.Serial(port=port, baudrate=baud, timeout=0.25, write_timeout=120)
    # Avoid intentionally asserting DTR/RTS after opening. Some USB-UART boards
    # still reset on port-open; allow boot messages to finish before commands.
    try:
        ser.dtr = False
        ser.rts = False
    except Exception:
        pass
    time.sleep(2.0)
    ser.reset_input_buffer()
    return ser


def read_line(ser) -> str:
    raw = ser.readline()
    return raw.decode("utf-8", errors="replace").strip()


def wait_for_prefix(ser, prefixes: Iterable[str], timeout: float, echo: bool = True) -> str:
    prefixes = tuple(prefixes)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = read_line(ser)
        if not line:
            continue
        if line.startswith(prefixes):
            return line
        if echo:
            print(f"[node] {line}")
    raise TimeoutError(f"Timed out waiting for serial message starting with {prefixes}")


def read_exact(ser, size: int, timeout: float = 90.0) -> bytes:
    data = bytearray()
    deadline = time.monotonic() + timeout
    while len(data) < size:
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Timed out reading file bytes ({len(data)}/{size})")
        part = ser.read(min(4096, size - len(data)))
        if part:
            data.extend(part)
    return bytes(data)


def cmd_info(args) -> int:
    with open_serial(args.port, args.baud) as ser:
        ser.write(b"PC_INFO\n")
        ser.flush()
        deadline = time.monotonic() + 8
        seen = False
        while time.monotonic() < deadline:
            line = read_line(ser)
            if not line:
                continue
            if line.startswith("SERIAL_INFO "):
                print(line)
                seen = True
            elif line.startswith("SERIAL_PEER "):
                print(line)
            elif line == "SERIAL_INFO_DONE":
                return 0 if seen else 1
            else:
                print(f"[node] {line}")
        raise TimeoutError("Timed out waiting for SERIAL_INFO_DONE")


def cmd_send(args) -> int:
    source = pathlib.Path(args.file)
    if not source.is_file():
        print(f"File not found: {source}", file=sys.stderr)
        return 2
    data = source.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        print(f"File is {len(data)} bytes; v0.2 limit is {MAX_FILE_BYTES} bytes.", file=sys.stderr)
        return 2

    print(f"Sending {source.name} ({len(data)} bytes) from this computer via this node to node {args.destination}...")
    with open_serial(args.port, args.baud) as ser:
        command = f"PC_SEND {args.destination} {len(data)}\n".encode("ascii")
        ser.write(command)
        ser.flush()

        first = wait_for_prefix(ser, ("SERIAL_READY ", "SERIAL_SEND_DONE "),
                                timeout=25, echo=True)
        if first.startswith("SERIAL_SEND_DONE "):
            print(first)
            return 1
        announced_size = int(first.split()[1])
        if announced_size != len(data):
            raise RuntimeError(f"Firmware expected {announced_size} bytes, host has {len(data)}")

        offset = 0
        while offset < len(data):
            line = wait_for_prefix(ser, ("SERIAL_CHUNK ", "SERIAL_SEND_DONE "),
                                   timeout=30, echo=True)
            if line.startswith("SERIAL_SEND_DONE "):
                print(line)
                return 1
            n = int(line.split()[1])
            if n <= 0 or n > 220 or offset + n > len(data):
                raise RuntimeError(f"Invalid requested serial chunk length {n}")
            ser.write(data[offset:offset + n])
            ser.flush()
            offset += n
            if args.progress:
                print(f"\rSerial supplied: {offset}/{len(data)} bytes", end="", flush=True)

        if args.progress:
            print()
        result = wait_for_prefix(ser, ("SERIAL_SEND_DONE ",), timeout=args.transfer_timeout, echo=True)
        print(result)
        return 0 if result.startswith("SERIAL_SEND_DONE OK ") else 1


def cmd_get(args) -> int:
    output = pathlib.Path(args.output)
    with open_serial(args.port, args.baud) as ser:
        ser.write(b"PC_GET\n")
        ser.flush()
        line = wait_for_prefix(ser, ("SERIAL_FILE ", "SERIAL_ERROR "), timeout=10, echo=True)
        if line.startswith("SERIAL_ERROR "):
            print(line, file=sys.stderr)
            return 1
        size = int(line.split()[1])
        if size > MAX_FILE_BYTES:
            raise RuntimeError(f"Node announced an unexpected file size: {size}")
        data = read_exact(ser, size, timeout=args.transfer_timeout)
        # The firmware adds a newline and sentinel after the exact binary payload.
        marker = wait_for_prefix(ser, ("SERIAL_FILE_DONE",), timeout=10, echo=False)
        if marker != "SERIAL_FILE_DONE":
            raise RuntimeError(f"Unexpected file terminator: {marker}")
        output.write_bytes(data)
        print(f"Saved {size} bytes to {output.resolve()}")
        return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Send/retrieve files through an ESP32 ProxiMesh node's USB serial port."
    )
    parser.add_argument("--port", required=True, help="Serial port, e.g. COM5 or /dev/ttyUSB0")
    parser.add_argument("--baud", type=int, default=BAUD_DEFAULT)
    sub = parser.add_subparsers(dest="command", required=True)

    info = sub.add_parser("info", help="Show node ID, MAC address and discovered peers")
    info.set_defaults(func=cmd_info)

    send = sub.add_parser("send", help="Send a computer file through this node to another node")
    send.add_argument("destination", type=int, choices=(1, 2, 3), help="Destination ProxiMesh node ID")
    send.add_argument("file", help="Path of the file to send")
    send.add_argument("--progress", action="store_true", help="Show serial-source progress")
    send.add_argument("--transfer-timeout", type=float, default=120.0)
    send.set_defaults(func=cmd_send)

    get = sub.add_parser("get", help="Download this node's latest received file to the computer")
    get.add_argument("--output", default="received.bin", help="Output filename (default: received.bin)")
    get.add_argument("--transfer-timeout", type=float, default=90.0)
    get.set_defaults(func=cmd_get)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
