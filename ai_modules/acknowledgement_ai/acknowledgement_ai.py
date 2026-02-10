from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional


@dataclass(frozen=True)
class AcknowledgementPolicy:
    valid_for_minutes: int = 60


class AcknowledgementAI:
    """
    Advisory-only human acknowledgement gate.
    Records acknowledgements and reports whether recent approval exists.
    """

    def __init__(self, db_path: Path, policy: AcknowledgementPolicy | None = None) -> None:
        self._db_path = db_path
        self._policy = policy or AcknowledgementPolicy()
        self._logger = logging.getLogger("open-robot-autonomy.acknowledgement_ai")

    def start(self) -> None:
        self._logger.info("Acknowledgement AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        return {
            "generated_at": self._utc_now(),
            "status": "idle",
            "valid_for_minutes": self._policy.valid_for_minutes,
        }

    def record_acknowledgement(self, action_type: str, note: str | None = None) -> bool:
        if not self._db_path.exists():
            return False
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO human_acknowledgements (action_type, note, created_at)
                VALUES (?, ?, ?)
                """,
                (action_type, note, self._utc_now()),
            )
            conn.commit()
        finally:
            conn.close()
        return True

    def is_acknowledged(self, action_type: str) -> bool:
        if not self._db_path.exists():
            return False
        cutoff = self._utc_now_minus_minutes(self._policy.valid_for_minutes)
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT created_at
                FROM human_acknowledgements
                WHERE action_type = ? AND created_at >= ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (action_type, cutoff),
            ).fetchone()
        finally:
            conn.close()
        return row is not None

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _utc_now_minus_minutes(minutes: int) -> str:
        return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat(
            timespec="seconds"
        )
