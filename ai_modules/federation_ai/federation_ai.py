from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


class FederationAI:
    """
    Advisory-only federated knowledge ingestion.
    No networking; file-based peer summaries only.
    """

    def __init__(self, db_path: Path, peers_dir: Path | None = None, release_manager=None) -> None:
        self._db_path = db_path
        self._peers_dir = peers_dir or Path("federation/peer_robots")
        self._logger = logging.getLogger("open-robot-autonomy.federation_ai")
        self._release_manager = release_manager

    def start(self) -> None:
        self._logger.info("Federation AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict:
        if self._is_release_mode():
            return {
                "generated_at": self._utc_now(),
                "status": "disabled_release_mode",
                "advisory_only": True,
                "accepted_peer_insights": [],
                "rejected_peer_insights": [],
                "confidence_deltas": [],
                "notes": ["release_mode_active"],
            }
        if not self._peers_dir.exists():
            return {
                "generated_at": self._utc_now(),
                "status": "no_peer_data",
                "advisory_only": True,
                "accepted_peer_insights": [],
                "rejected_peer_insights": [],
                "confidence_deltas": [],
                "notes": ["no_peer_files"],
            }

        peers = list(self._peers_dir.glob("*.json"))
        if not peers:
            return {
                "generated_at": self._utc_now(),
                "status": "no_peer_data",
                "advisory_only": True,
                "accepted_peer_insights": [],
                "rejected_peer_insights": [],
                "confidence_deltas": [],
                "notes": ["no_peer_files"],
            }

        local_context = self._load_local_context()
        accepted, rejected, deltas, notes = self._compare_peers(peers, local_context)

        report = {
            "generated_at": self._utc_now(),
            "status": "ok",
            "advisory_only": True,
            "accepted_peer_insights": accepted,
            "rejected_peer_insights": rejected,
            "confidence_deltas": deltas,
            "notes": notes,
            "peer_count": len(peers),
        }
        self._store_report(report)
        return report

    def _load_local_context(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {"insights_text": "", "hardware": {}}

        conn = sqlite3.connect(self._db_path)
        try:
            insights_rows = conn.execute(
                """
                SELECT summary
                FROM learning_insights
                ORDER BY id DESC
                LIMIT 100
                """
            ).fetchall()
            hardware_row = conn.execute(
                """
                SELECT robot_type, motor_count, motor_type, motor_driver,
                       battery_voltage, battery_current, sensors_present,
                       emergency_stop_available, offline_capable, created_at
                FROM hardware_profile
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()

        insights_text = " | ".join([r[0] for r in insights_rows]) if insights_rows else ""
        hardware = {}
        if hardware_row:
            hardware = {
                "robot_type": hardware_row[0],
                "motor_count": hardware_row[1],
                "motor_type": hardware_row[2],
                "motor_driver": hardware_row[3],
                "battery_voltage": hardware_row[4],
                "battery_current": hardware_row[5],
                "sensors_present": hardware_row[6],
                "emergency_stop_available": bool(hardware_row[7]),
                "offline_capable": bool(hardware_row[8]),
                "created_at": hardware_row[9],
            }
        return {"insights_text": insights_text, "hardware": hardware}

    def _compare_peers(
        self, peers: List[Path], local_context: Dict[str, Any]
    ) -> tuple[List[Dict], List[Dict], List[Dict], List[str]]:
        accepted: List[Dict] = []
        rejected: List[Dict] = []
        deltas: List[Dict] = []
        notes: List[str] = ["peer_insights_low_priority"]

        for path in peers:
            try:
                peer = self._load_peer_file(path)
            except (ValueError, json.JSONDecodeError) as exc:
                rejected.append({"peer_file": path.name, "reason": str(exc)})
                continue

            for insight in peer["insights"]:
                summary = str(insight.get("summary", ""))
                if not summary:
                    rejected.append(
                        {"peer_file": path.name, "summary": summary, "reason": "missing_summary"}
                    )
                    continue

                if summary in local_context["insights_text"]:
                    accepted.append(
                        {"peer_file": path.name, "summary": summary, "reason": "reinforced_local"}
                    )
                    deltas.append(
                        {
                            "summary": summary,
                            "peer_weight": 0.1,
                            "local_weight": 0.9,
                        }
                    )
                else:
                    accepted.append(
                        {"peer_file": path.name, "summary": summary, "reason": "new_but_safe"}
                    )
                    deltas.append(
                        {
                            "summary": summary,
                            "peer_weight": 0.1,
                            "local_weight": 0.9,
                        }
                    )

        return accepted, rejected, deltas, notes

    def _load_peer_file(self, path: Path) -> Dict[str, Any]:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") is None or data.get("insights") is None:
            raise ValueError("Peer advisory missing required fields.")
        if not isinstance(data["insights"], list):
            raise ValueError("Peer insights must be a list.")
        return data

    def _store_report(self, report: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO federation_reports (accepted, rejected, rationale, peer_count, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    json.dumps(report["accepted_peer_insights"], sort_keys=True),
                    json.dumps(report["rejected_peer_insights"], sort_keys=True),
                    json.dumps(
                        {
                            "confidence_deltas": report["confidence_deltas"],
                            "notes": report["notes"],
                        },
                        sort_keys=True,
                    ),
                    int(report["peer_count"]),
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
