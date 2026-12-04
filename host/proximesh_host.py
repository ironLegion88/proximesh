#!/usr/bin/env python3
"""PC serial send/get/inspect utility for ProxiMesh v0.2 and v0.3."""
from __future__ import annotations
import argparse
import pathlib
import sys
import time
import zlib
try:
    import serial
except ImportError:
    print('Install pyserial: python -m pip install pyserial',file=sys.stderr)
    raise SystemExit(2)

MAX_FILE_BYTES=128*1024

def open_port(name,baud):
    s=serial.Serial(name,baud,timeout=0.2,write_timeout=120)
    time.sleep(2.0)
    s.reset_input_buffer()
    return s

def wait(s,prefixes,seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        raw=s.readline()
        if not raw: continue
        line=raw.decode('utf-8','replace').strip()
        if not line: continue
        if any(line.startswith(p) for p in prefixes): return line
        print('[node]',line)
    raise TimeoutError('No expected response: '+str(prefixes))

def exact(s,size,seconds):
    data=bytearray()
    end=time.monotonic()+seconds
    while len(data)<size:
        if time.monotonic()>end: raise TimeoutError(f'Only {len(data)}/{size} bytes received')
        block=s.read(min(4096,size-len(data)))
        if block: data.extend(block)
    return bytes(data)

def cmd_info(a):
    with open_port(a.port,a.baud) as s:
        s.write(b'PC_INFO\n')
        end=time.monotonic()+10
        while time.monotonic()<end:
            line=s.readline().decode('utf-8','replace').strip()
            if not line: continue
            print(line)
            if line=='SERIAL_INFO_DONE': return 0
    return 1

def cmd_send(a):
    src=pathlib.Path(a.file)
    data=src.read_bytes()
    if len(data)>MAX_FILE_BYTES:
        print(f'File size {len(data)} exceeds {MAX_FILE_BYTES} bytes',file=sys.stderr)
        return 2
    with open_port(a.port,a.baud) as s:
        s.write(f'PC_SEND {a.destination} {len(data)}\n'.encode('ascii'))
        s.flush()
        first=wait(s,('SERIAL_READY ','SERIAL_SEND_DONE '),25)
        if first.startswith('SERIAL_SEND_DONE '):
            print(first)
            return 1
        announced=int(first.split()[1])
        if announced!=len(data): raise ValueError('Unexpected file byte count')
        position=0
        while position<len(data):
            msg=wait(s,('SERIAL_CHUNK ','SERIAL_SEND_DONE '),30)
            if msg.startswith('SERIAL_SEND_DONE '):
                print(msg)
                return 1
            chunk=int(msg.split()[1])
            if chunk<1 or chunk>220 or position+chunk>len(data):
                raise ValueError(f'Bad chunk request: {chunk}')
            s.write(data[position:position+chunk])
            s.flush()
            position+=chunk
            if a.progress:
                print(f'\rSupplied to ESP32: {position}/{len(data)} bytes',end='',flush=True)
        if a.progress: print()
        result=wait(s,('SERIAL_SEND_DONE ',),a.timeout)
        print(result)
        print(f'Local CRC32: {zlib.crc32(data):08X}')
        return 0 if result.startswith('SERIAL_SEND_DONE OK ') else 1

def cmd_get(a):
    with open_port(a.port,a.baud) as s:
        s.write(b'PC_GET\n')
        s.flush()
        line=wait(s,('SERIAL_FILE ','SERIAL_ERROR '),10)
        if line.startswith('SERIAL_ERROR '):
            print(line,file=sys.stderr)
            return 1
        size=int(line.split()[1])
        if size<0 or size>MAX_FILE_BYTES: raise ValueError('Bad file length')
        data=exact(s,size,a.timeout)
        marker=wait(s,('SERIAL_FILE_DONE',),10)
        if marker!='SERIAL_FILE_DONE': raise ValueError('Incorrect terminator')
        pathlib.Path(a.output).write_bytes(data)
        print(f'Saved {size} bytes to {a.output} (CRC32 {zlib.crc32(data):08X})')
        return 0

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',required=True,help='ESP32 USB serial port, e.g. COM3')
    p.add_argument('--baud',type=int,default=115200)
    sub=p.add_subparsers(dest='mode',required=True)
    sub.add_parser('info').set_defaults(run=cmd_info)
    send=sub.add_parser('send')
    send.add_argument('destination',type=int,choices=(1,2))
    send.add_argument('file')
    send.add_argument('--progress',action='store_true')
    send.add_argument('--timeout',type=float,default=120)
    send.set_defaults(run=cmd_send)
    get=sub.add_parser('get')
    get.add_argument('--output',default='received.bin')
    get.add_argument('--timeout',type=float,default=90)
    get.set_defaults(run=cmd_get)
    a=p.parse_args()
    try: return a.run(a)
    except (OSError,ValueError,TimeoutError,serial.SerialException) as exc:
        print('Error:',exc,file=sys.stderr)
        return 1

if __name__=='__main__':
    raise SystemExit(main())
