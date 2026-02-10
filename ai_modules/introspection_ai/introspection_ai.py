from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List


class IntrospectionAI:
    """
    Deterministic, read-only system introspection.
    Generates human-readable overview without decisions or control.
    """

    def __init__(
        self,
        db_path: Path,
        module_names: Iterable[str],
        modules_by_name: Dict[str, Any] | None = None,
    ) -> None:
        self._db_path = db_path
        self._module_names = sorted(set(module_names))
        self._modules_by_name = modules_by_name or {}
        self._logger = logging.getLogger("open-robot-autonomy.introspection_ai")

    def start(self) -> None:
        self._logger.info("Introspection AI started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        report = {
            "generated_at": self._utc_now(),
            "modules": self._describe_modules(),
            "schema_tables": self._list_tables(),
            "lifecycle_signals": self._latest_signals(),
        }
        self._store_report(report)
        return report

    def _describe_modules(self) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        for name in self._module_names:
            entry = {
                "name": name,
                "enabled": self._module_enabled(name),
                "advisory_only": True,
            }
            if name == "release_manager":
                entry["advisory_only"] = True
                entry["release_mode"] = self._release_mode()
            if name == "ollama_assist":
                entry["available"] = self._ollama_available()
            entries.append(entry)
        return entries

    def _module_enabled(self, name: str) -> bool:
        # Deterministic heuristic: registered implies enabled.
        return True

    def _release_mode(self) -> bool | None:
        rm = self._modules_by_name.get("release_manager")
        if rm is None or not hasattr(rm, "is_release_mode"):
            return None
        try:
            return bool(rm.is_release_mode())
        except Exception:
            return None

    def _ollama_available(self) -> bool | None:
        oa = self._modules_by_name.get("ollama_assist")
        if oa is None or not hasattr(oa, "is_available"):
            return None
        try:
            return bool(oa.is_available())
        except Exception:
            return None

    def _list_tables(self) -> List[str]:
        if not self._db_path.exists():
            return []
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name ASC"
            ).fetchall()
        finally:
            conn.close()
        return [r[0] for r in rows]

    def _latest_signals(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
        try:
            signals = {
                "policy_suggestions": self._latest_row(conn, "policy_suggestions"),
                "governance_reports": self._latest_row(conn, "governance_reports"),
                "compaction_runs": self._latest_row(conn, "compaction_runs"),
            }
        finally:
            conn.close()
        return signals

    def _latest_row(self, conn: sqlite3.Connection, table: str) -> Dict[str, Any]:
        try:
            row = conn.execute(
                f"SELECT * FROM {table} ORDER BY id DESC LIMIT 1"
            ).fetchone()
        except sqlite3.Error:
            return {}
        if row is None:
            return {}
        return {"id": row[0], "created_at": row[1] if len(row) > 1 else None}

    def _store_report(self, report: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO introspection_reports (created_at, report_json)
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
