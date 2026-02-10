from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


class SafetySnapshot:
    """
    Formal, deterministic safety snapshot generator.
    No enforcement or behavior changes.
    """

    def __init__(self, db_path: Path, export_dir: Path | None = None) -> None:
        self._db_path = db_path
        self._export_dir = export_dir or Path("audit/snapshots")
        self._logger = logging.getLogger("open-robot-autonomy.safety_snapshot")

    def start(self) -> None:
        self._logger.info("Safety Snapshot module started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        """
        Report latest snapshot reference if available.
        Does not generate a new snapshot.
        """
        snapshot = self._load_latest_snapshot()
        if not snapshot:
            return {
                "generated_at": self._utc_now(),
                "status": "no_snapshot",
                "snapshot_id": None,
            }
        return {
            "generated_at": self._utc_now(),
            "status": "ok",
            "snapshot_id": snapshot["snapshot_id"],
            "created_at": snapshot["created_at"],
        }

    def generate(self) -> Dict[str, Any]:
        """
        Create and persist a new safety snapshot.
        """
        if not self._db_path.exists():
            raise FileNotFoundError("Database not found for safety snapshot.")

        state = self._collect_state()
        state_hash = _hash_json(state)
        snapshot_id = _hash_text(f"{state_hash}|{self._utc_now()}")

        audit_status = self._audit_status(state)
        unresolved_risks = self._unresolved_risks(state)
        summary = self._build_summary(state, audit_status, unresolved_risks)

        snapshot = {
            "snapshot_id": snapshot_id,
            "timestamp": self._utc_now(),
            "system_state_hash": state_hash,
            "risk_summary": unresolved_risks,
            "audit_status": audit_status,
            "notes": ["advisory_only", "no_enforcement"],
        }

        self._store_snapshot(snapshot_id, state_hash, summary, unresolved_risks, audit_status)
        self._export_snapshot(snapshot_id, snapshot, state)
        return snapshot

    def _collect_state(self) -> Dict[str, Any]:
        conn = sqlite3.connect(self._db_path)
        try:
            hardware = _fetch_one(
                conn,
                """
                SELECT robot_type, motor_count, motor_type, motor_driver,
                       battery_voltage, battery_current, sensors_present,
                       emergency_stop_available, offline_capable, created_at
                FROM hardware_profile
                ORDER BY id DESC
                LIMIT 1
                """,
            )
            safety = _fetch_one(
                conn,
                """
                SELECT max_joint_velocity, max_joint_effort, max_temperature_c, max_voltage_v, created_at
                FROM safety_limits
                ORDER BY id DESC
                LIMIT 1
                """,
            )
            coordinator = _fetch_one(
                conn,
                """
                SELECT report_json
                FROM coordinator_reports
                ORDER BY id DESC
                LIMIT 1
                """,
            )
            policy = _fetch_many(
                conn,
                """
                SELECT policy_name, description, rationale, confidence
                FROM policy_suggestions
                ORDER BY id DESC
                LIMIT 20
                """,
            )
            navigation = _fetch_many(
                conn,
                """
                SELECT advisory_json, confidence
                FROM navigation_advisories
                ORDER BY id DESC
                LIMIT 20
                """,
            )
            learning = _fetch_many(
                conn,
                """
                SELECT insight_type, summary, confidence
                FROM learning_insights
                ORDER BY id DESC
                LIMIT 20
                """,
            )
            distillation = _fetch_many(
                conn,
                """
                SELECT accepted, rejected, source_version
                FROM distillation_reports
                ORDER BY id DESC
                LIMIT 10
                """,
            )
            federation = _fetch_many(
                conn,
                """
                SELECT accepted, rejected, peer_count
                FROM federation_reports
                ORDER BY id DESC
                LIMIT 10
                """,
            )
            audit = _fetch_many(
                conn,
                """
                SELECT approval_id, source, decision, note, created_at
                FROM human_audit_log
                ORDER BY id DESC
                LIMIT 100
                """,
            )
        finally:
            conn.close()

        return {
            "hardware_profile": _row_to_hardware(hardware),
            "safety_limits": _row_to_safety(safety),
            "coordinator_report": json.loads(coordinator[0]) if coordinator else {},
            "policy_suggestions": _rows_to_policy(policy),
            "navigation_advisories": _rows_to_navigation(navigation),
            "learning_insights": _rows_to_learning(learning),
            "distillation_reports": _rows_to_distillation(distillation),
            "federation_reports": _rows_to_federation(federation),
            "human_audit_log": _rows_to_audit(audit),
        }

    def _audit_status(self, state: Dict[str, Any]) -> Dict[str, Any]:
        decisions = state.get("human_audit_log", [])
        counts = {"approve": 0, "reject": 0, "defer": 0}
        for item in decisions:
            decision = item.get("decision")
            if decision in counts:
                counts[decision] += 1
        return counts

    def _unresolved_risks(self, state: Dict[str, Any]) -> List[str]:
        risks = []
        if not state.get("policy_suggestions"):
            risks.append("no_policy_suggestions")
        if not state.get("navigation_advisories"):
            risks.append("no_navigation_advisories")
        if not state.get("learning_insights"):
            risks.append("no_learning_insights")
        return risks

    def _build_summary(
        self, state: Dict[str, Any], audit_status: Dict[str, Any], unresolved_risks: List[str]
    ) -> str:
        layers_present = [
            name
            for name, data in [
                ("policy", state.get("policy_suggestions")),
                ("navigation", state.get("navigation_advisories")),
                ("learning", state.get("learning_insights")),
                ("distillation", state.get("distillation_reports")),
                ("federation", state.get("federation_reports")),
            ]
            if data
        ]
        return (
            f"Snapshot with layers: {', '.join(layers_present) or 'none'}. "
            f"Audit decisions: approve={audit_status['approve']}, "
            f"reject={audit_status['reject']}, defer={audit_status['defer']}. "
            f"Unresolved risks: {', '.join(unresolved_risks) or 'none'}."
        )

    def _store_snapshot(
        self,
        snapshot_id: str,
        state_hash: str,
        summary: str,
        unresolved_risks: List[str],
        audit_status: Dict[str, Any],
    ) -> None:
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO safety_snapshots
                    (snapshot_id, created_at, state_hash, summary, unresolved_risks, audit_status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    self._utc_now(),
                    state_hash,
                    summary,
                    json.dumps(unresolved_risks, sort_keys=True),
                    json.dumps(audit_status, sort_keys=True),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def _export_snapshot(self, snapshot_id: str, snapshot: Dict[str, Any], state: Dict[str, Any]) -> None:
        self._export_dir.mkdir(parents=True, exist_ok=True)
        payload = {"snapshot": snapshot, "state": state}
        (self._export_dir / f"{snapshot_id}.json").write_text(
            json.dumps(payload, sort_keys=True, indent=2),
            encoding="utf-8",
        )

    def _load_latest_snapshot(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT snapshot_id, created_at
                FROM safety_snapshots
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return {}
        return {"snapshot_id": row[0], "created_at": row[1]}

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fetch_one(conn: sqlite3.Connection, query: str) -> Tuple | None:
    return conn.execute(query).fetchone()


def _fetch_many(conn: sqlite3.Connection, query: str) -> List[Tuple]:
    return conn.execute(query).fetchall()


def _row_to_hardware(row: Tuple | None) -> Dict[str, Any]:
    if not row:
        return {}
    return {
        "robot_type": row[0],
        "motor_count": row[1],
        "motor_type": row[2],
        "motor_driver": row[3],
        "battery_voltage": row[4],
        "battery_current": row[5],
        "sensors_present": row[6],
        "emergency_stop_available": bool(row[7]),
        "offline_capable": bool(row[8]),
        "created_at": row[9],
    }


def _row_to_safety(row: Tuple | None) -> Dict[str, Any]:
    if not row:
        return {}
    return {
        "max_joint_velocity": row[0],
        "max_joint_effort": row[1],
        "max_temperature_c": row[2],
        "max_voltage_v": row[3],
        "created_at": row[4],
    }


def _rows_to_policy(rows: List[Tuple]) -> List[Dict[str, Any]]:
    return [
        {"policy_name": r[0], "description": r[1], "rationale": r[2], "confidence": r[3]}
        for r in rows
    ]


def _rows_to_navigation(rows: List[Tuple]) -> List[Dict[str, Any]]:
    out = []
    for r in rows:
        try:
            advisory = json.loads(r[0])
        except json.JSONDecodeError:
            advisory = {}
        out.append({"advisory": advisory, "confidence": r[1]})
    return out


def _rows_to_learning(rows: List[Tuple]) -> List[Dict[str, Any]]:
    return [{"insight_type": r[0], "summary": r[1], "confidence": r[2]} for r in rows]


def _rows_to_distillation(rows: List[Tuple]) -> List[Dict[str, Any]]:
    return [{"accepted": r[0], "rejected": r[1], "source_version": r[2]} for r in rows]


def _rows_to_federation(rows: List[Tuple]) -> List[Dict[str, Any]]:
    return [{"accepted": r[0], "rejected": r[1], "peer_count": r[2]} for r in rows]


def _rows_to_audit(rows: List[Tuple]) -> List[Dict[str, Any]]:
    return [
        {
            "approval_id": r[0],
            "source": r[1],
            "decision": r[2],
            "note": r[3],
            "created_at": r[4],
        }
        for r in rows
    ]


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _hash_json(data: Dict[str, Any]) -> str:
    return _hash_text(json.dumps(data, sort_keys=True))
