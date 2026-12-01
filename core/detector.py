import os
from pathlib import Path
import threading
import time
import numpy as np

os.environ.setdefault("YOLO_CONFIG_DIR", str(Path("data/ultralytics_config").resolve()))
from ultralytics import YOLO


class Detector:
    def __init__(self, model_path: str):
        self.model_path = model_path
        self.model = None
        self.class_names = {0: "fly", 1: "rat"}
        self.model_lock = threading.Lock()

        # Temporal confirmation
        self.confirm_frames_threshold = 2
        self.consecutive_detections = 0

        # Inference thresholds
        self.conf_threshold = 0.30
        self.iou_threshold = 0.45
        self.imgsz = 640
        self.active_classes = [0, 1]  # Default: detect both fly (0) and rat (1)
        self.min_w = 6
        self.min_h = 6
        self.min_area = 40

        # Tracking
        self.tracking_enabled = True

        # ROI
        self.roi_enabled = False
        self.roi = (0, 0, 640, 480)  # x1, y1, x2, y2

        # Stats
        self.last_fps = 0.0
        self._fps_ema = 0.0
        self.is_ready = False

        self.load_model()

    def load_model(self) -> bool:
        with self.model_lock:
            try:
                self.is_ready = False
                self.model = YOLO(self.model_path, task="detect")
                if hasattr(self.model, "names") and isinstance(self.model.names, dict):
                    self.class_names = {int(k): str(v) for k, v in self.model.names.items()}
                # Warmup model with a blank frame so first live frame has no cold-start stall
                dummy = np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8)
                self.model.predict(source=dummy, imgsz=self.imgsz, conf=0.5, verbose=False)
                self.is_ready = True
                return True
            except Exception as e:
                print(f"[Detector] Gagal memuat model {self.model_path}: {e}")
                self.model = None
                self.is_ready = False
                return False

    def set_params(
        self,
        conf: float,
        iou: float,
        imgsz: int,
        active_classes: list[int] | None,
        min_w: int,
        min_h: int,
        min_area: int,
        confirm_frames: int,
        tracking: bool,
        roi_enabled: bool,
        roi: tuple,
    ):
        self.conf_threshold = float(conf)
        self.iou_threshold = float(iou)
        self.imgsz = int(imgsz)
        self.active_classes = list(active_classes) if active_classes else [0, 1]
        self.min_w = int(min_w)
        self.min_h = int(min_h)
        self.min_area = int(min_area)
        self.confirm_frames_threshold = max(1, int(confirm_frames))
        self.tracking_enabled = bool(tracking)
        self.roi_enabled = bool(roi_enabled)
        self.roi = tuple(map(int, roi))

    def detect(self, frame: np.ndarray, allow_tracking: bool = True):
        """
        Run multi-pest inference on a BGR frame.
        Returns: (is_valid_detection, detections, max_conf, fps, counts)
        """
        if self.model is None or frame is None:
            return False, [], 0.0, 0.0, {"fly": 0, "rat": 0}

        start_t = time.perf_counter()

        infer_frame = frame
        offset_x, offset_y = 0, 0

        if self.roi_enabled:
            x1, y1, x2, y2 = self.roi
            h, w = frame.shape[:2]
            x1, x2 = max(0, min(x1, w)), max(0, min(x2, w))
            y1, y2 = max(0, min(y1, h)), max(0, min(y2, h))
            if x2 > x1 and y2 > y1:
                infer_frame = frame[y1:y2, x1:x2]
                offset_x, offset_y = x1, y1

        predict_kwargs = dict(
            source=infer_frame,
            conf=self.conf_threshold,
            iou=self.iou_threshold,
            imgsz=self.imgsz,
            classes=self.active_classes,
            agnostic_nms=False,
            verbose=False,
        )

        with self.model_lock:
            if self.tracking_enabled and allow_tracking:
                try:
                    results = self.model.track(**predict_kwargs, persist=True, tracker="bytetrack.yaml")
                except ModuleNotFoundError as exc:
                    print(f"[Detector] ByteTrack dinonaktifkan ({exc}), fallback ke predict().")
                    self.tracking_enabled = False
                    results = self.model.predict(**predict_kwargs)
            else:
                results = self.model.predict(**predict_kwargs)

        result = results[0]
        boxes = result.boxes

        parsed_detections = []
        counts = {"fly": 0, "rat": 0}
        max_conf = 0.0

        if boxes is not None and len(boxes) > 0:
            xyxy = boxes.xyxy.detach().cpu().numpy()
            confs = boxes.conf.detach().cpu().numpy()
            clss = boxes.cls.detach().cpu().numpy().astype(int)
            ids = (
                boxes.id.detach().cpu().numpy().astype(int)
                if boxes.id is not None
                else [-1] * len(xyxy)
            )

            for box, conf, cls_id, track_id in zip(xyxy, confs, clss, ids):
                bx1, by1, bx2, by2 = map(float, box)
                bw = bx2 - bx1
                bh = by2 - by1

                if bw < self.min_w or bh < self.min_h or (bw * bh) < self.min_area:
                    continue

                cls_name = self.class_names.get(int(cls_id), f"class_{cls_id}").lower()
                if cls_name in counts:
                    counts[cls_name] += 1
                else:
                    counts[cls_name] = counts.get(cls_name, 0) + 1

                max_conf = max(max_conf, float(conf))
                bx1 += offset_x
                bx2 += offset_x
                by1 += offset_y
                by2 += offset_y

                parsed_detections.append({
                    "box": [bx1, by1, bx2, by2],
                    "conf": float(conf),
                    "class_id": int(cls_id),
                    "class_name": cls_name,
                    "track_id": int(track_id),
                })

        if len(parsed_detections) > 0:
            self.consecutive_detections += 1
        else:
            self.consecutive_detections = 0

        is_valid = self.consecutive_detections >= self.confirm_frames_threshold

        elapsed = time.perf_counter() - start_t
        instant_fps = 1.0 / max(elapsed, 1e-6)
        self._fps_ema = instant_fps if self._fps_ema == 0 else 0.85 * self._fps_ema + 0.15 * instant_fps
        self.last_fps = self._fps_ema

        return is_valid, parsed_detections, max_conf, self.last_fps, counts
