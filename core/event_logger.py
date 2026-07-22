import pandas as pd
from pathlib import Path
from datetime import datetime
import cv2
import numpy as np
import os

class EventLogger:
    def __init__(self, csv_path: str, snapshot_dir: str):
        self.csv_path = Path(csv_path)
        self.snapshot_dir = Path(snapshot_dir)
        
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize CSV if not exists
        if not self.csv_path.exists():
            df = pd.DataFrame(columns=[
                "timestamp", "confidence_max", "fly_count", "track_ids", 
                "esp32_url", "model_name", "inference_fps", "actuator_triggered", 
                "actuator_duration_ms", "serial_port", "arduino_response", 
                "snapshot_path", "status", "error_message"
            ])
            df.to_csv(self.csv_path, index=False)

    def log_event(self, event_data: dict, frame: np.ndarray = None) -> str:
        """
        Log an event to CSV and save snapshot if frame is provided.
        Returns snapshot path if saved, else empty string.
        """
        timestamp = datetime.now()
        snapshot_path_str = ""
        
        if frame is not None:
            filename = f"fly_{timestamp.strftime('%Y%m%d_%H%M%S_%f')[:-3]}.jpg"
            snapshot_path = self.snapshot_dir / filename
            cv2.imwrite(str(snapshot_path), frame)
            snapshot_path_str = str(snapshot_path)
        
        event_data["timestamp"] = timestamp.strftime("%Y-%m-%d %H:%M:%S")
        event_data["snapshot_path"] = snapshot_path_str
        
        # Default missing keys
        defaults = {
            "confidence_max": 0.0, "fly_count": 0, "track_ids": "", 
            "esp32_url": "", "model_name": "", "inference_fps": 0.0, 
            "actuator_triggered": False, "actuator_duration_ms": 0, 
            "serial_port": "", "arduino_response": "", 
            "status": "OK", "error_message": ""
        }
        for k, v in defaults.items():
            event_data.setdefault(k, v)
            
        df = pd.DataFrame([event_data])
        # Append to CSV
        df.to_csv(self.csv_path, mode='a', header=False, index=False)
        return snapshot_path_str
        
    def get_recent_logs(self, n: int = 20) -> pd.DataFrame:
        """Get N recent logs."""
        if not self.csv_path.exists():
            return pd.DataFrame()
        try:
            df = pd.read_csv(self.csv_path)
            return df.tail(n).iloc[::-1] # Return reversed (newest first)
        except Exception:
            return pd.DataFrame()
            
    def get_stats_today(self) -> dict:
        """Get basic stats for today."""
        if not self.csv_path.exists():
            return {"events": 0, "triggers": 0}
        try:
            df = pd.read_csv(self.csv_path)
            today_str = datetime.now().strftime("%Y-%m-%d")
            df_today = df[df['timestamp'].str.startswith(today_str, na=False)]
            return {
                "events": len(df_today),
                "triggers": len(df_today[df_today['actuator_triggered'] == True])
            }
        except Exception:
            return {"events": 0, "triggers": 0}
            
    def clear_logs(self):
        if self.csv_path.exists():
            self.csv_path.unlink()
        self.__init__(str(self.csv_path), str(self.snapshot_dir))
