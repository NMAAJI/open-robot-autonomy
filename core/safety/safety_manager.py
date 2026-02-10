import time
from dataclasses import dataclass


@dataclass(frozen=True)
class SafetyLimits:
    max_joint_velocity: float
    max_joint_effort: float
    max_temperature_c: float
    max_voltage_v: float


class SafetyManager:
    """
    Central safety authority. Can block all actions.
    """

    def __init__(self) -> None:
        self._limits = SafetyLimits(
            max_joint_velocity=1.0,
            max_joint_effort=1.0,
            max_temperature_c=70.0,
            max_voltage_v=24.0,
        )
        self._started_at = None
        self._emergency_stop = False

    def start(self) -> None:
        # Minimal startup to remain fail-safe by default.
        self._started_at = time.time()

    def is_safe(self) -> bool:
        # Safety first: if emergency stop is active, nothing is safe.
        return not self._emergency_stop

    def emergency_stop(self, reason: str | None = None) -> None:
        # Latch e-stop; only a fresh reboot should clear this in Phase 1.
        self._emergency_stop = True
