from collections import deque
import serial
import threading
import time

from utils.port_utils import list_serial_ports_detailed


class SerialController:
    def __init__(self, port: str = "", baudrate: int = 115200, timeout: float = 0.2):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout

        self.ser = None
        self.connected = False
        self.running = False
        self.thread = None
        self.lock = threading.Lock()

        self.last_message = ""
        self.last_message_time = 0.0
        self.last_ack = ""
        self.last_error = ""
        self.arduino_state = "UNKNOWN"
        self.history = deque(maxlen=30)

        # Callbacks
        self.on_ack = None
        self.on_status = None
        self.on_action_done = None

    def connect(self, port: str | None = None, baudrate: int | None = None) -> bool:
        if port is not None:
            self.port = port
        if baudrate is not None:
            self.baudrate = baudrate
        if not self.port:
            self.last_error = "Port serial belum dipilih."
            return False

        self.disconnect()
        try:
            self.ser = serial.Serial(self.port, self.baudrate, timeout=self.timeout, write_timeout=0.5)
            # Wait for Arduino Uno bootloader reset & READY banner (max 2.8s)
            deadline = time.time() + 2.8
            while time.time() < deadline:
                if self.ser.in_waiting > 0:
                    boot_line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                    if boot_line:
                        self.last_message = boot_line
                    if "READY" in boot_line:
                        break
                time.sleep(0.05)

            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()

            self.connected = True
            self.running = True
            self.last_error = ""
            self.arduino_state = "IDLE"

            self.thread = threading.Thread(target=self._read_loop, daemon=True)
            self.thread.start()

            # Verify handshake silently
            self.send_ping()
            return True
        except serial.SerialException as e:
            self.last_error = str(e)
            print(f"[Serial] Gagal menghubungkan ke {self.port}: {e}")
            self.connected = False
            self.ser = None
            return False

    def auto_connect(self, preferred_port: str = "", baudrate: int = 115200) -> bool:
        """Try preferred port first, then any detected Arduino/CH340 port."""
        available = list_serial_ports_detailed()
        candidates = []
        avail_names = [p["device"] for p in available]
        if preferred_port and preferred_port in avail_names:
            candidates.append(preferred_port)
        for item in available:
            if item["device"] not in candidates and item["is_arduino_hint"]:
                candidates.append(item["device"])

        for dev in candidates:
            if self.connect(port=dev, baudrate=baudrate):
                print(f"[Serial] Terhubung otomatis ke {dev} ({baudrate} bps)")
                return True
        return False

    def disconnect(self):
        self.running = False
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        self.thread = None

        with self.lock:
            if self.ser and self.ser.is_open:
                try:
                    self.ser.close()
                except Exception:
                    pass
            self.ser = None
        self.connected = False
        self.arduino_state = "DISCONNECTED"

    def _read_loop(self):
        while self.running and self.connected:
            try:
                if self.ser is None or not self.ser.is_open:
                    self.connected = False
                    break
                if self.ser.in_waiting > 0:
                    line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                    if line:
                        self.last_message = line
                        self.last_message_time = time.time()
                        self.history.append({"time": self.last_message_time, "msg": line})
                        self._parse_message(line)
                else:
                    time.sleep(0.01)
            except serial.SerialException as e:
                self.last_error = str(e)
                self.connected = False
                break
            except Exception as e:
                self.last_error = str(e)
                time.sleep(0.1)

    def _parse_message(self, msg: str):
        parts = [p.strip() for p in msg.split(",")]
        cmd = parts[0]

        if cmd == "READY":
            self.arduino_state = "IDLE"
        elif cmd == "ACK":
            self.last_ack = ",".join(parts[1:]) if len(parts) > 1 else "OK"
            if self.on_ack:
                self.on_ack(self.last_ack)
        elif cmd == "STATUS":
            state_val = parts[1] if len(parts) > 1 else "UNKNOWN"
            self.arduino_state = state_val
            if self.on_status:
                self.on_status(state_val)
        elif cmd == "ACTION_DONE":
            self.arduino_state = "IDLE"
            if self.on_action_done:
                self.on_action_done()
        elif cmd == "PONG":
            if len(parts) > 1:
                self.arduino_state = parts[1]

    def send_command(self, cmd: str) -> bool:
        if not self.connected or self.ser is None:
            return False

        with self.lock:
            try:
                self.ser.write(f"{cmd}\n".encode("utf-8"))
                self.ser.flush()
                return True
            except serial.SerialException as e:
                self.last_error = str(e)
                self.connected = False
                return False

    def send_ping(self) -> bool:
        return self.send_command("PING")

    def send_status(self) -> bool:
        return self.send_command("STATUS")

    def send_detect(self, duration_ms: int, label: str = "Hama") -> bool:
        safe_label = (label or "Hama").replace(",", " ").replace("\n", " ").strip()[:16]
        return self.send_command(f"DETECT,{int(duration_ms)},{safe_label}")

    def send_mode(self, mode_label: str) -> bool:
        safe_mode = (mode_label or "Siaga").replace(",", " ").replace("\n", " ").strip()[:16]
        return self.send_command(f"MODE,{safe_mode}")

    def send_all_off(self) -> bool:
        return self.send_command("ALL_OFF")

    def get_status_dict(self) -> dict:
        return {
            "connected": self.connected,
            "port": self.port,
            "baudrate": self.baudrate,
            "arduino_state": self.arduino_state,
            "last_message": self.last_message,
            "last_ack": self.last_ack,
            "last_error": self.last_error,
        }
