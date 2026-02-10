from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict


def init_db(db_path: Path, schema_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    schema = schema_path.read_text(encoding="utf-8")
    conn.executescript(schema)
    conn.commit()
    return conn


def store_result(
    conn: sqlite3.Connection,
    urdf_path: str,
    hardware_profile_json: str,
    coordinator_reports_json: str,
    analysis_json: str,
) -> None:
    conn.execute(
        """
        INSERT INTO simulation_results (
            urdf_path, hardware_profile_json, coordinator_reports_json, analysis_json, created_at
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (urdf_path, hardware_profile_json, coordinator_reports_json, analysis_json, _utc_now()),
    )
    conn.commit()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
