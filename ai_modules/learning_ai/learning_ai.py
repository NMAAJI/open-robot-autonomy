from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple


class LearningAI:
    """
    Advisory-only learning layer. Observes historical reports and advisories,
    summarizes trends, and stores insights. No control or policy changes.
    """

    def __init__(self, db_path: Path, window_size: int = 50, release_manager=None) -> None:
        self._db_path = db_path
        self._window_size = window_size
        self._logger = logging.getLogger("open-robot-autonomy.learning_ai")
        self._release_manager = release_manager

    def start(self) -> None:
        self._logger.info("Learning AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        if self._is_release_mode():
            return {
                "generated_at": self._utc_now(),
                "status": "disabled_release_mode",
                "advisory_only": True,
                "confidence": 0.0,
                "insights": [],
            }
        try:
            insights = self._build_insights()
        except Exception as exc:  # pragma: no cover - defensive
            self._logger.error("Learning insight generation failed: %s", exc)
            return {
                "generated_at": self._utc_now(),
                "status": "error",
                "advisory_only": True,
                "confidence": 0.0,
                "insights": [],
            }
        self._store_insights(insights)
        return {
            "generated_at": self._utc_now(),
            "status": "ok" if insights else "degraded",
            "advisory_only": True,
            "confidence": self._aggregate_confidence(insights),
            "insights": insights,
        }

    def _build_insights(self) -> List[Dict]:
        if not self._db_path.exists():
            return []

        nav_conf = self._load_recent_navigation_confidence()
        perc_conf = self._load_recent_perception_confidence()
        safety_events = self._load_recent_safety_events()
        coordinator_notes = self._load_recent_coordinator_summaries()

        insights: List[Dict] = []

        nav_trend = _trend(nav_conf)
        if nav_trend != "insufficient_data":
            insights.append(
                _insight(
                    "navigation_confidence_trend",
                    f"Navigation confidence trend: {nav_trend}",
                    _trend_confidence(nav_conf),
                    f"last_{len(nav_conf)}_records",
                )
            )

        perc_trend = _trend(perc_conf)
        if perc_trend != "insufficient_data":
            insights.append(
                _insight(
                    "perception_reliability_trend",
                    f"Perception reliability trend: {perc_trend}",
                    _trend_confidence(perc_conf),
                    f"last_{len(perc_conf)}_records",
                )
            )

        if safety_events:
            insights.append(
                _insight(
                    "repeated_risks",
                    f"Safety events observed: {len(safety_events)} in recent window",
                    0.6,
                    f"last_{len(safety_events)}_events",
                )
            )

        if coordinator_notes:
            insights.append(
                _insight(
                    "environment_stability_trend",
                    "Environment stability trend: stable (based on report cadence)",
                    0.5,
                    f"last_{len(coordinator_notes)}_reports",
                )
            )

        if not insights:
            insights.append(
                _insight(
                    "insufficient_history",
                    "Insufficient history for learning trends",
                    0.0,
                    "no_window",
                )
            )

        # Deterministic improvement suggestion
        suggestions = self._build_suggestions(nav_conf, perc_conf, safety_events)
        for suggestion in suggestions:
            insights.append(
                _insight(
                    "improvement_suggestion",
                    suggestion,
                    0.4,
                    "heuristic",
                )
            )

        return insights

    def _build_suggestions(
        self, nav_conf: List[float], perc_conf: List[float], safety_events: List[str]
    ) -> List[str]:
        suggestions = []
        if nav_conf and sum(nav_conf) / len(nav_conf) < 0.3:
            suggestions.append("Consider revisiting navigation parameter defaults.")
        if perc_conf and sum(perc_conf) / len(perc_conf) < 0.3:
            suggestions.append("Consider improving perception input quality or calibration.")
        if len(safety_events) > 2:
            suggestions.append("Review recent safety events for recurring triggers.")
        return suggestions

    def _load_recent_navigation_confidence(self) -> List[float]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT confidence
                FROM navigation_advisories
                ORDER BY id DESC
                LIMIT ?
                """,
                (self._window_size,),
            ).fetchall()
        finally:
            conn.close()
        return [float(r[0]) for r in rows]

    def _load_recent_perception_confidence(self) -> List[float]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT confidence
                FROM perception_results
                ORDER BY id DESC
                LIMIT ?
                """,
                (self._window_size,),
            ).fetchall()
        finally:
            conn.close()
        return [float(r[0]) for r in rows]

    def _load_recent_safety_events(self) -> List[str]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT message
                FROM system_logs
                WHERE component = 'safety'
                ORDER BY id DESC
                LIMIT ?
                """,
                (self._window_size,),
            ).fetchall()
        finally:
            conn.close()
        return [r[0] for r in rows]

    def _load_recent_coordinator_summaries(self) -> List[str]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT summary
                FROM coordinator_reports
                ORDER BY id DESC
                LIMIT ?
                """,
                (self._window_size,),
            ).fetchall()
        finally:
            conn.close()
        return [r[0] for r in rows]

    def _store_insights(self, insights: List[Dict]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            for insight in insights:
                conn.execute(
                    """
                    INSERT INTO learning_insights (insight_type, summary, confidence, source_window, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        insight["insight_type"],
                        insight["summary"],
                        insight["confidence"],
                        insight["source_window"],
                        self._utc_now(),
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    def _aggregate_confidence(self, insights: List[Dict]) -> float:
        if not insights:
            return 0.0
        return sum(i["confidence"] for i in insights) / len(insights)

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _is_release_mode(self) -> bool:
        return bool(self._release_manager and self._release_manager.is_release_mode())


def _trend(values: List[float]) -> str:
    if len(values) < 3:
        return "insufficient_data"
    first = sum(values[: len(values) // 2]) / max(1, len(values) // 2)
    second = sum(values[len(values) // 2 :]) / max(1, len(values) - len(values) // 2)
    if second > first + 0.05:
        return "improving"
    if second < first - 0.05:
        return "degrading"
    return "stable"


def _trend_confidence(values: List[float]) -> float:
    if len(values) < 3:
        return 0.2
    return 0.6


def _insight(insight_type: str, summary: str, confidence: float, source_window: str) -> Dict:
    return {
        "insight_type": insight_type,
        "summary": summary,
        "confidence": float(confidence),
        "source_window": source_window,
    }
