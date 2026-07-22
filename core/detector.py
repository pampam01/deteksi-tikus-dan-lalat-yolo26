from ultralytics import YOLO
import time
import cv2

class Detector:
    def __init__(self, model_path: str):
        self.model_path = model_path
        self.model = None
        self.load_model()
        
        # Temporal confirmation variables
        self.confirm_frames_threshold = 3
        self.consecutive_detections = 0
        
        # Thresholds
        self.conf_threshold = 0.20
        self.iou_threshold = 0.45
        self.imgsz = 640
        self.class_id = 0
        self.min_w = 6
        self.min_h = 6
        self.min_area = 40
        
        # Tracking
        self.tracking_enabled = True
        
        # ROI
        self.roi_enabled = False
        self.roi = (0, 0, 640, 480) # x1, y1, x2, y2
        
        # Stats
        self.last_fps = 0.0
        self._fps_ema = 0.0

    def load_model(self):
        try:
            self.model = YOLO(self.model_path)
            # Determine class_id for "fly" if possible
            if hasattr(self.model, 'names'):
                for k, v in self.model.names.items():
                    if str(v).lower() == 'fly':
                        self.class_id = int(k)
                        break
        except Exception as e:
            print(f"Failed to load model {self.model_path}: {e}")
            self.model = None

    def set_params(self, conf: float, iou: float, imgsz: int, class_id: int, 
                   min_w: int, min_h: int, min_area: int, confirm_frames: int, tracking: bool,
                   roi_enabled: bool, roi: tuple):
        self.conf_threshold = conf
        self.iou_threshold = iou
        self.imgsz = imgsz
        self.class_id = class_id
        self.min_w = min_w
        self.min_h = min_h
        self.min_area = min_area
        self.confirm_frames_threshold = confirm_frames
        self.tracking_enabled = tracking
        self.roi_enabled = roi_enabled
        self.roi = roi

    def detect(self, frame):
        """
        Run inference on the frame.
        Returns: is_valid_detection (bool), detections (list), max_conf (float), fps (float)
        """
        if self.model is None:
            return False, [], 0.0, 0.0
            
        start_t = time.perf_counter()
        
        infer_frame = frame
        offset_x, offset_y = 0, 0
        
        if self.roi_enabled:
            x1, y1, x2, y2 = self.roi
            # Clamp to frame dimensions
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
            verbose=False,
            classes=[self.class_id]
        )
        
        if self.tracking_enabled:
            results = self.model.track(**predict_kwargs, persist=True, tracker="bytetrack.yaml")
        else:
            results = self.model.predict(**predict_kwargs)
            
        result = results[0]
        boxes = result.boxes
        
        parsed_detections = []
        max_conf = 0.0
        
        if boxes is not None and len(boxes) > 0:
            xyxy = boxes.xyxy.detach().cpu().numpy()
            confs = boxes.conf.detach().cpu().numpy()
            ids = (
                boxes.id.detach().cpu().numpy().astype(int)
                if boxes.id is not None
                else [-1] * len(xyxy)
            )
            
            for box, conf, track_id in zip(xyxy, confs, ids):
                bx1, by1, bx2, by2 = map(float, box)
                bw = bx2 - bx1
                bh = by2 - by1
                
                if bw < self.min_w or bh < self.min_h or (bw * bh) < self.min_area:
                    continue
                    
                max_conf = max(max_conf, conf)
                
                # Add offset if ROI was used
                bx1 += offset_x
                bx2 += offset_x
                by1 += offset_y
                by2 += offset_y
                
                parsed_detections.append({
                    "box": [bx1, by1, bx2, by2],
                    "conf": float(conf),
                    "class_id": self.class_id,
                    "track_id": int(track_id)
                })
                
        # Temporal confirmation
        if len(parsed_detections) > 0:
            self.consecutive_detections += 1
        else:
            self.consecutive_detections = 0
            
        is_valid = self.consecutive_detections >= self.confirm_frames_threshold
        
        elapsed = time.perf_counter() - start_t
        instant_fps = 1.0 / max(elapsed, 1e-6)
        self._fps_ema = instant_fps if self._fps_ema == 0 else 0.9 * self._fps_ema + 0.1 * instant_fps
        self.last_fps = self._fps_ema
        
        return is_valid, parsed_detections, max_conf, self.last_fps
