from __future__ import annotations

import logging
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


class LogAI:
    """
    Reads system logs and flags repeated issues.
    """

    def __init__(self, db_path: Path, limit: int = 200) -> None:
        self._db_path = db_path
        self._limit = limit
        self._logger = logging.getLogger("open-robot-autonomy.log_ai")

    def start(self) -> None:
        self._logger.info("Log AI started.")

    def receive(self, _message: Dict[str, Any]) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        logs = self._load_recent_logs()
        failure_messages = [msg for level, msg, _comp in logs if level == "ERROR"]
        counts = Counter(failure_messages)
        repeated = [msg for msg, count in counts.items() if count > 1]
        return {
            "generated_at": self._utc_now(),
            "log_count": len(logs),
            "repeated_errors": repeated,
            "recent_errors": [msg for msg, _count in counts.most_common(5)],
        }

    def _load_recent_logs(self) -> List[Tuple[str, str, str]]:
        if not self._db_path.exists():
            return []
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT level, message, component
                FROM system_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (self._limit,),
            ).fetchall()
        finally:
            conn.close()
        return [(row[0], row[1], row[2]) for row in rows]

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
