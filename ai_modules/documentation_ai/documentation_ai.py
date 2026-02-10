from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


class DocumentationAI:
    """
    Advisory-only documentation assembler.
    Builds deterministic, human-readable system documentation.
    """

    def __init__(self, db_path: Path, ollama_assist: Any | None = None) -> None:
        self._db_path = db_path
        self._ollama_assist = ollama_assist
        self._logger = logging.getLogger("open-robot-autonomy.documentation_ai")

    def start(self) -> None:
        self._logger.info("Documentation AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {"generated_at": self._utc_now(), "status": "no_database"}

        introspection = self._latest_json("introspection_reports")
        health = self._latest_json("health_reports")
        governance = self._latest_governance()
        acknowledgements = self._latest_acknowledgements(limit=10)
        release_status = self._latest_release_status()

        sections = {
            "system_overview": self._system_overview(introspection),
            "registered_modules": self._registered_modules(introspection),
            "release_mode": self._release_section(release_status),
            "health_summary": self._health_section(health),
            "governance_highlights": self._governance_section(governance),
            "human_acknowledgements": self._ack_section(acknowledgements),
            "limitations": self._limitations(),
        }

        narrative = None
        if self._ollama_assist is not None and self._ollama_assist.is_available():
            narrative = self._ollama_narrative(sections)

        report = {
            "generated_at": self._utc_now(),
            "sections": sections,
            "optional_narrative": narrative,
            "optional_narrative_note": (
                "Ollama narrative is optional and not required for system operation."
                if narrative
                else None
            ),
        }
        self._store_report(report)
        return report

    def _system_overview(self, introspection: Dict[str, Any]) -> str:
        modules = introspection.get("modules", [])
        return f"System overview: {len(modules)} modules registered." if modules else "System overview: limited data."

    def _registered_modules(self, introspection: Dict[str, Any]) -> list[str]:
        modules = introspection.get("modules", [])
        names = [m.get("name") for m in modules if "name" in m]
        return sorted([n for n in names if n])

    def _release_section(self, release: Dict[str, Any]) -> str:
        if not release:
            return "Release mode: unknown."
        enabled = release.get("enabled")
        version = release.get("version")
        snapshot = release.get("snapshot_id")
        return f"Release mode: {enabled} | version={version} | snapshot={snapshot}"

    def _health_section(self, health: Dict[str, Any]) -> str:
        if not health:
            return "Health score: unavailable."
        return f"Health score: {health.get('overall_score')} / 100"

    def _governance_section(self, governance: Dict[str, Any]) -> str:
        if not governance:
            return "Governance: no recent reports."
        return f"Governance position: {governance.get('fleet_position')}"

    def _ack_section(self, acknowledgements: list[Dict[str, Any]]) -> str:
        if not acknowledgements:
            return "No recent acknowledgements."
        return f"Recent acknowledgements: {len(acknowledgements)}"

    def _limitations(self) -> list[str]:
        return [
            "Advisory-only system; no motor control.",
            "Offline-first operation; no required network dependencies.",
            "Explanations are optional and never authoritative.",
        ]

    def _ollama_narrative(self, sections: Dict[str, Any]) -> str | None:
        prompt = (
            "Provide a concise, human-readable summary of the following sections:\n"
            f"{json.dumps(sections, sort_keys=True)}"
        )
        text = self._ollama_assist.generate_explanation(prompt)
        return text if text else None

    def _latest_json(self, table: str) -> Dict[str, Any]:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                f"SELECT report_json FROM {table} ORDER BY id DESC LIMIT 1"
            ).fetchone()
        except sqlite3.Error:
            return {}
        finally:
            conn.close()
        if row is None or not row[0]:
            return {}
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return {}

    def _latest_acknowledgements(self, limit: int) -> list[Dict[str, Any]]:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                """
                SELECT action_type, note, created_at
                FROM human_acknowledgements
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        except sqlite3.Error:
            return []
        finally:
            conn.close()
        return [{"action_type": r[0], "note": r[1], "created_at": r[2]} for r in rows]

    def _latest_release_status(self) -> Dict[str, Any]:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT release_id, version, snapshot_id, enabled, activated_at, notes
                FROM release_status
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        except sqlite3.Error:
            return {}
        finally:
            conn.close()
        if row is None:
            return {}
        return {
            "release_id": row[0],
            "version": row[1],
            "snapshot_id": row[2],
            "enabled": bool(row[3]),
            "activated_at": row[4],
            "notes": row[5],
        }

    def _latest_governance(self) -> Dict[str, Any]:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT created_at, fleet_position, flags, rationale, peer_count
                FROM governance_reports
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        except sqlite3.Error:
            return {}
        finally:
            conn.close()
        if row is None:
            return {}
        return {
            "created_at": row[0],
            "fleet_position": row[1],
            "flags": row[2],
            "rationale": row[3],
            "peer_count": row[4],
        }

    def _store_report(self, report: Dict[str, Any]) -> None:
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO documentation_reports (created_at, report_json)
                VALUES (?, ?)
                """,
                (self._utc_now(), json.dumps(report, sort_keys=True)),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
