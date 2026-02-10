from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


class HealthAI:
    """
    Deterministic advisory-only system health scoring.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._logger = logging.getLogger("open-robot-autonomy.health_ai")

    def start(self) -> None:
        self._logger.info("Health AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {"generated_at": self._utc_now(), "status": "no_database"}

        scores = self._score()
        overall = int(round(sum(s["score"] for s in scores.values()) / len(scores)))
        report = {
            "generated_at": self._utc_now(),
            "overall_score": overall,
            "dimensions": scores,
        }
        self._store_report(report)
        return report

    def _score(self) -> Dict[str, Dict[str, Any]]:
        introspection = self._latest_row("introspection_reports")
        policy = self._latest_row("policy_suggestions")
        governance = self._latest_row("governance_reports")
        compaction = self._latest_row("compaction_runs")

        scores: Dict[str, Dict[str, Any]] = {}

        # Schema completeness: introspection report exists
        scores["schema_completeness"] = {
            "score": 25 if introspection else 10,
            "rationale": "introspection_present" if introspection else "introspection_missing",
        }

        # Advisory freshness: policy suggestions recent
        scores["advisory_freshness"] = {
            "score": 25 if policy else 10,
            "rationale": "policy_suggestions_present" if policy else "policy_suggestions_missing",
        }

        # Governance coverage: governance report present
        scores["governance_coverage"] = {
            "score": 25 if governance else 10,
            "rationale": "governance_present" if governance else "governance_missing",
        }

        # Compaction hygiene: at least one compaction run
        scores["compaction_hygiene"] = {
            "score": 25 if compaction else 10,
            "rationale": "compaction_present" if compaction else "compaction_missing",
        }

        return scores

    def _latest_row(self, table: str) -> Dict[str, Any]:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                f"SELECT * FROM {table} ORDER BY id DESC LIMIT 1"
            ).fetchone()
        except sqlite3.Error:
            return {}
        finally:
            conn.close()
        if row is None:
            return {}
        return {"id": row[0], "created_at": row[1] if len(row) > 1 else None}

    def _store_report(self, report: Dict[str, Any]) -> None:
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO health_reports (created_at, overall_score, report_json)
                VALUES (?, ?, ?)
                """,
                (self._utc_now(), report["overall_score"], json.dumps(report, sort_keys=True)),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
