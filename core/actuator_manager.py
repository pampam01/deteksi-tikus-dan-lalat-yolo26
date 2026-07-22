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
        
        # Register callbacks to serial controller
        self.serial.on_action_done = self._on_action_done
        
    def update_params(self, duration_ms: int, cooldown_sec: int, auto_trigger: bool):
        with self.state_lock:
            self.duration_ms = duration_ms
            self.cooldown_seconds = cooldown_sec
            self.auto_trigger = auto_trigger
            
    def _on_action_done(self):
        """Called asynchronously when Arduino reports ACTION_DONE."""
        with self.state_lock:
            if self.state == ActuatorState.ACTIVE:
                self.state = ActuatorState.COOLDOWN
                self.cooldown_end_time = time.time() + self.cooldown_seconds

    def check_cooldown(self):
        """Update state from COOLDOWN to IDLE if time is up, or fix stuck ACTIVE."""
        with self.state_lock:
            if self.state == ActuatorState.COOLDOWN:
                if time.time() >= self.cooldown_end_time:
                    self.state = ActuatorState.IDLE
            elif self.state == ActuatorState.ACTIVE:
                # Failsafe: if stuck in ACTIVE for longer than duration + 2 seconds, force to IDLE
                if time.time() - self.last_trigger_time > (self.duration_ms / 1000.0) + 2.0:
                    self.state = ActuatorState.IDLE

    def trigger_detection(self) -> bool:
        """
        Called when a valid detection occurs.
        Returns True if actuator was triggered.
        """
        self.check_cooldown()
        
        with self.state_lock:
            if not self.auto_trigger:
                return False
                
            if self.state == ActuatorState.IDLE:
                self.state = ActuatorState.DETECTED
                # Send serial command
                success = self.serial.send_detect(self.duration_ms)
                if success:
                    self.state = ActuatorState.ACTIVE
                    self.last_trigger_time = time.time()
                    return True
                else:
                    # Serial failed, fallback to IDLE so it can retry
                    self.state = ActuatorState.IDLE
                    return False
        return False
        
    def get_state(self) -> str:
        self.check_cooldown()
        return self.state
        
    def get_remaining_cooldown(self) -> float:
        if self.state != ActuatorState.COOLDOWN:
            return 0.0
        rem = self.cooldown_end_time - time.time()
        return max(0.0, rem)
        
    def emergency_stop(self):
        with self.state_lock:
            self.serial.send_all_off()
            self.state = ActuatorState.IDLE
            self.cooldown_end_time = 0.0
