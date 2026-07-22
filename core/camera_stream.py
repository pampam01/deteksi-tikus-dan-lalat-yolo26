import cv2
import requests
import numpy as np
import time

class ESP32CameraStream:
    def __init__(self, stream_url: str, reconnect_delay: float = 2.0, timeout: float = 15.0):
        self.stream_url = stream_url
        self.reconnect_delay = reconnect_delay
        self.timeout = timeout
        
        self.connected = False

    def is_connected(self) -> bool:
        return self.connected
        
    def capture_once(self):
        """
        Melakukan satu kali HTTP GET secara synchronous untuk mengambil gambar.
        Sangat cocok untuk mode "Manual Capture".
        """
        print(f"[INFO] Memotret gambar secara manual dari {self.stream_url}...")
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Menggunakan Connection: close sangat penting agar socket di ESP32 tidak penuh
                headers = {'Connection': 'close'}
                response = requests.get(self.stream_url, headers=headers, timeout=self.timeout)
                if response.status_code == 200:
                    self.connected = True
                    image_array = np.asarray(bytearray(response.content), dtype=np.uint8)
                    frame = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
                    return frame
                else:
                    print(f"[WARNING] Capture gagal, status code: {response.status_code}")
            except requests.exceptions.ReadTimeout:
                print(f"[WARNING] Timeout! Percobaan {attempt+1}/{max_retries} gagal.")
            except Exception as e:
                print(f"[WARNING] Capture error: {e} (Percobaan {attempt+1}/{max_retries})")
            
            if attempt < max_retries - 1:
                time.sleep(1) # Tunggu sejenak sebelum mencoba lagi
                
        print("[ERROR] Gagal mendapatkan gambar setelah 3 kali percobaan.")
        self.connected = False
        return None
