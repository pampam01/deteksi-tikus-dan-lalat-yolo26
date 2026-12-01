import os
import subprocess
import cv2


def _get_windows_camera_names() -> list[str]:
    """Query friendly camera names on Windows without opening video streams."""
    if os.name != "nt":
        return []
    try:
        cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPClass -in @('Camera','Image') -and $_.Status -eq 'OK' } | Select-Object -ExpandProperty Name",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=2.5)
        if res.returncode == 0 and res.stdout:
            return [line.strip() for line in res.stdout.splitlines() if line.strip()]
    except Exception:
        pass
    return []


def list_camera_devices(max_index: int = 5, active_index: int | None = None, active_open: bool = False) -> list[dict]:
    """Enumerate available local/USB camera indices safely without interrupting an active stream."""
    friendly_names = _get_windows_camera_names()
    devices = []

    for idx in range(max_index + 1):
        available = False
        if active_open and active_index == idx:
            available = True
        else:
            backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
            cap = cv2.VideoCapture(idx, backend)
            if cap.isOpened():
                available = True
            cap.release()

        if available:
            if idx < len(friendly_names):
                label = f"Kamera {idx} - {friendly_names[idx]}"
            elif idx == 0:
                label = "Kamera 0 (Webcam Utama)"
            else:
                label = f"Kamera {idx} (USB Eksternal)"
            devices.append({"index": idx, "label": label})

    if not devices:
        devices.append({"index": 0, "label": "Kamera 0 (Default)"})
    return devices
