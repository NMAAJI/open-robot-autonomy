from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class CompactionResult:
    tables_compacted: List[str]
    entries_reduced: int
    summaries_created: int
    timestamp: str


class MemoryCompactor:
    """
    Deterministic, explicit compaction for long-term memory hygiene.
    No compaction in release mode. No safety/audit/release data loss.
    """

    def __init__(
        self,
        db_path: Path,
        release_manager=None,
        max_age_days: int = 30,
        max_entries: int = 1000,
    ) -> None:
        self._db_path = db_path
        self._release_manager = release_manager
        self._max_age_days = max_age_days
        self._max_entries = max_entries
        self._logger = logging.getLogger("open-robot-autonomy.memory_compactor")

    def start(self) -> None:
        self._logger.info("Memory Compactor ready (manual execution only).")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        last = self._load_last_run()
        if not last:
            return {"generated_at": self._utc_now(), "status": "no_compaction_runs"}
        return {
            "generated_at": self._utc_now(),
            "status": "ok",
            "last_run": last,
        }

    def compact(self, archive_dir: Path | None = None) -> CompactionResult:
        if self._is_release_mode():
            raise RuntimeError("Compaction is disabled in release mode.")
        if not self._db_path.exists():
            raise FileNotFoundError("Database not found for compaction.")

        tables = [
            "system_logs",
            "coordinator_reports",
            "learning_insights",
            "policy_suggestions",
            "navigation_advisories",
            "distillation_reports",
            "federation_reports",
            "regression_reports",
        ]
        cutoff = self._utc_now_minus_days(self._max_age_days)

        total_reduced = 0
        total_summaries = 0
        conn = sqlite3.connect(self._db_path)
        try:
            for table in tables:
                reduced, summaries = self._compact_table(conn, table, cutoff, archive_dir)
                total_reduced += reduced
                total_summaries += summaries
        finally:
            conn.close()

        result = CompactionResult(
            tables_compacted=tables,
            entries_reduced=total_reduced,
            summaries_created=total_summaries,
            timestamp=self._utc_now(),
        )
        self._store_run(result)
        return result

    def _compact_table(
        self,
        conn: sqlite3.Connection,
        table: str,
        cutoff: str,
        archive_dir: Path | None,
    ) -> Tuple[int, int]:
        rows = conn.execute(
            f"""
            SELECT id, created_at
            FROM {table}
            WHERE created_at < ?
            ORDER BY id ASC
            """,
            (cutoff,),
        ).fetchall()
        if len(rows) <= self._max_entries:
            return 0, 0

        to_compact = rows[: len(rows) - self._max_entries]
        ids = [r[0] for r in to_compact]
        time_range = f"{to_compact[0][1]}..{to_compact[-1][1]}"

        summary = {
            "count": len(ids),
            "min_id": ids[0],
            "max_id": ids[-1],
            "time_range": time_range,
        }
        self._store_summary(conn, table, time_range, summary)

        if archive_dir is not None:
            archive_dir.mkdir(parents=True, exist_ok=True)
            payload = {"table": table, "ids": ids, "time_range": time_range}
            (archive_dir / f"{table}_{ids[0]}_{ids[-1]}.json").write_text(
                json.dumps(payload, sort_keys=True, indent=2),
                encoding="utf-8",
            )

        conn.execute(
            f"""
            DELETE FROM {table}
            WHERE id IN ({",".join("?" * len(ids))})
            """,
            ids,
        )
        conn.commit()
        return len(ids), 1

    def _store_summary(
        self, conn: sqlite3.Connection, table: str, time_range: str, summary: Dict
    ) -> None:
        conn.execute(
            """
            INSERT INTO memory_summaries (source_table, time_range, summary_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (table, time_range, json.dumps(summary, sort_keys=True), self._utc_now()),
        )
        conn.commit()

    def _store_run(self, result: CompactionResult) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            reduction_ratio = 0.0
            if result.entries_reduced > 0:
                reduction_ratio = float(result.entries_reduced) / max(1, result.entries_reduced)
            conn.execute(
                """
                INSERT INTO compaction_runs (created_at, tables, reduction_ratio, notes)
                VALUES (?, ?, ?, ?)
                """,
                (
                    result.timestamp,
                    json.dumps(result.tables_compacted, sort_keys=True),
                    reduction_ratio,
                    "manual_compaction",
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def _load_last_run(self) -> Dict | None:
        if not self._db_path.exists():
            return None
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT created_at, tables, reduction_ratio, notes
                FROM compaction_runs
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return {
            "created_at": row[0],
            "tables": json.loads(row[1]),
            "reduction_ratio": row[2],
            "notes": row[3],
        }

    def _is_release_mode(self) -> bool:
        return bool(self._release_manager and self._release_manager.is_release_mode())

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _utc_now_minus_days(days: int) -> str:
        return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
