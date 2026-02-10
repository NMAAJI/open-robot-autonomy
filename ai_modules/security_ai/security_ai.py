from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


class SecurityAI:
    """
    Placeholder security checks based on local configuration.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._logger = logging.getLogger("open-robot-autonomy.security_ai")
        self._offline_capable = None

    def start(self) -> None:
        self._offline_capable = self._read_offline_flag()
        self._logger.info("Security AI started.")

    def receive(self, _message: Dict[str, Any]) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        offline_flag = self._offline_capable
        if offline_flag is None:
            offline_flag = self._read_offline_flag()
        return {
            "generated_at": self._utc_now(),
            "offline_capable": offline_flag,
            "alerts": [],
            "notes": ["no_network_monitoring_in_phase_4"],
        }

    def _read_offline_flag(self) -> bool | None:
        if not self._db_path.exists():
            return None
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT offline_capable
                FROM hardware_profile
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return bool(row[0])

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
