from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


class HardwareAI:
    """
    Monitors offline hardware profile and suggests limits.
    No hardware access.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._logger = logging.getLogger("open-robot-autonomy.hardware_ai")
        self._last_profile: Dict[str, Any] = {}

    def start(self) -> None:
        self._last_profile = self._load_latest_profile()
        self._logger.info("Hardware AI started.")

    def receive(self, _message: Dict[str, Any]) -> None:
        # No-op for Phase 4 placeholder.
        return None

    def report(self) -> Dict[str, Any]:
        profile = self._last_profile or self._load_latest_profile()
        suggestions = []
        if profile:
            if profile.get("battery_voltage", 0) > 36.0:
                suggestions.append("consider_lower_voltage_for_initial_testing")
            if profile.get("motor_count", 0) > 16:
                suggestions.append("stagger_motor_startup")
        return {
            "generated_at": self._utc_now(),
            "profile_loaded": bool(profile),
            "suggestions": suggestions,
            "profile_snapshot": profile,
        }

    def _load_latest_profile(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT robot_type, motor_count, motor_type, motor_driver,
                       battery_voltage, battery_current, sensors_present,
                       emergency_stop_available, offline_capable, created_at
                FROM hardware_profile
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return {}
        return {
            "robot_type": row[0],
            "motor_count": row[1],
            "motor_type": row[2],
            "motor_driver": row[3],
            "battery_voltage": row[4],
            "battery_current": row[5],
            "sensors_present": row[6],
            "emergency_stop_available": bool(row[7]),
            "offline_capable": bool(row[8]),
            "created_at": row[9],
        }

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
