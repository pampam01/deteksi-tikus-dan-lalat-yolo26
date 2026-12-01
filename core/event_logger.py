from datetime import datetime
from pathlib import Path
import threading
import cv2
import numpy as np
import pandas as pd

LOG_COLUMNS = [
    "timestamp",
    "detected_classes",
    "fly_count",
    "rat_count",
    "total_count",
    "confidence_max",
    "track_ids",
    "source",
    "model_name",
    "inference_fps",
    "actuator_triggered",
    "actuator_duration_ms",
    "serial_port",
    "arduino_response",
    "snapshot_path",
    "status",
]


class EventLogger:
    def __init__(self, csv_path: str, snapshot_dir: str, max_snapshots: int = 50):
        self.csv_path = Path(csv_path)
        self.snapshot_dir = Path(snapshot_dir)
        self.max_snapshots = max(0, int(max_snapshots))
        self._lock = threading.Lock()

        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_csv_header()

    def _ensure_csv_header(self):
        if not self.csv_path.exists():
            pd.DataFrame(columns=LOG_COLUMNS).to_csv(self.csv_path, index=False)
            return

        # Migrate old single-class CSV header seamlessly if schema changed
        try:
            existing = pd.read_csv(self.csv_path)
            if list(existing.columns) != LOG_COLUMNS:
                for col in LOG_COLUMNS:
                    if col not in existing.columns:
                        existing[col] = ""
                if "fly_count" in existing.columns and "total_count" in existing.columns:
                    existing["total_count"] = existing["total_count"].replace("", np.nan).fillna(existing["fly_count"])
                existing = existing[LOG_COLUMNS]
                existing.to_csv(self.csv_path, index=False)
        except Exception:
            pd.DataFrame(columns=LOG_COLUMNS).to_csv(self.csv_path, index=False)

    def log_event(self, event_data: dict, frame: np.ndarray | None = None) -> str:
        """Log a multi-pest detection event to CSV and save optional snapshot."""
        timestamp = datetime.now()
        snapshot_path_str = ""

        if frame is not None:
            filename = f"pest_{timestamp.strftime('%Y%m%d_%H%M%S_%f')[:-3]}.jpg"
            snapshot_path = self.snapshot_dir / filename
            cv2.imwrite(str(snapshot_path), frame)
            snapshot_path_str = str(snapshot_path)
            self._prune_old_snapshots()

        row = {
            "timestamp": timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "detected_classes": event_data.get("detected_classes", ""),
            "fly_count": int(event_data.get("fly_count", 0)),
            "rat_count": int(event_data.get("rat_count", 0)),
            "total_count": int(event_data.get("total_count", int(event_data.get("fly_count", 0)) + int(event_data.get("rat_count", 0)))),
            "confidence_max": round(float(event_data.get("confidence_max", 0.0)), 4),
            "track_ids": str(event_data.get("track_ids", "")),
            "source": str(event_data.get("source", "")),
            "model_name": str(event_data.get("model_name", "")),
            "inference_fps": round(float(event_data.get("inference_fps", 0.0)), 2),
            "actuator_triggered": bool(event_data.get("actuator_triggered", False)),
            "actuator_duration_ms": int(event_data.get("actuator_duration_ms", 0)),
            "serial_port": str(event_data.get("serial_port", "")),
            "arduino_response": str(event_data.get("arduino_response", "")),
            "snapshot_path": snapshot_path_str,
            "status": str(event_data.get("status", "OK")),
        }

        with self._lock:
            pd.DataFrame([row], columns=LOG_COLUMNS).to_csv(self.csv_path, mode="a", header=False, index=False)
        return snapshot_path_str

    def get_recent_logs(self, n: int = 20) -> list[dict]:
        with self._lock:
            if not self.csv_path.exists():
                return []
            try:
                df = pd.read_csv(self.csv_path)
                if df.empty:
                    return []
                recent = df.tail(n).iloc[::-1].fillna("")
                return recent.to_dict("records")
            except Exception:
                return []

    def get_stats_today(self) -> dict:
        with self._lock:
            if not self.csv_path.exists():
                return {"events": 0, "triggers": 0, "fly_total": 0, "rat_total": 0}
            try:
                df = pd.read_csv(self.csv_path)
                if df.empty:
                    return {"events": 0, "triggers": 0, "fly_total": 0, "rat_total": 0}
                today_str = datetime.now().strftime("%Y-%m-%d")
                df_today = df[df["timestamp"].astype(str).str.startswith(today_str, na=False)]
                triggers = int((df_today["actuator_triggered"].astype(str).str.lower() == "true").sum())
                fly_total = int(pd.to_numeric(df_today["fly_count"], errors="coerce").fillna(0).sum())
                rat_total = int(pd.to_numeric(df_today["rat_count"], errors="coerce").fillna(0).sum())
                return {
                    "events": int(len(df_today)),
                    "triggers": triggers,
                    "fly_total": fly_total,
                    "rat_total": rat_total,
                }
            except Exception:
                return {"events": 0, "triggers": 0, "fly_total": 0, "rat_total": 0}

    def _prune_old_snapshots(self):
        if self.max_snapshots <= 0 or not self.snapshot_dir.exists():
            return
        files = sorted(self.snapshot_dir.glob("*.jpg"), key=lambda p: p.stat().st_mtime)
        excess = len(files) - self.max_snapshots
        for old_file in files[:max(0, excess)]:
            try:
                old_file.unlink()
            except Exception:
                pass

    def clear_logs(self):
        with self._lock:
            if self.csv_path.exists():
                self.csv_path.unlink()
            if self.snapshot_dir.exists():
                for jpg in self.snapshot_dir.glob("*.jpg"):
                    try:
                        jpg.unlink()
                    except Exception:
                        pass
            pd.DataFrame(columns=LOG_COLUMNS).to_csv(self.csv_path, index=False)
