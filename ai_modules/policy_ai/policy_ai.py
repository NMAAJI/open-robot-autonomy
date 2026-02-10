from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple


class PolicyAI:
    """
    Advisory-only policy suggestion engine.
    Observes learning insights and generates human-readable policy ideas.
    """

    def __init__(self, db_path: Path, window_size: int = 50, release_manager=None) -> None:
        self._db_path = db_path
        self._window_size = window_size
        self._logger = logging.getLogger("open-robot-autonomy.policy_ai")
        self._release_manager = release_manager

    def start(self) -> None:
        self._logger.info("Policy AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        if self._is_release_mode():
            return {
                "generated_at": self._utc_now(),
                "status": "disabled_release_mode",
                "advisory_only": True,
                "suggestions": [],
            }
        try:
            suggestions = self._build_suggestions()
        except Exception as exc:  # pragma: no cover - defensive
            self._logger.error("Policy suggestion generation failed: %s", exc)
            return {
                "generated_at": self._utc_now(),
                "status": "error",
                "advisory_only": True,
                "suggestions": [],
            }
        self._store_suggestions(suggestions)
        return {
            "generated_at": self._utc_now(),
            "status": "ok" if suggestions else "degraded",
            "advisory_only": True,
            "suggestions": suggestions,
        }

    def _build_suggestions(self) -> List[Dict]:
        if not self._db_path.exists():
            return []

        insights = self._load_recent_insights()
        if not insights:
            return []

        latest_report = self._load_latest_coordinator_report()
        hardware = self._load_latest_hardware_profile()
        safety = self._load_latest_safety_limits()

        suggestions: List[Dict] = []
        insight_text = " | ".join([i["summary"] for i in insights])

        if _contains(insights, "perception_reliability_trend", "degrading"):
            suggestions.append(
                _suggestion(
                    "increase_sensor_validation",
                    "Increase sensor validation frequency in low-confidence conditions.",
                    "Perception reliability trend indicates degradation.",
                    0.7,
                    ["low_perception_confidence"],
                    insight_text,
                )
            )

        if _contains(insights, "navigation_confidence_trend", "degrading"):
            suggestions.append(
                _suggestion(
                    "conservative_navigation_mode",
                    "Prefer conservative navigation mode when confidence is low.",
                    "Navigation confidence trend indicates degradation.",
                    0.7,
                    ["low_navigation_confidence"],
                    insight_text,
                )
            )

        if _contains(insights, "repeated_risks", ""):
            suggestions.append(
                _suggestion(
                    "reduce_speed_in_risky_zones",
                    "Reduce speed in low-confidence or high-risk zones.",
                    "Repeated risk events detected in recent history.",
                    0.6,
                    ["repeated_risks"],
                    insight_text,
                )
            )

        if not suggestions:
            suggestions.append(
                _suggestion(
                    "maintain_current_policy",
                    "Maintain current advisory policies; no clear instability detected.",
                    "Insights do not indicate instability.",
                    0.4,
                    ["stable_conditions"],
                    insight_text,
                )
            )

        return _rank(suggestions)

    def _load_recent_insights(self) -> List[Dict]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT insight_type, summary, confidence, source_window
                FROM learning_insights
                ORDER BY id DESC
                LIMIT ?
                """,
                (self._window_size,),
            ).fetchall()
        finally:
            conn.close()
        return [
            {
                "insight_type": r[0],
                "summary": r[1],
                "confidence": float(r[2]),
                "source_window": r[3],
            }
            for r in rows
        ]

    def _load_latest_coordinator_report(self) -> Dict:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT report_json
                FROM coordinator_reports
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return {}
        return json.loads(row[0])

    def _load_latest_hardware_profile(self) -> Dict:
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

    def _load_latest_safety_limits(self) -> Dict:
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

    def _store_suggestions(self, suggestions: List[Dict]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            for s in suggestions:
                conn.execute(
                    """
                    INSERT INTO policy_suggestions
                        (policy_name, description, rationale, confidence, based_on_insights, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        s["policy_name"],
                        s["description"],
                        s["rationale"],
                        s["confidence_score"],
                        s["based_on_insights"],
                        self._utc_now(),
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _is_release_mode(self) -> bool:
        return bool(self._release_manager and self._release_manager.is_release_mode())


def _contains(insights: List[Dict], insight_type: str, keyword: str) -> bool:
    for i in insights:
        if i["insight_type"] == insight_type and (keyword in i["summary"]):
            return True
    return False


def _suggestion(
    policy_name: str,
    description: str,
    rationale: str,
    confidence_score: float,
    applicable_conditions: List[str],
    based_on_insights: str,
) -> Dict:
    return {
        "policy_name": policy_name,
        "description": description,
        "rationale": rationale,
        "confidence_score": float(confidence_score),
        "applicable_conditions": applicable_conditions,
        "based_on_insights": based_on_insights,
    }


def _rank(suggestions: List[Dict]) -> List[Dict]:
    return sorted(suggestions, key=lambda s: (-s["confidence_score"], s["policy_name"]))
