from __future__ import annotations

import json
import logging
import socket
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List


DEFAULT_ENDPOINT = ("example.com", 443)


@dataclass(frozen=True)
class SyncResult:
    sent: int
    failed: int
    skipped: int


def push_summary() -> None:
    """
    Stub: summarize local learnings for future cloud sync.
    """
    return None


def pull_updates() -> list[dict]:
    """
    Stub: return updates from cloud when online.
    Raspberry Pi remains authoritative: updates are never applied here.
    """
    return []


def validate_update(_update: dict) -> bool:
    """
    Stub: validate cloud update against safety constraints.
    """
    return False


def sync_coordinator_reports(db_path: Path, endpoint: tuple[str, int] = DEFAULT_ENDPOINT) -> SyncResult:
    """
    Offline-first sync: queue unsent reports and attempt upload when online.
    Cloud never issues commands; local system remains authoritative.
    """
    logger = logging.getLogger("open-robot-autonomy.sync")
    if not db_path.exists():
        logger.warning("Database not found; skipping sync.")
        return SyncResult(sent=0, failed=0, skipped=0)

    if not is_online(endpoint):
        logger.info("Offline mode detected; leaving reports queued.")
        return SyncResult(sent=0, failed=0, skipped=0)

    conn = sqlite3.connect(db_path)
    try:
        pending = _load_pending_reports(conn, limit=50)
        if not pending:
            return SyncResult(sent=0, failed=0, skipped=0)
        sent = 0
        failed = 0
        for report in pending:
            if _send_to_cloud_placeholder(report, endpoint):
                _mark_synced(conn, report["id"])
                sent += 1
            else:
                failed += 1
        conn.commit()
        return SyncResult(sent=sent, failed=failed, skipped=0)
    finally:
        conn.close()


def is_online(endpoint: tuple[str, int]) -> bool:
    try:
        with socket.create_connection(endpoint, timeout=1.5):
            return True
    except OSError:
        return False


def _load_pending_reports(conn: sqlite3.Connection, limit: int) -> List[Dict]:
    rows = conn.execute(
        """
        SELECT id, summary, report_json, created_at
        FROM coordinator_reports
        WHERE sync_status = 'pending'
        ORDER BY id ASC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "id": row[0],
            "summary": row[1],
            "report_json": row[2],
            "created_at": row[3],
        }
        for row in rows
    ]


def _send_to_cloud_placeholder(report: Dict, endpoint: tuple[str, int]) -> bool:
    """
    Placeholder for future HTTPS upload. Deterministic success path only.
    """
    _ = endpoint
    try:
        json.loads(report["report_json"])
    except json.JSONDecodeError:
        return False
    return True


def _mark_synced(conn: sqlite3.Connection, report_id: int) -> None:
    conn.execute(
        """
        UPDATE coordinator_reports
        SET sync_status = ?, synced_at = ?
        WHERE id = ?
        """,
        ("synced", _utc_now(), report_id),
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
