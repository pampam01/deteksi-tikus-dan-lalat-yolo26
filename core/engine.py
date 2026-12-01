import os
import threading
import time
import cv2
import numpy as np
from pathlib import Path

from core.actuator_manager import ActuatorManager, ActuatorState
from core.camera_stream import ESP32CameraStream
from core.config_manager import ConfigManager
from core.detector import Detector
from core.event_logger import EventLogger
from core.serial_controller import SerialController
from utils.camera_utils import list_camera_devices
from utils.image_utils import draw_detections
from utils.port_utils import list_serial_ports_detailed


class PestDetectionEngine:
    """Decoupled multi-threaded engine for smooth 30+ FPS video and YOLO26 multi-pest inference."""

    def __init__(self, config_path: str = "config.yaml"):
        self.cfg = ConfigManager(config_path)
        self.serial = SerialController(
            port=str(self.cfg.get("serial", "port", "")),
            baudrate=int(self.cfg.get("serial", "baudrate", 115200)),
            timeout=float(self.cfg.get("serial", "timeout", 0.2)),
        )
        self.actuator = ActuatorManager(self.serial)
        self.logger = EventLogger(
            csv_path=str(self.cfg.get("logging", "csv_path", "data/logs/detection_log.csv")),
            snapshot_dir=str(self.cfg.get("logging", "snapshot_directory", "data/snapshots")),
            max_snapshots=int(self.cfg.get("logging", "max_snapshots", 50)),
        )
        self.esp_cam = ESP32CameraStream(
            stream_url=str(self.cfg.get("camera", "stream_url", "http://192.168.18.185/capture")),
            reconnect_delay=float(self.cfg.get("camera", "reconnect_delay", 2.0)),
            timeout=float(self.cfg.get("camera", "connection_timeout", 8.0)),
        )

        model_path = self._resolve_initial_model_path()
        self.detector = Detector(model_path)
        self._apply_config_to_components()

        # Camera configuration
        self.source_type = str(self.cfg.get("camera", "source_type", "webcam"))
        self.webcam_index = int(self.cfg.get("camera", "webcam_index", 0))
        self.mirror_camera = bool(self.cfg.get("camera", "mirror", False))
        self.stream_running = False
        self.camera_connected = False
        self.camera_error = ""

        # Live telemetry
        self.latest_counts = {"fly": 0, "rat": 0}
        self.latest_max_conf = 0.0
        self.latest_infer_fps = 0.0
        self.latest_stream_fps = 0.0
        self._stream_fps_ema = 0.0
        self.latest_detections = []
        self.latest_message = "Siap"
        self._last_log_time = 0.0

        # Decoupled grab -> infer synchronization
        self._raw_lock = threading.Lock()
        self._latest_raw_frame = None
        self._raw_seq = 0
        self._det_lock = threading.Lock()

        self._frame_cond = threading.Condition()
        self._latest_jpeg = self._render_standby_jpeg("Menghubungkan kamera...")
        self._grab_thread = None
        self._infer_thread = None
        self._stop_event = threading.Event()
        self._cap = None

    def _resolve_initial_model_path(self) -> str:
        configured = str(self.cfg.get("model", "path", "models/best.pt"))
        if os.path.exists(configured):
            return configured
        for candidate in ("models/best.pt", "models/best.onnx"):
            if os.path.exists(candidate):
                self.cfg.set("model", "path", candidate)
                self.cfg.update()
                return candidate
        return configured

    def _apply_config_to_components(self):
        active_classes = self.cfg.get("model", "classes", [0, 1])
        if not isinstance(active_classes, list) or not active_classes:
            active_classes = [0, 1]

        roi_tuple = (
            int(self.cfg.get("model", "roi_x1", 0)),
            int(self.cfg.get("model", "roi_y1", 0)),
            int(self.cfg.get("model", "roi_x2", 640)),
            int(self.cfg.get("model", "roi_y2", 480)),
        )
        self.detector.set_params(
            conf=float(self.cfg.get("model", "confidence", 0.30)),
            iou=float(self.cfg.get("model", "iou", 0.45)),
            imgsz=int(self.cfg.get("model", "image_size", 640)),
            active_classes=[int(c) for c in active_classes],
            min_w=int(self.cfg.get("model", "minimum_box_width", 6)),
            min_h=int(self.cfg.get("model", "minimum_box_height", 6)),
            min_area=int(self.cfg.get("model", "minimum_box_area", 40)),
            confirm_frames=int(self.cfg.get("model", "confirm_frames", 2)),
            tracking=bool(self.cfg.get("model", "tracking", True)),
            roi_enabled=bool(self.cfg.get("model", "roi_enabled", False)),
            roi=roi_tuple,
        )
        self.actuator.update_params(
            duration_ms=int(self.cfg.get("actuator", "duration_ms", 4000)),
            cooldown_sec=int(self.cfg.get("actuator", "cooldown_seconds", 10)),
            auto_trigger=bool(self.cfg.get("actuator", "auto_trigger", True)),
        )

    def start(self):
        """Auto-initialize Arduino serial and camera stream on startup."""
        if bool(self.cfg.get("serial", "auto_connect", True)):
            threading.Thread(target=self._auto_connect_serial, daemon=True).start()

        if bool(self.cfg.get("camera", "auto_start", True)):
            self.start_stream()

    def _sync_arduino_camera_mode(self):
        if not self.serial.connected:
            return
        if not self.stream_running:
            self.serial.send_mode("Kamera Standby")
        elif self.source_type == "webcam":
            self.serial.send_mode(f"Webcam Cam {self.webcam_index}")
        else:
            self.serial.send_mode("Mode ESP32-CAM")

    def _auto_connect_serial(self):
        preferred = str(self.cfg.get("serial", "port", ""))
        baud = int(self.cfg.get("serial", "baudrate", 115200))
        if self.serial.auto_connect(preferred_port=preferred, baudrate=baud):
            self.cfg.set("serial", "port", self.serial.port)
            self.cfg.update()
            self._sync_arduino_camera_mode()

    def shutdown(self):
        self.stop_stream()
        self.serial.disconnect()

    def _render_standby_jpeg(self, text: str) -> bytes:
        canvas = np.full((450, 800, 3), (11, 15, 25), dtype=np.uint8)
        (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.72, 2)
        tx = max(24, (800 - tw) // 2)
        cv2.putText(
            canvas,
            text,
            (tx, 230),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.72,
            (148, 163, 184),
            2,
            cv2.LINE_AA,
        )
        ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        return buf.tobytes() if ok else b""

    def _publish_frame(self, frame_bgr: np.ndarray):
        ok, buf = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            return
        with self._frame_cond:
            self._latest_jpeg = buf.tobytes()
            self._frame_cond.notify_all()

    def _open_webcam(self, index: int):
        if os.name == "nt":
            cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(index)
        else:
            cap = cv2.VideoCapture(index)

        if cap.isOpened():
            # Request hardware MJPG so external USB webcams deliver smooth 30 FPS instead of low-FPS YUY2
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            cap.set(cv2.CAP_PROP_FPS, 30)
        return cap

    def get_camera_devices(self) -> list[dict]:
        return list_camera_devices(
            max_index=5,
            active_index=self.webcam_index if self.source_type == "webcam" else None,
            active_open=bool(self.stream_running and self.camera_connected and self.source_type == "webcam"),
        )

    def start_stream(
        self,
        source_type: str | None = None,
        webcam_index: int | None = None,
        stream_url: str | None = None,
    ) -> dict:
        if source_type is not None:
            self.source_type = source_type
            self.cfg.set("camera", "source_type", source_type)
        if webcam_index is not None:
            self.webcam_index = int(webcam_index)
            self.cfg.set("camera", "webcam_index", self.webcam_index)
        if stream_url is not None:
            self.esp_cam.stream_url = stream_url.strip()
            self.cfg.set("camera", "stream_url", self.esp_cam.stream_url)
        self.cfg.update()

        self.stop_stream()
        self._stop_event.clear()
        self.stream_running = True
        self.camera_error = ""

        self._grab_thread = threading.Thread(target=self._grab_loop, daemon=True)
        self._infer_thread = threading.Thread(target=self._infer_loop, daemon=True)
        self._grab_thread.start()
        self._infer_thread.start()
        self._sync_arduino_camera_mode()
        return {"ok": True, "source_type": self.source_type, "webcam_index": self.webcam_index}

    def stop_stream(self):
        self._stop_event.set()
        self.stream_running = False
        if self._grab_thread is not None and self._grab_thread.is_alive():
            self._grab_thread.join(timeout=2.0)
        if self._infer_thread is not None and self._infer_thread.is_alive():
            self._infer_thread.join(timeout=2.0)
        self._grab_thread = None
        self._infer_thread = None

        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

        with self._raw_lock:
            self._latest_raw_frame = None
        with self._det_lock:
            self.latest_detections = []
            self.latest_counts = {"fly": 0, "rat": 0}
            self.latest_max_conf = 0.0

        self.camera_connected = False
        self.latest_infer_fps = 0.0
        self.latest_stream_fps = 0.0
        with self._frame_cond:
            self._latest_jpeg = self._render_standby_jpeg("Kamera Standby")
            self._frame_cond.notify_all()
        self._sync_arduino_camera_mode()

    def _grab_loop(self):
        """High-rate capture & smooth MJPEG rendering thread (never blocked by YOLO inference)."""
        last_tick = time.perf_counter()

        if self.source_type == "webcam":
            self._cap = self._open_webcam(self.webcam_index)
            if not self._cap.isOpened():
                self.camera_connected = False
                self.camera_error = f"Kamera indeks {self.webcam_index} tidak ditemukan."
                self.stream_running = False
                self._stop_event.set()
                with self._frame_cond:
                    self._latest_jpeg = self._render_standby_jpeg(self.camera_error)
                    self._frame_cond.notify_all()
                return
            self.camera_connected = True

        while not self._stop_event.is_set():
            frame = None
            if self.source_type == "webcam":
                ok, raw = self._cap.read()
                if not ok or raw is None:
                    self.camera_connected = False
                    self.camera_error = "Koneksi kamera terputus."
                    time.sleep(0.15)
                    continue
                frame = cv2.flip(raw, 1) if self.mirror_camera else raw
                self.camera_connected = True
                self.camera_error = ""
            else:
                frame = self.esp_cam.capture_once()
                if frame is None:
                    self.camera_connected = False
                    self.camera_error = self.esp_cam.last_error or "ESP32-CAM tidak merespons."
                    with self._frame_cond:
                        self._latest_jpeg = self._render_standby_jpeg("Menunggu frame ESP32-CAM...")
                        self._frame_cond.notify_all()
                    time.sleep(max(0.4, self.esp_cam.reconnect_delay))
                    continue
                self.camera_connected = True
                self.camera_error = ""

            with self._raw_lock:
                self._latest_raw_frame = frame
                self._raw_seq += 1

            # Overlay the most recent detections immediately at full camera FPS
            with self._det_lock:
                dets = list(self.latest_detections)

            roi_arg = self.detector.roi if self.detector.roi_enabled else None
            display_frame = draw_detections(frame, dets, roi=roi_arg)
            self._publish_frame(display_frame)

            now = time.perf_counter()
            inst_fps = 1.0 / max(now - last_tick, 1e-6)
            last_tick = now
            self._stream_fps_ema = inst_fps if self._stream_fps_ema == 0 else 0.85 * self._stream_fps_ema + 0.15 * inst_fps
            self.latest_stream_fps = round(self._stream_fps_ema, 1)

            if self.source_type == "esp32":
                time.sleep(0.08)
            else:
                time.sleep(0.004)

    def _infer_loop(self):
        """Asynchronous YOLO26 inference thread running on the latest captured frame."""
        last_seq = -1
        frame_skip = max(0, int(self.cfg.get("model", "frame_skip", 0)))
        counter = 0

        while not self._stop_event.is_set():
            frame = None
            with self._raw_lock:
                if self._raw_seq != last_seq and self._latest_raw_frame is not None:
                    frame = self._latest_raw_frame.copy()
                    last_seq = self._raw_seq

            if frame is None:
                time.sleep(0.008)
                continue

            counter += 1
            if frame_skip > 0 and (counter % (frame_skip + 1) != 1):
                continue

            self._run_inference_on_frame(frame, source_label=self.source_type, force_trigger=False, allow_tracking=True)

    def _build_pest_label(self, counts: dict) -> str:
        has_fly = counts.get("fly", 0) > 0
        has_rat = counts.get("rat", 0) > 0
        if has_fly and has_rat:
            return "Lalat & Tikus"
        if has_rat:
            return "Tikus"
        if has_fly:
            return "Lalat"
        return "Hama"

    def _run_inference_on_frame(
        self,
        frame: np.ndarray,
        source_label: str,
        force_trigger: bool = False,
        allow_tracking: bool = True,
    ) -> np.ndarray:
        is_valid, detections, max_conf, infer_fps, counts = self.detector.detect(
            frame,
            allow_tracking=allow_tracking,
        )

        with self._det_lock:
            self.latest_detections = detections
            self.latest_counts = counts
            self.latest_max_conf = round(float(max_conf), 4)
            self.latest_infer_fps = round(float(infer_fps), 1)

        roi_arg = self.detector.roi if self.detector.roi_enabled else None
        out_frame = draw_detections(frame, detections, roi=roi_arg)

        total = len(detections)
        if total > 0:
            pest_label = self._build_pest_label(counts)
            self.latest_message = f"Terdeteksi {pest_label} ({total})"
            if force_trigger or is_valid:
                if self.actuator.get_state() == ActuatorState.IDLE:
                    triggered = self.actuator.trigger_detection(pest_label=pest_label)
                    cooldown_sec = float(self.cfg.get("logging", "snapshot_cooldown_seconds", 10))
                    now_t = time.time()
                    should_log = triggered or force_trigger or (now_t - self._last_log_time >= cooldown_sec)
                    if should_log:
                        self._last_log_time = now_t
                        save_snap = bool(self.cfg.get("logging", "save_snapshots", True))
                        track_ids = ",".join(str(d["track_id"]) for d in detections if d["track_id"] != -1)
                        detected_names = ",".join(sorted({d["class_name"] for d in detections}))
                        self.logger.log_event(
                            {
                                "detected_classes": detected_names,
                                "fly_count": counts.get("fly", 0),
                                "rat_count": counts.get("rat", 0),
                                "total_count": total,
                                "confidence_max": max_conf,
                                "track_ids": track_ids,
                                "source": source_label,
                                "model_name": Path(self.detector.model_path).name,
                                "inference_fps": infer_fps,
                                "actuator_triggered": triggered,
                                "actuator_duration_ms": self.actuator.duration_ms if triggered else 0,
                                "serial_port": self.serial.port if self.serial.connected else "",
                                "arduino_response": self.serial.last_message,
                                "status": "TRIGGERED" if triggered else "DETECTED_ONLY",
                            },
                            frame=out_frame if save_snap else None,
                        )
        else:
            self.latest_message = "Area aman"

        return out_frame

    def capture_snapshot(self) -> dict:
        frame = None
        if self.source_type == "webcam":
            with self._raw_lock:
                if self._latest_raw_frame is not None:
                    frame = self._latest_raw_frame.copy()
            if frame is None:
                cap = self._open_webcam(self.webcam_index)
                if cap.isOpened():
                    ok, raw = cap.read()
                    if ok and raw is not None:
                        frame = cv2.flip(raw, 1) if self.mirror_camera else raw
                    cap.release()
        else:
            frame = self.esp_cam.capture_once()

        if frame is None:
            return {"ok": False, "error": "Gagal mengambil gambar dari kamera."}

        rendered = self._run_inference_on_frame(
            frame,
            source_label=f"{self.source_type}_snapshot",
            force_trigger=True,
            allow_tracking=False,
        )
        self._publish_frame(rendered)
        return {
            "ok": True,
            "counts": self.latest_counts,
            "max_conf": self.latest_max_conf,
            "message": self.latest_message,
        }

    def infer_image_bytes(self, image_bytes: bytes) -> dict:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            return {"ok": False, "error": "File gambar tidak valid."}
        rendered = self._run_inference_on_frame(
            frame,
            source_label="image_upload",
            force_trigger=True,
            allow_tracking=False,
        )
        self._publish_frame(rendered)
        return {
            "ok": True,
            "counts": self.latest_counts,
            "max_conf": self.latest_max_conf,
            "message": self.latest_message,
        }

    def generate_mjpeg_frames(self):
        while True:
            with self._frame_cond:
                self._frame_cond.wait(timeout=1.0)
                jpeg = self._latest_jpeg
            if jpeg:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                )

    def get_available_models(self) -> list[str]:
        found = [p for p in ("models/best.pt", "models/best.onnx") if os.path.exists(p)]
        if not found:
            found.append(self.detector.model_path)
        return found

    def update_settings(self, payload: dict) -> dict:
        new_model = payload.get("model_path", self.detector.model_path)
        if new_model and new_model != self.detector.model_path and os.path.exists(new_model):
            self.detector.model_path = new_model
            self.detector.load_model()
            self.cfg.set("model", "path", new_model)

        if "mirror" in payload:
            self.mirror_camera = bool(payload["mirror"])
            self.cfg.set("camera", "mirror", self.mirror_camera)
        if "confidence" in payload:
            self.cfg.set("model", "confidence", float(payload["confidence"]))
        if "iou" in payload:
            self.cfg.set("model", "iou", float(payload["iou"]))
        if "image_size" in payload:
            self.cfg.set("model", "image_size", int(payload["image_size"]))
        if "confirm_frames" in payload:
            self.cfg.set("model", "confirm_frames", int(payload["confirm_frames"]))
        if "tracking" in payload:
            self.cfg.set("model", "tracking", bool(payload["tracking"]))
        if "classes" in payload and isinstance(payload["classes"], list):
            self.cfg.set("model", "classes", [int(c) for c in payload["classes"]])
        if "roi_enabled" in payload:
            self.cfg.set("model", "roi_enabled", bool(payload["roi_enabled"]))
        for k in ("roi_x1", "roi_y1", "roi_x2", "roi_y2"):
            if k in payload:
                self.cfg.set("model", k, int(payload[k]))

        if "duration_ms" in payload:
            self.cfg.set("actuator", "duration_ms", int(payload["duration_ms"]))
        if "cooldown_seconds" in payload:
            self.cfg.set("actuator", "cooldown_seconds", int(payload["cooldown_seconds"]))
        if "auto_trigger" in payload:
            self.cfg.set("actuator", "auto_trigger", bool(payload["auto_trigger"]))

        self.cfg.update()
        self._apply_config_to_components()
        return {"ok": True}

    def get_state_snapshot(self) -> dict:
        return {
            "model": {
                "path": self.detector.model_path,
                "available": self.get_available_models(),
                "ready": self.detector.is_ready,
                "class_names": self.detector.class_names,
                "active_classes": self.detector.active_classes,
                "confidence": self.detector.conf_threshold,
                "iou": self.detector.iou_threshold,
                "image_size": self.detector.imgsz,
                "confirm_frames": self.detector.confirm_frames_threshold,
                "tracking": self.detector.tracking_enabled,
                "roi_enabled": self.detector.roi_enabled,
                "roi": list(self.detector.roi),
            },
            "camera": {
                "source_type": self.source_type,
                "webcam_index": self.webcam_index,
                "mirror": self.mirror_camera,
                "stream_url": self.esp_cam.stream_url,
                "running": self.stream_running,
                "connected": self.camera_connected,
                "error": self.camera_error,
            },
            "detection": {
                "counts": self.latest_counts,
                "total": sum(self.latest_counts.values()),
                "max_conf": self.latest_max_conf,
                "fps": self.latest_stream_fps if self.stream_running else self.latest_infer_fps,
                "infer_fps": self.latest_infer_fps,
                "stream_fps": self.latest_stream_fps,
                "message": self.latest_message,
            },
            "serial": {
                **self.serial.get_status_dict(),
                "ports": list_serial_ports_detailed(),
            },
            "actuator": self.actuator.get_status_dict(),
            "stats_today": self.logger.get_stats_today(),
        }
