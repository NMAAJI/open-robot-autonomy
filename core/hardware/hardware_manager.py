class HardwareManager:
    """
    Detects hardware state. Starts in SAFE IDLE MODE.
    No GPIO or motor control in Phase 1.
    """

    def __init__(self) -> None:
        self._configured = False
        self._safe_idle = True

    def start(self) -> None:
        # Placeholder for future hardware discovery.
        self._safe_idle = True
        self._configured = False

    def is_ready(self) -> bool:
        return self._configured and not self._safe_idle

    def request_motion(self, _command: object) -> bool:
        # Always refuse motion in Phase 1.
        return False
