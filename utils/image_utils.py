import cv2
import numpy as np
from typing import List, Tuple

def draw_detections(frame: np.ndarray, detections: List[dict], roi: Tuple[int, int, int, int] = None) -> np.ndarray:
    """
    Draw bounding boxes, confidences, and optional ROI on the frame.
    detections format: [{'box': [x1, y1, x2, y2], 'conf': float, 'class_id': int, 'track_id': int}]
    """
    out_frame = frame.copy()
    
    # Draw ROI if provided
    if roi is not None:
        rx1, ry1, rx2, ry2 = roi
        cv2.rectangle(out_frame, (rx1, ry1), (rx2, ry2), (255, 255, 0), 2)
        cv2.putText(out_frame, "ROI", (rx1, max(15, ry1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)

    for det in detections:
        box = det['box']
        conf = det['conf']
        track_id = det.get('track_id', -1)
        
        x1, y1, x2, y2 = map(int, box)
        
        # Color based on whether it has a track ID
        color = (0, 255, 0) if track_id == -1 else (0, 200, 255)
        
        # Draw box
        cv2.rectangle(out_frame, (x1, y1), (x2, y2), color, 2)
        
        # Draw label
        label = f"Fly {conf:.2f}"
        if track_id != -1:
            label += f" ID:{track_id}"
            
        cv2.putText(out_frame, label, (x1, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

    return out_frame

def draw_status_overlay(frame: np.ndarray, status_text: str, fps: float, count: int, is_active: bool) -> np.ndarray:
    """
    Overlay system status, FPS, and detection count.
    """
    out_frame = frame.copy()
    
    # Top overlay bar
    overlay = out_frame.copy()
    cv2.rectangle(overlay, (0, 0), (out_frame.shape[1], 40), (0, 0, 0), -1)
    out_frame = cv2.addWeighted(overlay, 0.6, out_frame, 0.4, 0)
    
    color = (0, 0, 255) if is_active else (255, 255, 255)
    
    text = f"STATUS: {status_text} | COUNT: {count} | FPS: {fps:.1f}"
    cv2.putText(out_frame, text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
    
    return out_frame
