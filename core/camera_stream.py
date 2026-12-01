import cv2
import numpy as np
import requests
import time


class ESP32CameraStream:
    def __init__(self, stream_url: str, reconnect_delay: float = 2.0, timeout: float = 8.0):
        self.stream_url = stream_url
        self.reconnect_delay = reconnect_delay
        self.timeout = timeout
        self.connected = False
        self.last_error = ""

    def is_connected(self) -> bool:
        return self.connected

    def check_status(self) -> bool:
        status_url = self.stream_url.replace("/capture", "/status").replace("/stream", "/status")
        try:
            res = requests.get(status_url, headers={"Connection": "close"}, timeout=min(self.timeout, 5.0))
            if res.status_code == 200:
                self.connected = True
                self.last_error = ""
                return True
            self.connected = False
            self.last_error = f"HTTP {res.status_code}"
            return False
        except Exception as exc:
            self.connected = False
            self.last_error = str(exc)
            return False

    def capture_once(self) -> np.ndarray | None:
        """Fetch a single JPEG frame from ESP32-CAM /capture endpoint."""
        capture_url = self.stream_url.replace("/stream", "/capture")
        for attempt in range(2):
            try:
                res = requests.get(capture_url, headers={"Connection": "close"}, timeout=self.timeout)
                if res.status_code == 200:
                    arr = np.asarray(bytearray(res.content), dtype=np.uint8)
                    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                    if frame is not None:
                        self.connected = True
                        self.last_error = ""
                        return frame
                self.last_error = f"HTTP {res.status_code}"
            except Exception as exc:
                self.last_error = str(exc)
            if attempt == 0:
                time.sleep(0.25)

        self.connected = False
        return None
