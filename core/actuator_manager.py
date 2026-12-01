import time
import threading


class ActuatorState:
    IDLE = "IDLE"
    DETECTED = "DETECTED"
    ACTIVE = "ACTIVE"
    COOLDOWN = "COOLDOWN"


class ActuatorManager:
    def __init__(self, serial_controller):
        self.serial = serial_controller
        self.state = ActuatorState.IDLE

        self.duration_ms = 4000
        self.cooldown_seconds = 10
        self.auto_trigger = True

        self.state_lock = threading.Lock()

        self.last_trigger_time = 0.0
        self.cooldown_end_time = 0.0
        self.last_pest_label = ""

        # Register callbacks to serial controller
        self.serial.on_action_done = self._on_action_done

    def update_params(self, duration_ms: int, cooldown_sec: int, auto_trigger: bool):
        with self.state_lock:
            self.duration_ms = int(duration_ms)
            self.cooldown_seconds = int(cooldown_sec)
            self.auto_trigger = bool(auto_trigger)

    def _on_action_done(self):
        """Called asynchronously when Arduino reports ACTION_DONE."""
        with self.state_lock:
            if self.state == ActuatorState.ACTIVE:
                self.state = ActuatorState.COOLDOWN
                self.cooldown_end_time = time.time() + self.cooldown_seconds

    def _check_cooldown_locked(self):
        if self.state == ActuatorState.COOLDOWN:
            if time.time() >= self.cooldown_end_time:
                self.state = ActuatorState.IDLE
        elif self.state == ActuatorState.ACTIVE:
            # Failsafe if ACTION_DONE missed over serial (+0.5s margin)
            if time.time() - self.last_trigger_time > (self.duration_ms / 1000.0) + 0.5:
                self.state = ActuatorState.COOLDOWN
                self.cooldown_end_time = time.time() + self.cooldown_seconds

    def check_cooldown(self):
        with self.state_lock:
            self._check_cooldown_locked()

    def trigger_detection(self, pest_label: str = "Hama") -> bool:
        """Trigger pump & buzzer when IDLE and auto_trigger is enabled."""
        with self.state_lock:
            self._check_cooldown_locked()
            if not self.auto_trigger:
                return False

            if self.state == ActuatorState.IDLE:
                self.state = ActuatorState.DETECTED
                success = self.serial.send_detect(self.duration_ms, label=pest_label)
                if success:
                    self.state = ActuatorState.ACTIVE
                    self.last_trigger_time = time.time()
                    self.last_pest_label = pest_label
                    return True
                self.state = ActuatorState.IDLE
                return False
        return False

    def manual_full_cycle(self, pest_label: str = "Manual Test") -> bool:
        with self.state_lock:
            success = self.serial.send_detect(self.duration_ms, label=pest_label)
            if success:
                self.state = ActuatorState.ACTIVE
                self.last_trigger_time = time.time()
                self.last_pest_label = pest_label
                return True
            return False

    def get_state(self) -> str:
        with self.state_lock:
            self._check_cooldown_locked()
            return self.state

    def get_remaining_cooldown(self) -> float:
        with self.state_lock:
            self._check_cooldown_locked()
            if self.state != ActuatorState.COOLDOWN:
                return 0.0
            return max(0.0, self.cooldown_end_time - time.time())

    def get_remaining_active(self) -> float:
        with self.state_lock:
            self._check_cooldown_locked()
            if self.state != ActuatorState.ACTIVE:
                return 0.0
            elapsed = time.time() - self.last_trigger_time
            return max(0.0, (self.duration_ms / 1000.0) - elapsed)

    def emergency_stop(self):
        with self.state_lock:
            self.serial.send_all_off()
            self.state = ActuatorState.IDLE
            self.cooldown_end_time = 0.0

    def get_status_dict(self) -> dict:
        with self.state_lock:
            self._check_cooldown_locked()
            rem_cd = max(0.0, self.cooldown_end_time - time.time()) if self.state == ActuatorState.COOLDOWN else 0.0
            rem_act = max(0.0, (self.duration_ms / 1000.0) - (time.time() - self.last_trigger_time)) if self.state == ActuatorState.ACTIVE else 0.0
            return {
                "state": self.state,
                "duration_ms": self.duration_ms,
                "cooldown_seconds": self.cooldown_seconds,
                "auto_trigger": self.auto_trigger,
                "remaining_cooldown": round(rem_cd, 1),
                "remaining_active": round(rem_act, 1),
                "last_pest_label": self.last_pest_label,
            }
