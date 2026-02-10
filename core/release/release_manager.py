from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


@dataclass(frozen=True)
class ReleaseConfig:
    release_id: str
    version: str
    enabled: bool
    approved_snapshot_id: str | None
    notes: str | None


class ReleaseManager:
    """
    Release mode manager: validates release config and exposes a stable, immutable
    release context. No runtime toggling.
    """

    def __init__(self, db_path: Path, config_path: Path | None = None) -> None:
        self._db_path = db_path
        self._config_path = config_path or Path("release/release_config.json")
        self._logger = logging.getLogger("open-robot-autonomy.release_manager")
        self._config: ReleaseConfig | None = None

    def start(self) -> None:
        if not self._config_path.exists():
            self._logger.info("Release config not found; release mode disabled.")
            self._config = ReleaseConfig(
                release_id="none",
                version="none",
                enabled=False,
                approved_snapshot_id=None,
                notes=None,
            )
            return
        self._config = self._load_and_validate()
        if self._config.enabled:
            self._verify_snapshot(self._config.approved_snapshot_id)
        self._persist_status(self._config)
        self._logger.info("Release mode enabled: %s", self._config.enabled)

    def is_release_mode(self) -> bool:
        return bool(self._config and self._config.enabled)

    def report(self) -> Dict[str, Any]:
        if self._config is None:
            return {"generated_at": self._utc_now(), "status": "not_initialized"}
        return {
            "generated_at": self._utc_now(),
            "release_id": self._config.release_id,
            "version": self._config.version,
            "active_snapshot": self._config.approved_snapshot_id,
            "enabled": self._config.enabled,
            "notes": self._config.notes,
        }

    def _load_and_validate(self) -> ReleaseConfig:
        data = json.loads(self._config_path.read_text(encoding="utf-8"))
        required = {"release_id", "version", "enabled"}
        if not required.issubset(data.keys()):
            raise ValueError("Release config missing required fields.")
        enabled = bool(data.get("enabled"))
        approved_snapshot_id = data.get("approved_snapshot_id")
        if enabled and not approved_snapshot_id:
            raise ValueError("Release config enabled but approved_snapshot_id missing.")
        return ReleaseConfig(
            release_id=str(data["release_id"]),
            version=str(data["version"]),
            enabled=enabled,
            approved_snapshot_id=str(approved_snapshot_id) if approved_snapshot_id else None,
            notes=str(data.get("notes")) if data.get("notes") is not None else None,
        )

    def _verify_snapshot(self, snapshot_id: str | None) -> None:
        if not snapshot_id:
            raise ValueError("approved_snapshot_id is required in release mode.")
        if not self._db_path.exists():
            raise FileNotFoundError("Database not found for release snapshot verification.")
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT snapshot_id
                FROM safety_snapshots
                WHERE snapshot_id = ?
                LIMIT 1
                """,
                (snapshot_id,),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise ValueError("Approved snapshot not found in database.")

    def _persist_status(self, config: ReleaseConfig) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO release_status (release_id, version, snapshot_id, enabled, activated_at, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    config.release_id,
                    config.version,
                    config.approved_snapshot_id,
                    1 if config.enabled else 0,
                    self._utc_now(),
                    config.notes,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
