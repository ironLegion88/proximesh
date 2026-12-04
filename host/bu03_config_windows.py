#!/usr/bin/env python3
"""BU03-Kit factory-firmware AT helper for Windows (headless boards supported).

Examples:
    py bu03_config_windows.py --list
    py bu03_config_windows.py --port COM12 --role query
    py bu03_config_windows.py --port COM14 --role query
    py bu03_config_windows.py --port COM12 --role anchor
    py bu03_config_windows.py --port COM14 --role tag
    py bu03_config_windows.py --port COM12 --role distance
    py bu03_config_windows.py --port COM12 --role distance --watch --interval 1

The USB-C port labelled TTL is CH340 UART1. Baud: 115200, 8N1, CR+LF.
The separate USB port is for streamed ranging data, not AT commands.
"""
import argparse
import re
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print('Install pyserial: py -m pip install pyserial', file=sys.stderr)
    raise SystemExit(2)


def readable(raw: bytes) -> str:
    # BU03 factory boot log commonly uses Simplified Chinese (GBK/GB18030), not UTF-8.
    return raw.decode('gb18030', errors='replace').strip()


def classify_response(lines: list[str]):
    """Treat only exact standalone 'ERR' and 'OK' as AT command statuses.

    'IIC Error 3' is a boot diagnostic and must never be mistaken for AT 'ERR'.
    """
    tokens = [line.strip().upper() for line in lines]
    if 'OK' in tokens:
        return 'OK'
    if 'ERR' in tokens:
        return 'ERR'
    return 'NO_STATUS'


def read_for(ser, seconds: float) -> list[str]:
    end = time.monotonic() + seconds
    lines: list[str] = []
    while time.monotonic() < end:
        raw = ser.readline()
        if raw:
            line = readable(raw)
            if line:
                print('<<<', line)
                lines.append(line)
        else:
            time.sleep(0.02)
    return lines


def at(ser, command: str, wait: float = 1.6, *, allow_boot_log: bool = False) -> list[str]:
    # Drop unrelated output from earlier requests; then send with correct line endings.
    ser.reset_input_buffer()
    print('>>>', command)
    ser.write((command + '\r\n').encode('ascii'))
    ser.flush()
    lines = read_for(ser, wait)
    state = classify_response(lines)
    if state == 'ERR':
        raise RuntimeError(f'{command} returned a standalone ERR')
    if state == 'NO_STATUS' and not allow_boot_log:
        raise RuntimeError(f'{command} did not return a standalone OK; see output above')
    return lines


def query_config(ser, retries: int = 2) -> None:
    for command in ('AT', 'AT+GETUWBMODE', 'AT+GETCFG'):
        for attempt in range(retries):
            try:
                at(ser, command, wait=2.0)
                break
            except RuntimeError:
                if attempt + 1 == retries:
                    raise
                print('...Board not ready; retrying after 1.5s')
                time.sleep(1.5)


def extract_distance(lines: list[str]):
    for line in lines:
        match = re.search(r'\bdistance\s*[:=]\s*(-?\d+(?:\.\d+)?)', line, re.I)
        if match:
            return float(match.group(1))
    return None


def distance(ser):
    lines = at(ser, 'AT+DISTANCE', wait=1.8)
    result = extract_distance(lines)
    if result is None:
        print('No numeric distance in this response. Check anchor/tag roles and that both are powered.')
    else:
        print(f'DISTANCE_REPORTED {result:.6f} (compare with physical separation; verify units)')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--list', action='store_true', help='List visible Windows serial ports')
    p.add_argument('--port', help='BU03-Kit TTL port, e.g. COM12')
    p.add_argument('--role', choices=('anchor', 'tag', 'query', 'distance'), default='query')
    p.add_argument('--baud', type=int, default=115200)
    p.add_argument('--watch', action='store_true', help='Continuously poll AT+DISTANCE (anchor only)')
    p.add_argument('--interval', type=float, default=1.0, help='Seconds between distance polls')
    args = p.parse_args()
    if args.list:
        for item in list_ports.comports():
            print(f'{item.device}: {item.description} ({item.hwid})')
        return 0
    if not args.port:
        p.error('--port required unless --list is used')
    if args.watch and args.role != 'distance':
        p.error('--watch requires --role distance')
    if args.interval <= 0:
        p.error('--interval must be positive')

    print(f'BU03 TTL/CH340 port={args.port}, baud={args.baud}, operation={args.role}')
    print('Close Arduino Serial Monitor/other utilities before opening this COM port.')
    try:
        with serial.Serial(args.port, args.baud, timeout=0.18, write_timeout=2) as ser:
            time.sleep(0.5)
            if args.role == 'query':
                query_config(ser)
                print('\nQuery complete; no settings changed.')
            elif args.role == 'distance':
                if args.watch:
                    print('Polling ranging data; press Ctrl+C to stop. Both BU03-Kits must be powered.')
                    while True:
                        distance(ser)
                        time.sleep(args.interval)
                else:
                    distance(ser)
            else:
                print(f'Configuring {args.role.upper()} and saving...')
                at(ser, 'AT')
                at(ser, 'AT+SETUWBMODE=0')
                cfg = 'AT+SETCFG=0,1,1,1' if args.role == 'anchor' else 'AT+SETCFG=0,0,1,1'
                at(ser, cfg)
                # AT+SAVE often returns OK, then automatically resets the board.
                # Boot logs can include 'IIC Error 3' and Chinese text: NOT AT ERR.
                at(ser, 'AT+SAVE', wait=3.0)
                print('AT+SAVE acknowledged. Waiting for reboot to finish...')
                time.sleep(3.0)
                query_config(ser, retries=3)
                print(f'\n{args.role.upper()} configuration saved and queried.')
    except KeyboardInterrupt:
        print('\nStopped.')
        return 0
    except (serial.SerialException, RuntimeError, OSError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
