from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


DECISIONS = {"approve", "reject", "defer"}


class HumanGate:
    """
    Human approval and audit gate. Collects advisory outputs, presents them
    as structured data, and records decisions without enforcing anything.
    """

    def __init__(self, db_path: Path, decisions_path: Path | None = None) -> None:
        self._db_path = db_path
        self._decisions_path = decisions_path or Path("audit/decisions.json")
        self._logger = logging.getLogger("open-robot-autonomy.human_gate")

    def start(self) -> None:
        self._logger.info("Human Gate started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        if not self._db_path.exists():
            return {
                "generated_at": self._utc_now(),
                "status": "no_database",
                "items": [],
            }

        self._ingest_decisions()
        items = self._collect_pending_items()
        if not items:
            return {
                "generated_at": self._utc_now(),
                "status": "no_items",
                "items": [],
            }

        return {
            "generated_at": self._utc_now(),
            "status": "pending_review",
            "items": items,
            "summary": {
                "total": len(items),
                "by_source": _count_by_source(items),
            },
        }

    def _collect_pending_items(self) -> List[Dict[str, Any]]:
        decisions = self._load_existing_decisions()
        policy_items = self._load_policy_suggestions()
        distill_items = self._load_distillation_reports()
        federated_items = self._load_federation_reports()

        items = []
        for source, payloads in [
            ("policy", policy_items),
            ("cloud", distill_items),
            ("federation", federated_items),
        ]:
            for payload in payloads:
                approval_id = _stable_id(source, payload)
                if approval_id in decisions:
                    continue
                items.append(
                    {
                        "approval_id": approval_id,
                        "source": source,
                        "risk_level": _risk_level(source, payload),
                        "explanation": _explain(source, payload),
                    }
                )
        return items

    def _load_existing_decisions(self) -> set[str]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT approval_id
                FROM human_audit_log
                """
            ).fetchall()
        finally:
            conn.close()
        return {r[0] for r in rows}

    def _load_policy_suggestions(self) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT policy_name, description, rationale, confidence, based_on_insights
                FROM policy_suggestions
                ORDER BY id DESC
                LIMIT 50
                """
            ).fetchall()
        finally:
            conn.close()
        return [
            {
                "policy_name": r[0],
                "description": r[1],
                "rationale": r[2],
                "confidence": float(r[3]),
                "based_on_insights": r[4],
            }
            for r in rows
        ]

    def _load_distillation_reports(self) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT accepted, rejected, rationale, source_version
                FROM distillation_reports
                ORDER BY id DESC
                LIMIT 20
                """
            ).fetchall()
        finally:
            conn.close()
        return [
            {
                "accepted": r[0],
                "rejected": r[1],
                "rationale": r[2],
                "source_version": r[3],
            }
            for r in rows
        ]

    def _load_federation_reports(self) -> List[Dict[str, Any]]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT accepted, rejected, rationale, peer_count
                FROM federation_reports
                ORDER BY id DESC
                LIMIT 20
                """
            ).fetchall()
        finally:
            conn.close()
        return [
            {
                "accepted": r[0],
                "rejected": r[1],
                "rationale": r[2],
                "peer_count": int(r[3]),
            }
            for r in rows
        ]

    def _ingest_decisions(self) -> None:
        if not self._decisions_path.exists():
            return
        try:
            data = json.loads(self._decisions_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            self._logger.error("Decision file invalid: %s", exc)
            return
        if not isinstance(data, list):
            self._logger.error("Decision file must be a list.")
            return

        existing = self._load_existing_decisions()
        conn = sqlite3.connect(self._db_path)
        try:
            for item in data:
                approval_id = str(item.get("approval_id", ""))
                decision = str(item.get("decision", "")).lower()
                note = item.get("note")
                source = str(item.get("source", "unknown"))
                if not approval_id or decision not in DECISIONS:
                    continue
                if approval_id in existing:
                    continue
                conn.execute(
                    """
                    INSERT INTO human_audit_log (approval_id, source, decision, note, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (approval_id, source, decision, note, self._utc_now()),
                )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stable_id(source: str, payload: Dict[str, Any]) -> str:
    raw = json.dumps({"source": source, "payload": payload}, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _risk_level(source: str, payload: Dict[str, Any]) -> str:
    if source == "policy" and float(payload.get("confidence", 0.0)) >= 0.7:
        return "medium"
    if source in {"cloud", "federation"}:
        return "low"
    return "low"


def _explain(source: str, payload: Dict[str, Any]) -> str:
    if source == "policy":
        return f"Policy suggestion: {payload.get('policy_name')} | {payload.get('description')}"
    if source == "cloud":
        return "Cloud distillation report (advisory only)."
    if source == "federation":
        return "Federated peer advisory report (advisory only)."
    return "Advisory item."


def _count_by_source(items: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for item in items:
        src = item.get("source", "unknown")
        counts[src] = counts.get(src, 0) + 1
    return counts
