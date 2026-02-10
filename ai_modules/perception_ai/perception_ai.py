from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


class PerceptionAI:
    """
    Advisory-only perception + SLAM placeholder.
    Consumes events (e.g., from ros_bridge), produces pose/map/confidence.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._logger = logging.getLogger("open-robot-autonomy.perception_ai")
        self._last_pose: Dict[str, Any] = {}
        self._last_map: Dict[str, Any] = {}
        self._last_confidence: float = 0.0
        self._last_topic: str = "n/a"

    def start(self) -> None:
        self._logger.info("Perception AI started.")

    def receive(self, message: Dict[str, Any]) -> None:
        # Deterministic placeholder: parse event dicts only.
        topic = str(message.get("topic", "unknown"))
        payload = message.get("message", {})
        if isinstance(payload, dict):
            if "pose" in payload:
                self._last_pose = payload.get("pose") or {}
                self._last_topic = topic
            if "map" in payload:
                self._last_map = payload.get("map") or {}
                self._last_topic = topic
            if "confidence" in payload:
                self._last_confidence = float(payload.get("confidence") or 0.0)

        self._store_result()

    def report(self) -> Dict[str, Any]:
        return {
            "generated_at": self._utc_now(),
            "pose": self._last_pose,
            "map": self._last_map,
            "confidence": self._last_confidence,
            "source_topic": self._last_topic,
            "advisory_only": True,
        }

    def _store_result(self) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO perception_results (pose_json, map_json, confidence, source_topic, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    json.dumps(self._last_pose, sort_keys=True),
                    json.dumps(self._last_map, sort_keys=True),
                    self._last_confidence,
                    self._last_topic,
                    self._utc_now(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
