import cv2
import numpy as np
from typing import List, Tuple

# BGR palette matching the web UI: emerald for fly (0), amber for rat (1)
CLASS_COLORS = {
    0: (129, 185, 16),   # Emerald (#10B981)
    1: (11, 158, 245),   # Amber (#F59E0B)
}


def draw_detections(
    frame: np.ndarray,
    detections: List[dict],
    roi: Tuple[int, int, int, int] | None = None,
) -> np.ndarray:
    """Draw clean bounding boxes, class pill labels, and optional ROI on a BGR frame."""
    out_frame = frame.copy()

    if roi is not None:
        rx1, ry1, rx2, ry2 = map(int, roi)
        cv2.rectangle(out_frame, (rx1, ry1), (rx2, ry2), (245, 200, 60), 1, cv2.LINE_AA)
        cv2.putText(
            out_frame,
            "ROI",
            (rx1 + 4, max(16, ry1 - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (245, 200, 60),
            1,
            cv2.LINE_AA,
        )

    for det in detections:
        x1, y1, x2, y2 = map(int, det["box"])
        conf = float(det["conf"])
        cls_id = int(det.get("class_id", 0))
        cls_name = str(det.get("class_name", "fly" if cls_id == 0 else "rat")).capitalize()
        track_id = int(det.get("track_id", -1))

        color = CLASS_COLORS.get(cls_id, (220, 220, 220))
        cv2.rectangle(out_frame, (x1, y1), (x2, y2), color, 2, cv2.LINE_AA)

        label = f"{cls_name} {conf:.2f}"
        if track_id != -1:
            label += f" #{track_id}"

        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 0.50
        thickness = 1
        (tw, th), baseline = cv2.getTextSize(label, font, scale, thickness)

        top = max(0, y1 - th - baseline - 6)
        cv2.rectangle(out_frame, (x1, top), (x1 + tw + 10, top + th + baseline + 6), color, -1)
        cv2.putText(
            out_frame,
            label,
            (x1 + 5, top + th + 3),
            font,
            scale,
            (15, 23, 42),
            thickness,
            cv2.LINE_AA,
        )

    return out_frame


def draw_status_overlay(
    frame: np.ndarray,
    status_text: str,
    fps: float,
    count: int,
    is_active: bool,
) -> np.ndarray:
    """Keep compatibility helper for compact top-left status badge."""
    out_frame = frame.copy()
    h, w = out_frame.shape[:2]
    bar_w = min(w, 380)
    overlay = out_frame.copy()
    cv2.rectangle(overlay, (10, 10), (bar_w, 38), (15, 23, 42), -1)
    out_frame = cv2.addWeighted(overlay, 0.72, out_frame, 0.28, 0)

    color = (11, 158, 245) if is_active else (226, 232, 240)
    text = f"{status_text}  |  Objek: {count}  |  {fps:.1f} FPS"
    cv2.putText(out_frame, text, (18, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.50, color, 1, cv2.LINE_AA)
    return out_frame
