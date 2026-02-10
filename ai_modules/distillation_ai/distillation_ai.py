from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


class DistillationAI:
    """
    Advisory-only cloud knowledge distillation.
    Cloud informs, never commands. Local remains authoritative.
    """

    def __init__(self, db_path: Path, cloud_path: Path | None = None, release_manager=None) -> None:
        self._db_path = db_path
        self._cloud_path = cloud_path or Path("cloud/distilled_knowledge.json")
        self._logger = logging.getLogger("open-robot-autonomy.distillation_ai")
        self._release_manager = release_manager

    def start(self) -> None:
        self._logger.info("Distillation AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        if self._is_release_mode():
            return {
                "generated_at": self._utc_now(),
                "status": "disabled_release_mode",
                "advisory_only": True,
                "accepted_insights": [],
                "rejected_insights": [],
                "confidence_adjustments": [],
                "notes": ["release_mode_active"],
            }
        if not self._cloud_path.exists():
            return {
                "generated_at": self._utc_now(),
                "status": "no_cloud_data",
                "advisory_only": True,
                "accepted_insights": [],
                "rejected_insights": [],
                "confidence_adjustments": [],
                "notes": ["no_distilled_knowledge_file"],
            }

        try:
            cloud = self._load_cloud_knowledge()
        except (ValueError, json.JSONDecodeError) as exc:
            self._logger.error("Distilled knowledge invalid: %s", exc)
            return {
                "generated_at": self._utc_now(),
                "status": "invalid_cloud_data",
                "advisory_only": True,
                "accepted_insights": [],
                "rejected_insights": [],
                "confidence_adjustments": [],
                "notes": ["invalid_distilled_knowledge"],
            }

        local_insights = self._load_local_insights()
        accepted, rejected, adjustments, notes = self._compare(cloud, local_insights)

        report = {
            "generated_at": self._utc_now(),
            "status": "ok",
            "advisory_only": True,
            "source_version": cloud.get("version", "unknown"),
            "accepted_insights": accepted,
            "rejected_insights": rejected,
            "confidence_adjustments": adjustments,
            "notes": notes,
        }
        self._store_report(report)
        return report

    def _load_cloud_knowledge(self) -> Dict[str, Any]:
        data = json.loads(self._cloud_path.read_text(encoding="utf-8"))
        if data.get("version") is None or data.get("insights") is None:
            raise ValueError("Distilled knowledge missing required fields.")
        if not isinstance(data["insights"], list):
            raise ValueError("Distilled knowledge insights must be a list.")
        return data

    def _load_local_insights(self) -> List[Dict[str, Any]]:
        if not self._db_path.exists():
            return []
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT insight_type, summary, confidence
                FROM learning_insights
                ORDER BY id DESC
                LIMIT 100
                """
            ).fetchall()
        finally:
            conn.close()
        return [
            {"insight_type": r[0], "summary": r[1], "confidence": float(r[2])} for r in rows
        ]

    def _compare(
        self, cloud: Dict[str, Any], local_insights: List[Dict[str, Any]]
    ) -> tuple[list[Dict[str, Any]], list[Dict[str, Any]], list[Dict[str, Any]], list[str]]:
        accepted: List[Dict[str, Any]] = []
        rejected: List[Dict[str, Any]] = []
        adjustments: List[Dict[str, Any]] = []
        notes: List[str] = []

        local_text = " | ".join([i["summary"] for i in local_insights])
        for insight in cloud["insights"]:
            summary = str(insight.get("summary", ""))
            if not summary:
                rejected.append({"summary": summary, "reason": "missing_summary"})
                continue
            if summary in local_text:
                accepted.append({"summary": summary, "reason": "reinforced_by_local"})
                adjustments.append(
                    {"summary": summary, "cloud_weight": 0.3, "local_weight": 0.7}
                )
            else:
                rejected.append({"summary": summary, "reason": "no_local_support"})

        notes.append("cloud_insights_low_priority")
        return accepted, rejected, adjustments, notes

    def _store_report(self, report: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO distillation_reports (accepted, rejected, rationale, source_version, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    json.dumps(report["accepted_insights"], sort_keys=True),
                    json.dumps(report["rejected_insights"], sort_keys=True),
                    json.dumps(
                        {
                            "confidence_adjustments": report["confidence_adjustments"],
                            "notes": report["notes"],
                        },
                        sort_keys=True,
                    ),
                    report.get("source_version", "unknown"),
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
