import serial
import threading
import time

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
        
        # Callbacks
        self.on_ack = None
        self.on_status = None
        self.on_action_done = None
        
    def connect(self):
        if not self.port:
            return False
            
        try:
            self.ser = serial.Serial(self.port, self.baudrate, timeout=self.timeout)
            # Clear buffers
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()
            # Wait for Arduino reset
            time.sleep(2)
            self.connected = True
            self.running = True
            
            self.thread = threading.Thread(target=self._read_loop, daemon=True)
            self.thread.start()
            return True
        except serial.SerialException as e:
            print(f"Serial connection error: {e}")
            self.connected = False
            return False
            
    def disconnect(self):
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=1.0)
        
        with self.lock:
            if self.ser and self.ser.is_open:
                try:
                    self.ser.close()
                except:
                    pass
        self.connected = False
        
    def _read_loop(self):
        while self.running and self.connected:
            try:
                if self.ser.in_waiting > 0:
                    line = self.ser.readline().decode('utf-8', errors='ignore').strip()
                    if line:
                        self.last_message = line
                        self.last_message_time = time.time()
                        self._parse_message(line)
                else:
                    time.sleep(0.01)
            except serial.SerialException:
                self.connected = False
                break
            except Exception as e:
                print(f"Read loop error: {e}")
                time.sleep(0.1)

    def _parse_message(self, msg: str):
        parts = msg.split(',')
        cmd = parts[0]
        
        if cmd == "ACK" and self.on_ack:
            self.on_ack(parts[1] if len(parts) > 1 else "")
        elif cmd == "STATUS" and self.on_status:
            self.on_status(parts[1] if len(parts) > 1 else "")
        elif cmd == "ACTION_DONE" and self.on_action_done:
            self.on_action_done()
        elif cmd == "PONG":
            pass # Handled generally by last_message

    def send_command(self, cmd: str) -> bool:
        if not self.connected or self.ser is None:
            return False
            
        with self.lock:
            try:
                self.ser.write(f"{cmd}\n".encode('utf-8'))
                self.ser.flush()
                return True
            except serial.SerialException:
                self.connected = False
                return False
                
    def send_ping(self) -> bool:
        return self.send_command("PING")
        
    def send_detect(self, duration_ms: int) -> bool:
        return self.send_command(f"DETECT,{duration_ms}")
        
    def send_all_off(self) -> bool:
        return self.send_command("ALL_OFF")
