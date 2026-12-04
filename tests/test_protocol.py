"""Offline protocol tests. These mocks do not replace physical ESP32/UWB validation."""
import importlib.util
from pathlib import Path
import queue
import sys
import tempfile
import types
import unittest

BASE = Path(__file__).resolve().parents[1]
try:
    import serial
except ImportError:
    mock = types.ModuleType("serial")
    mock.SerialException = Exception
    mock.Serial = lambda *a, **kw: None
    ports = types.ModuleType("serial.tools.list_ports")
    ports.comports = lambda: []
    tools = types.ModuleType("serial.tools")
    tools.list_ports = ports
    mock.tools = tools
    sys.modules.update({"serial": mock, "serial.tools": tools,
                        "serial.tools.list_ports": ports})

spec = importlib.util.spec_from_file_location("proximesh_gui", BASE / "host" / "proximesh_gui.py")
gui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gui)


class FakeSender:
    def __init__(self, allowed=True):
        self.lines = []
        self.records = []
        self.file_bytes = bytearray()
        self.size = 0
        self.allowed = allowed

    def write(self, data):
        self.records.append(data)
        if data == b"PC_STATUS\n":
            self.lines += [
                f"SERIAL_STATUS NODE=1 ROLE=ANCHOR PEER=1 FRESH=1 DIST_M=1.100 RAW_M=1.120 ALLOWED={int(self.allowed)} AGE_MS=50\n".encode(),
                b"SERIAL_STATUS_DONE\n"]
        elif data.startswith(b"PC_SEND "):
            self.size = int(data.decode().split()[2])
            self.lines += [f"SERIAL_READY {self.size}\n".encode()]
            if self.size:
                self.lines += [f"SERIAL_CHUNK {min(220, self.size)}\n".encode()]
            else:
                self.lines += [b"SERIAL_SEND_DONE OK 0 CRC32=00000000\n"]
        else:
            self.file_bytes.extend(data)
            remaining = self.size - len(self.file_bytes)
            if remaining > 0:
                self.lines += [f"SERIAL_CHUNK {min(220, remaining)}\n".encode()]
            else:
                self.lines += [b"SERIAL_SEND_DONE OK 234 CRC32=00000000\n"]
        return len(data)

    def readline(self):
        if self.lines:
            return self.lines.pop(0)
        return b""

    def flush(self):
        pass


class FakeGetter:
    def __init__(self, payload):
        self.payload = payload
        self.lines = []

    def write(self, data):
        if data == b"PC_GET\n":
            self.lines = [f"SERIAL_FILE {len(self.payload)}\n".encode(), b"SERIAL_FILE_DONE\n"]
        return len(data)

    def readline(self):
        return self.lines.pop(0) if self.lines else b""

    def read(self, n):
        out, self.payload = self.payload[:n], self.payload[n:]
        return out

    def flush(self):
        pass


class ProtocolTests(unittest.TestCase):
    def test_field_parser(self):
        self.assertEqual(gui.fields("SERIAL_STATUS NODE=2 ALLOWED=0 AGE_MS=1700"),
                         {"NODE":"2", "ALLOWED":"0", "AGE_MS":"1700"})

    def test_sender_refuses_without_distance(self):
        events = queue.Queue()
        worker = gui.NodeWorker(1, "TEST", events)
        conn = FakeSender(allowed=False)
        worker.serial = conn
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "file.bin"
            source.write_bytes(b"hello")
            with self.assertRaisesRegex(RuntimeError, "Transfer blocked"):
                worker.command_send(2, str(source))
        self.assertFalse(any(record.startswith(b"PC_SEND ") for record in conn.records))

    def test_sender_chunk_protocol(self):
        worker = gui.NodeWorker(1, "TEST", queue.Queue())
        conn = FakeSender(allowed=True)
        worker.serial = conn
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "file.bin"
            payload = bytes(range(234))
            source.write_bytes(payload)
            worker.command_send(2, str(source))
            self.assertEqual(bytes(conn.file_bytes), payload)

    def test_download_exact_binary(self):
        worker = gui.NodeWorker(2, "TEST", queue.Queue())
        payload = b"a\x00b\n\xff\x00\r\nend"
        worker.serial = FakeGetter(payload)
        with tempfile.TemporaryDirectory() as root:
            dest = Path(root) / "rx.bin"
            worker.command_get(str(dest))
            self.assertEqual(dest.read_bytes(), payload)


if __name__ == "__main__":
    unittest.main()
