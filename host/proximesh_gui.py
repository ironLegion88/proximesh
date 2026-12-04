#!/usr/bin/env python3
"""ProxiMesh v0.4 desktop application, Windows-friendly Tkinter + pyserial.

One persistent USB serial session per ESP32. All node I/O lives on background
threads, so file transfers and UWB queries do not freeze the window.
"""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import zlib

try:
    import serial
    from serial.tools import list_ports
except ImportError as exc:
    raise SystemExit("Missing pyserial. Run: py -m pip install pyserial") from exc

BAUD = 115200
MAX_FILE = 128 * 1024
BG, PANEL, PANEL2 = "#0B1220", "#142033", "#1C2C42"
FG, MUTED = "#EDF4FF", "#95A8C0"
CYAN, GREEN, RED, AMBER = "#65D6E8", "#6EE7B7", "#FF7784", "#F8C57A"


def fields(line: str) -> dict[str, str]:
    return dict(item.split("=", 1) for item in line.split()[1:] if "=" in item)


def port_names():
    return [p.device for p in list_ports.comports()]


class NodeWorker(threading.Thread):
    def __init__(self, node_id: int, port: str, events: queue.Queue):
        super().__init__(daemon=True, name=f"node{node_id}-serial")
        self.node_id, self.port, self.events = node_id, port, events
        self.commands: queue.Queue = queue.Queue()
        self.halt = threading.Event()
        self.serial = None

    def emit(self, kind, **values):
        self.events.put((kind, self.node_id, values))

    def request(self, command: str, **kwargs):
        self.commands.put((command, kwargs))

    def close(self):
        self.halt.set()
        self.request("quit")

    def read_line(self) -> str:
        line = self.serial.readline()
        return line.decode("utf-8", errors="replace").strip()

    def expect(self, prefixes: tuple[str, ...], timeout: float) -> str:
        until = time.monotonic() + timeout
        while time.monotonic() < until and not self.halt.is_set():
            line = self.read_line()
            if not line:
                continue
            if line.startswith(prefixes):
                return line
            if line.startswith("SERIAL_ERROR "):
                raise RuntimeError(line)
            # Other traffic includes normal boot/status logs and optional UART diagnostics.
        raise TimeoutError(f"Node {self.node_id} timed out waiting for {prefixes}")

    def command_status(self):
        self.serial.write(b"PC_STATUS\n")
        self.serial.flush()
        data = self.expect(("SERIAL_STATUS ",), 3.0)
        self.expect(("SERIAL_STATUS_DONE",), 1.5)
        result = fields(data)
        self.emit("status", status=result)
        return result

    def command_send(self, destination: int, source: str):
        path = Path(source)
        size = path.stat().st_size
        if size > MAX_FILE:
            raise ValueError(f"Maximum file size is {MAX_FILE:,} bytes (128 KiB).")
        if size < 0:
            raise ValueError("Invalid file length")
        gate = self.command_status()
        if gate.get("ALLOWED") != "1":
            raise RuntimeError("Transfer blocked: UWB distance is above 2 m, stale, or the peer is absent.")
        self.emit("log", message=f"Sending {path.name} ({size:,} bytes) to Node {destination}")
        self.serial.write(f"PC_SEND {destination} {size}\n".encode("ascii"))
        self.serial.flush()
        first = self.expect(("SERIAL_READY ", "SERIAL_SEND_DONE "), 15.0)
        if first.startswith("SERIAL_SEND_DONE "):
            raise RuntimeError(first)
        announced = int(first.split()[1])
        if announced != size:
            raise RuntimeError("Firmware reported an unexpected source length")
        written = 0
        checksum = 0
        with path.open("rb") as file:
            while written < size:
                message = self.expect(("SERIAL_CHUNK ", "SERIAL_SEND_DONE "), 35)
                if message.startswith("SERIAL_SEND_DONE "):
                    raise RuntimeError(message)
                amount = int(message.split()[1])
                if not 1 <= amount <= 220 or written + amount > size:
                    raise RuntimeError(f"Invalid chunk request from firmware: {amount}")
                chunk = file.read(amount)
                if len(chunk) != amount:
                    raise OSError("File changed during transfer")
                self.serial.write(chunk)
                self.serial.flush()
                checksum = zlib.crc32(chunk, checksum)
                written += amount
                self.emit("progress", done=written, total=size)
        result = self.expect(("SERIAL_SEND_DONE ",), 120)
        if not result.startswith("SERIAL_SEND_DONE OK "):
            raise RuntimeError(result)
        self.emit("log", message=f"Transfer complete, CRC32 {checksum:08X}")

    def command_get(self, destination: str):
        self.serial.write(b"PC_GET\n")
        self.serial.flush()
        header = self.expect(("SERIAL_FILE ", "SERIAL_ERROR "), 10)
        if header.startswith("SERIAL_ERROR "):
            raise RuntimeError(header)
        size = int(header.split()[1])
        if not 0 <= size <= MAX_FILE:
            raise RuntimeError(f"Receiver gave invalid file size {size}")
        # Binary must be read in exact byte counts; do NOT use readline here.
        buffer = bytearray()
        last = time.monotonic()
        while len(buffer) < size:
            chunk = self.serial.read(min(4096, size - len(buffer)))
            if chunk:
                buffer.extend(chunk)
                last = time.monotonic()
                self.emit("progress", done=len(buffer), total=max(size, 1))
            elif time.monotonic() - last > 20:
                raise TimeoutError(f"USB download stalled at {len(buffer)}/{size} bytes")
        self.expect(("SERIAL_FILE_DONE",), 6.0)
        path = Path(destination)
        temp = path.with_name(path.name + ".part")
        temp.write_bytes(buffer)
        temp.replace(path)
        self.emit("log", message=f"Saved {size:,} bytes to {path}, CRC32 {zlib.crc32(buffer):08X}")

    def run(self):
        try:
            # DTR/RTS pre-initialized to inactive. The operating system or
            # USB-UART hardware can still produce a short reset at port open.
            port = serial.Serial(port=None, baudrate=BAUD, timeout=0.12, write_timeout=8)
            port.dtr = False
            port.rts = False
            port.port = self.port
            port.open()
            self.serial = port
            time.sleep(1.8)
            port.reset_input_buffer()
            self.emit("connected", port=self.port)
            next_poll = 0.0
            while not self.halt.is_set():
                try:
                    action, kwargs = self.commands.get(timeout=0.08)
                except queue.Empty:
                    action, kwargs = None, {}
                if action == "quit":
                    break
                if action:
                    self.emit("busy", busy=True, action=action)
                    try:
                        if action == "send":
                            self.command_send(kwargs["destination"], kwargs["file"])
                            self.emit("success", message="File successfully transferred")
                        elif action == "get":
                            self.command_get(kwargs["output"])
                            self.emit("success", message="File downloaded")
                        elif action == "refresh":
                            self.command_status()
                    except Exception as exc:
                        self.emit("error", message=f"{action}: {exc}")
                    finally:
                        self.emit("busy", busy=False, action=action)
                        next_poll = time.monotonic() + 0.6
                elif time.monotonic() >= next_poll:
                    try:
                        self.command_status()
                    except (OSError, TimeoutError, ValueError, serial.SerialException) as exc:
                        self.emit("warn", message=f"Status polling: {exc}")
                    next_poll = time.monotonic() + 1.0
        except Exception as exc:
            self.emit("error", message=f"Could not open {self.port}: {exc}")
        finally:
            if self.serial is not None:
                try:
                    self.serial.close()
                except Exception:
                    pass
            self.emit("disconnected")


def run_uwb_operation(port_name: str, action: str, emit):
    """Use the BU03's factory AT interface; call only from a background thread."""
    def send_at(ser, command: str, seconds=1.7):
        ser.reset_input_buffer()
        emit(f">>> {command}")
        ser.write((command + "\r\n").encode("ascii"))
        ser.flush()
        lines = []
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            raw = ser.readline()
            if raw:
                line = raw.decode("gb18030", errors="replace").strip()
                if line:
                    lines.append(line)
                    emit(f"<<< {line}")
        normalized = [line.strip().upper() for line in lines]
        if "ERR" in normalized:
            raise RuntimeError(f"{command}: BU03 returned ERR")
        if "OK" not in normalized:
            raise RuntimeError(f"{command}: no OK acknowledgement")
        return lines

    with serial.Serial(port_name, 115200, timeout=0.13, write_timeout=5) as ser:
        time.sleep(0.5)
        if action in ("query", "distance"):
            commands = ["AT", "AT+GETUWBMODE", "AT+GETCFG"] if action == "query" else ["AT+DISTANCE"]
            for command in commands:
                send_at(ser, command)
        elif action in ("anchor", "tag"):
            for command in ["AT", "AT+SETUWBMODE=0",
                            "AT+SETCFG=0,1,1,1" if action == "anchor" else "AT+SETCFG=0,0,1,1",
                            "AT+SAVE"]:
                send_at(ser, command, seconds=3.0 if command == "AT+SAVE" else 1.7)
            emit("Waiting for BU03 restart after SAVE...")
            time.sleep(3)
            for command in ("AT", "AT+GETUWBMODE", "AT+GETCFG"):
                send_at(ser, command, seconds=2.0)
        else:
            raise ValueError(f"Unsupported UWB action: {action}")


class NodeCard(tk.Frame):
    def __init__(self, master, node_id: int, app):
        super().__init__(master, bg=PANEL, highlightthickness=1, highlightbackground="#2B435F")
        self.app, self.node_id = app, node_id
        self.connected = False
        self.busy = False
        self.allowed = False
        self.status = {}

        title_row = tk.Frame(self, bg=PANEL)
        title_row.pack(fill="x", padx=18, pady=(16, 8))
        tk.Label(title_row, text=f"NODE 0{node_id}", bg=PANEL, fg=FG,
                 font=("Segoe UI Semibold", 18)).pack(side="left")
        self.conn_text = tk.Label(title_row, text="● DISCONNECTED", fg=MUTED, bg=PANEL,
                                  font=("Segoe UI", 9, "bold"))
        self.conn_text.pack(side="right")

        self.port = ttk.Combobox(self, width=18, state="readonly", font=("Segoe UI", 10))
        self.port.pack(fill="x", padx=18, pady=(0, 8))
        self.port.set("COM3" if node_id == 1 else "COM15")
        self.connect_btn = ttk.Button(self, text="Connect", command=lambda: app.toggle_node(node_id))
        self.connect_btn.pack(fill="x", padx=18, pady=(0, 15))

        tk.Label(self, text="PHYSICAL DISTANCE", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=18)
        self.distance = tk.Label(self, text="— m", bg=PANEL, fg=FG,
                                 font=("Segoe UI Semibold", 30))
        self.distance.pack(anchor="w", padx=16, pady=(3, 0))
        self.gate = tk.Label(self, text="WAITING FOR UWB", bg=PANEL2, fg=MUTED,
                             font=("Segoe UI Semibold", 9), padx=10, pady=5)
        self.gate.pack(anchor="w", padx=18, pady=(1, 12))
        self.ruler = tk.Canvas(self, bg=PANEL, width=420, height=31, highlightthickness=0)
        self.ruler.pack(fill="x", padx=16, pady=(0, 8))
        self.ruler.bind("<Configure>", lambda e: self.draw_ruler())

        self.details = tk.Label(self, text="Peer: --    UWB: --", bg=PANEL, fg=MUTED,
                                anchor="w", font=("Consolas", 10))
        self.details.pack(fill="x", padx=18, pady=(0, 14))
        actions = tk.Frame(self, bg=PANEL)
        actions.pack(fill="x", padx=18, pady=(0, 9))
        self.send_btn = ttk.Button(actions, text="Send file →", command=lambda: app.send_file(node_id))
        self.send_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.get_btn = ttk.Button(actions, text="Download ↓", command=lambda: app.download(node_id))
        self.get_btn.pack(side="left", expand=True, fill="x", padx=(5, 0))
        self.progress = ttk.Progressbar(self, maximum=100, mode="determinate", style="Transfer.Horizontal.TProgressbar")
        self.progress.pack(fill="x", padx=18, pady=(0, 5))
        self.activity = tk.Label(self, text="Ready to connect", fg=MUTED, bg=PANEL,
                                 font=("Segoe UI", 9), anchor="w")
        self.activity.pack(fill="x", padx=18, pady=(0, 17))
        self.update_buttons()

    def update_buttons(self):
        self.send_btn.config(state="normal" if self.connected and not self.busy and self.allowed and
                             self.status.get("RX_BUSY") != "1" else "disabled")
        self.get_btn.config(state="normal" if self.connected and not self.busy and
                            self.status.get("RX_BUSY") != "1" else "disabled")
        self.connect_btn.config(text="Disconnect" if self.connected else "Connect")
        self.port.config(state="disabled" if self.connected else "readonly")

    def set_connection(self, connected: bool):
        self.connected = connected
        self.conn_text.config(text="● CONNECTED" if connected else "● DISCONNECTED",
                              fg=GREEN if connected else MUTED)
        if not connected:
            self.allowed = False
            self.status = {}
            self.distance.config(text="— m")
            self.gate.config(text="NOT CONNECTED", fg=MUTED)
        self.update_buttons()
        self.draw_ruler()

    def set_status(self, info: dict[str,str]):
        self.status = info
        self.allowed = info.get("ALLOWED") == "1"
        fresh = info.get("FRESH") == "1"
        try:
            distance = float(info.get("DIST_M", "-1"))
        except ValueError:
            distance = -1.0
        if fresh and distance >= 0:
            self.distance.config(text=f"{distance:.2f} m")
            if self.allowed:
                self.gate.config(text="WITHIN 2 M · TRANSFER ENABLED", fg=GREEN)
            elif info.get("PEER") != "1":
                self.gate.config(text="NO ACTIVE PEER · BLOCKED", fg=AMBER)
            else:
                self.gate.config(text="RANGE LIMIT · TRANSFER BLOCKED", fg=RED)
        else:
            self.distance.config(text="— m")
            self.gate.config(text="NO FRESH UWB · BLOCKED", fg=AMBER)
        self.details.config(text=f"Peers: {info.get('PEER', '--')}    "
                                 f"Raw: {info.get('RAW_M', '--')} m    "
                                 f"Age: {info.get('AGE_MS', '--')} ms")
        self.update_buttons()
        self.draw_ruler()

    def draw_ruler(self):
        c = self.ruler
        c.delete("all")
        width = max(160, c.winfo_width() - 10)
        start, end, y = 4, width - 4, 9
        c.create_line(start, y, end, y, fill="#43556D", width=5)
        threshold_x = start + (end - start) * 2.0 / 5.0
        c.create_line(threshold_x, 1, threshold_x, 19, fill=AMBER, width=2)
        c.create_text(start, 26, text="0 m", fill=MUTED, anchor="w", font=("Segoe UI", 8))
        c.create_text(threshold_x, 26, text="2 m limit", fill=AMBER, font=("Segoe UI", 8))
        c.create_text(end, 26, text="5 m+", fill=MUTED, anchor="e", font=("Segoe UI", 8))
        try:
            d = float(self.status.get("DIST_M", "-1"))
        except ValueError:
            d = -1
        if self.status.get("FRESH") == "1" and d >= 0:
            x = start + (end - start) * max(0, min(d / 5.0, 1))
            c.create_oval(x-7, y-7, x+7, y+7, fill=GREEN if self.allowed else RED, outline=PANEL, width=2)


class ProxiMeshApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("ProxiMesh Studio · v0.4")
        self.root.geometry("1110x850")
        self.root.minsize(870, 720)
        self.root.configure(bg=BG)
        self.events = queue.Queue()
        self.workers: dict[int,NodeWorker] = {}
        self.log_file = None
        self.log_writer = None
        self.uwb_busy = False

        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")
        self.style.configure("TButton", background=PANEL2, foreground=FG, borderwidth=0,
                             font=("Segoe UI Semibold", 10), padding=(12, 9))
        self.style.map("TButton", background=[("active", "#29435E")],
                       foreground=[("disabled", "#6D7E96")])
        self.style.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2,
                             foreground=FG, arrowcolor=FG, padding=4, selectbackground=PANEL2,
                             selectforeground=FG)
        self.style.map("TCombobox", fieldbackground=[("readonly", PANEL2), ("disabled", PANEL2)],
                       foreground=[("readonly", FG), ("disabled", MUTED)],
                       selectbackground=[("readonly", PANEL2)],
                       selectforeground=[("readonly", FG)])
        self.style.configure("Transfer.Horizontal.TProgressbar", background=CYAN,
                             troughcolor="#28384B", borderwidth=0, thickness=9)

        shell = tk.Frame(self.root, bg=BG)
        shell.pack(fill="both", expand=True, padx=24, pady=19)
        row = tk.Frame(shell, bg=BG)
        row.pack(fill="x", pady=(0, 16))
        tk.Label(row, text="ProxiMesh", bg=BG, fg=FG,
                 font=("Segoe UI Semibold", 27)).pack(side="left")
        tk.Label(row, text="STUDIO  /  UWB GATED TRANSFERS", bg=BG, fg=CYAN,
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=18, pady=(9, 0))
        ttk.Button(row, text="Refresh COM ports", command=self.refresh_ports).pack(side="right", pady=6)

        desc = tk.Label(shell, text="ESP-NOW peer-to-peer file sharing  ·  hard 2.00 m measured-distance gate  ·  no router", 
                        fg=MUTED, bg=BG, font=("Segoe UI", 10))
        desc.pack(anchor="w", pady=(0, 15))

        cards = tk.Frame(shell, bg=BG)
        cards.pack(fill="x", pady=(0, 17))
        cards.grid_columnconfigure(0, weight=1, uniform="nodes")
        cards.grid_columnconfigure(1, weight=1, uniform="nodes")
        self.cards = {}
        for index in (1, 2):
            card = NodeCard(cards, index, self)
            card.grid(row=0, column=index - 1, sticky="nsew", padx=(0, 7) if index == 1 else (7, 0))
            self.cards[index] = card

        extras = tk.Frame(shell, bg=PANEL, highlightthickness=1, highlightbackground="#2B435F")
        extras.pack(fill="x", pady=(0, 14))
        tk.Label(extras, text="BU03-KIT TOOLS", bg=PANEL, fg=FG,
                 font=("Segoe UI Semibold", 11)).pack(anchor="w", padx=14, pady=(12, 4))
        tools = tk.Frame(extras, bg=PANEL)
        tools.pack(fill="x", padx=14, pady=(0, 13))
        self.anchor_port = ttk.Combobox(tools, width=11, state="readonly")
        self.anchor_port.set("COM12")
        self.anchor_port.pack(side="left", padx=(0, 6))
        ttk.Button(tools, text="Query anchor", command=lambda: self.uwb_action("anchor", "query")).pack(side="left", padx=(0, 6))
        ttk.Button(tools, text="Read range", command=lambda: self.uwb_action("anchor", "distance")).pack(side="left", padx=(0, 15))
        self.tag_port = ttk.Combobox(tools, width=11, state="readonly")
        self.tag_port.set("COM14")
        self.tag_port.pack(side="left", padx=(0, 6))
        ttk.Button(tools, text="Query tag", command=lambda: self.uwb_action("tag", "query")).pack(side="left", padx=(0, 15))
        ttk.Button(tools, text="Configure roles...", command=self.configure_roles).pack(side="left")
        controls = tk.Frame(shell, bg=BG)
        controls.pack(fill="x", pady=(0, 8))
        tk.Label(controls, text="ACTIVITY LOG", bg=BG, fg=MUTED,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.log_button = ttk.Button(controls, text="Record CSV", command=self.toggle_csv)
        self.log_button.pack(side="right")
        self.log_widget = tk.Text(shell, bg="#101B2A", fg="#C8D7E9", insertbackground=FG,
                                  height=9, font=("Consolas", 9), relief="flat", wrap="word",
                                  padx=12, pady=12)
        self.log_widget.pack(fill="both", expand=True)
        self.log_widget.config(state="disabled")
        self.refresh_ports()
        self.root.after(100, self.pump)
        self.root.protocol("WM_DELETE_WINDOW", self.shutdown)
        self.log("Welcome. Connect Node 1 (COM3) and Node 2 (COM15).")
        self.log("The BU03 TTL ports (COM12, COM14) are only for optional AT commands.")

    def log(self, message: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_widget.config(state="normal")
        self.log_widget.insert("end", f"{stamp}  {message}\n")
        self.log_widget.see("end")
        self.log_widget.config(state="disabled")

    def refresh_ports(self):
        available = port_names()
        for card in self.cards.values():
            card.port["values"] = available
        self.anchor_port["values"] = available
        self.tag_port["values"] = available
        self.log(f"COM ports: {', '.join(available) or 'none detected'}") if hasattr(self, 'log_widget') else None

    def toggle_node(self, node_id):
        existing = self.workers.get(node_id)
        if existing and existing.is_alive():
            self.log(f"Disconnecting Node {node_id}...")
            existing.close()
            return
        port = self.cards[node_id].port.get().strip()
        if not port:
            messagebox.showwarning("Select a COM port", "Choose an ESP32 COM port.")
            return
        for other_id, worker in self.workers.items():
            if other_id != node_id and worker.is_alive() and worker.port.lower() == port.lower():
                messagebox.showerror("Port already in use", f"{port} is already connected to Node {other_id}.")
                return
        worker = NodeWorker(node_id, port, self.events)
        self.workers[node_id] = worker
        self.cards[node_id].activity.config(text=f"Opening {port}...")
        worker.start()

    def send_file(self, node_id):
        worker = self.workers.get(node_id)
        if not worker or not worker.is_alive() or not self.cards[node_id].allowed:
            messagebox.showwarning("Transfer blocked", "A fresh UWB distance ≤2.00 m and an active peer are required.")
            return
        file = filedialog.askopenfilename(title=f"Select file to send from Node {node_id}")
        if file:
            size = Path(file).stat().st_size
            if size > MAX_FILE:
                messagebox.showerror("File too large", "This PoC supports at most 128 KiB per file.")
                return
            self.cards[node_id].progress["value"] = 0
            worker.request("send", destination=2 if node_id == 1 else 1, file=file)

    def download(self, node_id):
        worker = self.workers.get(node_id)
        if not worker or not worker.is_alive():
            return
        target = filedialog.asksaveasfilename(title=f"Download Node {node_id} received file",
                                              initialfile=f"node_{node_id}_received.bin")
        if target:
            self.cards[node_id].progress["value"] = 0
            worker.request("get", output=target)

    def uwb_action(self, which, action):
        if self.uwb_busy:
            messagebox.showinfo("BU03 busy", "Wait for the current BU03 operation to finish.")
            return
        port = self.anchor_port.get() if which == "anchor" else self.tag_port.get()
        if not port:
            messagebox.showwarning("Select COM", "Choose the BU03-Kit TTL serial port.")
            return
        for worker in self.workers.values():
            if worker.is_alive() and worker.port.lower() == port.lower():
                messagebox.showerror("Wrong serial port", "Choose BU03 CH340 TTL COM port, not the ESP32 CP210x port.")
                return
        self.uwb_busy = True
        self.log(f"BU03 {action} on {port}")
        def job():
            try:
                run_uwb_operation(port, action, lambda line: self.events.put(("uwb_log", 0, {"message":line})))
                self.events.put(("uwb_done", 0, {"message":f"BU03 {action} completed"}))
            except Exception as exc:
                self.events.put(("uwb_done", 0, {"message":f"BU03 {action} failed: {exc}"}))
        threading.Thread(target=job, daemon=True).start()

    def configure_roles(self):
        if self.uwb_busy:
            messagebox.showinfo("BU03 busy", "Wait for the current BU03 operation to finish.")
            return
        anchor_port = self.anchor_port.get().strip()
        tag_port = self.tag_port.get().strip()
        if not anchor_port or not tag_port or anchor_port.lower() == tag_port.lower():
            messagebox.showerror("Invalid BU03 ports", "Select distinct anchor/tag CH340 COM ports.")
            return
        esp_ports = [worker.port.lower() for worker in self.workers.values() if worker.is_alive()]
        if anchor_port.lower() in esp_ports or tag_port.lower() in esp_ports:
            messagebox.showerror("Wrong port", "BU03 boards need CH340 TTL ports, not ESP32 CP210x ports.")
            return
        if not messagebox.askyesno("Reconfigure both BU03 roles",
                                   f"Configure {anchor_port} as ANCHOR and {tag_port} as TAG?\n\n"
                                   "Both BU03 boards will reboot. Pause file transfers first."):
            return
        self.uwb_busy = True
        self.log(f"BU03 role setup: anchor={anchor_port}; tag={tag_port}")
        def job():
            try:
                for port, role in ((anchor_port, "anchor"), (tag_port, "tag")):
                    run_uwb_operation(port, role,
                        lambda line: self.events.put(("uwb_log", 0, {"message":line})))
                self.events.put(("uwb_done", 0, {"message":"Both BU03 roles saved and verified."}))
            except Exception as exc:
                self.events.put(("uwb_done", 0, {"message":f"BU03 role configuration failed: {exc}"}))
        threading.Thread(target=job, daemon=True).start()

    def toggle_csv(self):
        if self.log_file:
            self.log_file.close()
            self.log_file = None
            self.log_writer = None
            self.log_button.config(text="Record CSV")
            self.log("CSV recording stopped")
            return
        path = filedialog.asksaveasfilename(title="Save proximity measurements", defaultextension=".csv",
                                            filetypes=[("CSV files", "*.csv")])
        if path:
            self.log_file = open(path, "w", newline="", encoding="utf-8")
            self.log_writer = csv.DictWriter(self.log_file,
                fieldnames=["timestamp", "node", "role", "peer", "distance_m", "raw_m",
                            "fresh", "allowed", "age_ms", "uwb_frames", "bad_checksum"])
            self.log_writer.writeheader()
            self.log_button.config(text="Stop CSV")
            self.log(f"Recording measurements to {path}")

    def pump(self):
        try:
            while True:
                kind, node, data = self.events.get_nowait()
                if kind == "uwb_log":
                    self.log(data["message"])
                elif kind == "uwb_done":
                    self.uwb_busy = False
                    self.log(data["message"])
                else:
                    card = self.cards[node]
                    if kind == "connected":
                        card.set_connection(True)
                        card.activity.config(text=f"Connected on {data['port']}")
                        self.log(f"Node {node} connected on {data['port']}")
                    elif kind == "disconnected":
                        card.set_connection(False)
                        card.activity.config(text="Disconnected")
                        self.log(f"Node {node} disconnected")
                    elif kind == "status":
                        info = data["status"]
                        # Detect incorrect port selection rather than silently showing another node.
                        if info.get("NODE") != str(node):
                            self.log(f"WARNING: COM for card {node} actually reports NODE={info.get('NODE')}")
                        card.set_status(info)
                        if self.log_writer:
                            self.log_writer.writerow({
                                "timestamp":datetime.now().isoformat(timespec="milliseconds"),
                                "node":info.get("NODE"),"role":info.get("ROLE"),
                                "peer":info.get("PEER"),"distance_m":info.get("DIST_M"),
                                "raw_m":info.get("RAW_M"),"fresh":info.get("FRESH"),
                                "allowed":info.get("ALLOWED"),"age_ms":info.get("AGE_MS"),
                                "uwb_frames":info.get("UWB_FRAMES"),
                                "bad_checksum":info.get("BAD_CHECKSUM")})
                            self.log_file.flush()
                    elif kind == "busy":
                        card.busy = data["busy"]
                        card.activity.config(text=("Working: " + data["action"]) if data["busy"] else "Ready")
                        card.update_buttons()
                    elif kind == "progress":
                        total = max(data["total"], 1)
                        card.progress["value"] = min(100, data["done"] / total * 100)
                        card.activity.config(text=f"{data['done']:,} / {data['total']:,} bytes")
                    elif kind == "warn":
                        self.log(f"Node {node}: {data['message']}")
                    elif kind == "log":
                        self.log(f"Node {node}: {data['message']}")
                    elif kind == "success":
                        card.activity.config(text=data["message"])
                        self.log(f"Node {node}: {data['message']}")
                    elif kind == "error":
                        card.activity.config(text=data["message"])
                        self.log(f"ERROR Node {node}: {data['message']}")
                        if "OUT_OF_RANGE" in data["message"] or "blocked" in data["message"].lower():
                            self.log("Transfer gate: move devices within 2 m and wait for fresh UWB measurements.")
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def shutdown(self):
        for worker in self.workers.values():
            worker.close()
        if self.log_file:
            self.log_file.close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ProxiMeshApp().run()
