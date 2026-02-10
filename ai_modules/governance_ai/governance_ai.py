from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


class GovernanceAI:
    """
    Advisory-only lifecycle governance based on local state and optional fleet metadata.
    No control, no networking, no enforcement.
    """

    def __init__(self, db_path: Path, fleet_path: Path | None = None) -> None:
        self._db_path = db_path
        self._fleet_path = fleet_path or Path("governance/fleet_state.json")
        self._logger = logging.getLogger("open-robot-autonomy.governance_ai")

    def start(self) -> None:
        self._logger.info("Governance AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        if not self._fleet_path.exists():
            return {
                "generated_at": self._utc_now(),
                "status": "no_fleet_data",
                "fleet_position": "unknown",
                "governance_flags": [],
                "suggested_actions": [],
                "notes": ["fleet_file_missing"],
            }

        try:
            fleet = self._load_fleet()
        except (ValueError, json.JSONDecodeError) as exc:
            self._logger.error("Fleet data invalid: %s", exc)
            return {
                "generated_at": self._utc_now(),
                "status": "invalid_fleet_data",
                "fleet_position": "unknown",
                "governance_flags": [],
                "suggested_actions": [],
                "notes": ["fleet_file_invalid"],
            }

        local = self._load_local_state()
        position, flags, actions, notes = self._compare(local, fleet)

        report = {
            "generated_at": self._utc_now(),
            "status": "ok",
            "fleet_position": position,
            "governance_flags": flags,
            "suggested_actions": actions,
            "notes": notes,
            "peer_count": len(fleet.get("peers", [])),
        }
        self._store_report(report)
        return report

    def _load_fleet(self) -> Dict[str, Any]:
        data = json.loads(self._fleet_path.read_text(encoding="utf-8"))
        if data.get("version") is None or data.get("peers") is None:
            raise ValueError("Fleet file missing required fields.")
        if not isinstance(data["peers"], list):
            raise ValueError("Fleet peers must be a list.")
        return data

    def _load_local_state(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
        try:
            release = conn.execute(
                """
                SELECT version, enabled, snapshot_id
                FROM release_status
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
            snapshot = conn.execute(
                """
                SELECT snapshot_id, created_at
                FROM safety_snapshots
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
            regression = conn.execute(
                """
                SELECT regression_detected, severity
                FROM regression_reports
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
            audit = conn.execute(
                """
                SELECT COUNT(1)
                FROM human_audit_log
                """
            ).fetchone()
        finally:
            conn.close()
        return {
            "release_version": release[0] if release else None,
            "release_enabled": bool(release[1]) if release else False,
            "release_snapshot": release[2] if release else None,
            "last_snapshot_id": snapshot[0] if snapshot else None,
            "last_snapshot_at": snapshot[1] if snapshot else None,
            "regression_detected": bool(regression[0]) if regression else False,
            "regression_severity": regression[1] if regression else "none",
            "audit_count": int(audit[0]) if audit else 0,
        }

    def _compare(
        self, local: Dict[str, Any], fleet: Dict[str, Any]
    ) -> tuple[str, List[str], List[str], List[str]]:
        flags: List[str] = []
        actions: List[str] = []
        notes: List[str] = ["advisory_only"]

        peers = fleet.get("peers", [])
        versions = [p.get("release_version") for p in peers if p.get("release_version")]
        regression_flags = [p.get("regression_flag") for p in peers if "regression_flag" in p]

        position = "normal"
        if local.get("release_version") and versions:
            if local["release_version"] not in versions:
                flags.append("stale_release")
                actions.append("review_release_version_alignment")
                position = "lagging"

        if local.get("regression_detected"):
            flags.append("local_regression_detected")
            actions.append("review_regression_report")
            position = "outlier"

        if regression_flags and all(regression_flags) is False and local.get("regression_detected"):
            flags.append("fleet_stable_local_regression")

        if local.get("audit_count", 0) == 0:
            flags.append("no_audit_activity")
            actions.append("perform_human_audit_review")

        if not local.get("last_snapshot_id"):
            flags.append("missing_safety_snapshot")
            actions.append("generate_safety_snapshot")
            position = "lagging"

        return position, flags, actions, notes

    def _store_report(self, report: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO governance_reports (created_at, fleet_position, flags, rationale, peer_count)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    self._utc_now(),
                    report["fleet_position"],
                    json.dumps(report["governance_flags"], sort_keys=True),
                    json.dumps(
                        {"actions": report["suggested_actions"], "notes": report["notes"]},
                        sort_keys=True,
                    ),
                    int(report.get("peer_count", 0)),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
