from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


class NavigationAI:
    """
    Advisory-only navigation and decision layer.
    Never executes movement or sends motor commands.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._logger = logging.getLogger("open-robot-autonomy.navigation_ai")
        self._last_advisory: Dict[str, Any] = {}

    def start(self) -> None:
        self._logger.info("Navigation AI started.")

    def receive(self, _message: Dict[str, Any]) -> None:
        # No inbound routing in Phase 10.
        return None

    def report(self) -> Dict[str, Any]:
        try:
            advisory = self._build_advisory()
        except Exception as exc:  # pragma: no cover - defensive
            self._logger.error("Navigation advisory failed: %s", exc)
            return {
                "generated_at": self._utc_now(),
                "status": "error",
                "advisory_only": True,
                "confidence": 0.0,
                "notes": ["internal_error"],
            }
        self._store_advisory(advisory)
        self._last_advisory = advisory
        return advisory

    def _build_advisory(self) -> Dict[str, Any]:
        perception = self._load_latest_perception()
        hardware = self._load_latest_hardware_profile()
        safety = self._load_latest_safety_limits()

        notes = []
        hints = []
        suggested_goals = []
        confidence = 0.0

        if not perception:
            notes.append("no_perception_data")
            return {
                "generated_at": self._utc_now(),
                "status": "degraded",
                "advisory_only": True,
                "suggested_goals": suggested_goals,
                "path_hints": hints,
                "confidence": confidence,
                "notes": notes,
            }

        pose = perception.get("pose", {})
        map_summary = perception.get("map", {})
        confidence = float(perception.get("confidence") or 0.0)

        if confidence < 0.3:
            hints.append("low_confidence_zone")
        if map_summary:
            if map_summary.get("resolution", 0.0) > 0.2:
                hints.append("coarse_map_resolution")

        if hardware:
            if int(hardware.get("motor_count", 0) or 0) > 16:
                hints.append("avoid_narrow_passages")
        if safety:
            if float(safety.get("max_joint_velocity", 0.0) or 0.0) < 0.5:
                hints.append("prefer_short_moves")

        # Deterministic goal suggestion: simple forward offset from pose if available.
        if isinstance(pose, dict):
            pos = pose.get("position", {})
            if all(k in pos for k in ("x", "y")):
                suggested_goals.append(
                    {
                        "x": float(pos.get("x", 0.0)) + 1.0,
                        "y": float(pos.get("y", 0.0)),
                        "z": float(pos.get("z", 0.0)) if "z" in pos else 0.0,
                    }
                )

        status = "ok" if confidence >= 0.3 else "degraded"
        return {
            "generated_at": self._utc_now(),
            "status": status,
            "advisory_only": True,
            "suggested_goals": suggested_goals,
            "path_hints": hints,
            "confidence": confidence,
            "notes": notes,
        }

    def _load_latest_perception(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT pose_json, map_json, confidence
                FROM perception_results
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return {}
        return {
            "pose": json.loads(row[0]),
            "map": json.loads(row[1]),
            "confidence": row[2],
        }

    def _load_latest_hardware_profile(self) -> Dict[str, Any]:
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

    def _load_latest_safety_limits(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT max_joint_velocity, max_joint_effort, max_temperature_c, max_voltage_v, created_at
                FROM safety_limits
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return {}
        return {
            "max_joint_velocity": row[0],
            "max_joint_effort": row[1],
            "max_temperature_c": row[2],
            "max_voltage_v": row[3],
            "created_at": row[4],
        }

    def _store_advisory(self, advisory: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO navigation_advisories (advisory_json, confidence, created_at)
                VALUES (?, ?, ?)
                """,
                (json.dumps(advisory, sort_keys=True), advisory.get("confidence", 0.0), self._utc_now()),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
