from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class ControlPlaneConfig:
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 8081
    token: str | None = None


class ControlPlaneAPI:
    """
    Local-only, read-only control plane API with a limited acknowledgement endpoint.
    No actuator control, no ROS commands, no policy enforcement.
    """

    def __init__(self, db_path: Path, config_path: Path | None = None, release_manager=None) -> None:
        self._db_path = db_path
        self._config_path = config_path or Path("control_plane/config.json")
        self._release_manager = release_manager
        self._logger = logging.getLogger("open-robot-autonomy.control_plane")
        self._config = self._load_config()
        self._server: HTTPServer | None = None
        self._thread: Thread | None = None

    def start(self) -> None:
        if not self._config.enabled:
            self._logger.info("Control Plane disabled.")
            return
        self._server = _build_server(self._config, self._db_path, self._release_manager)
        self._thread = Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self._logger.info("Control Plane running on http://%s:%d", self._config.host, self._config.port)

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def report(self) -> Dict[str, Any]:
        return {
            "generated_at": _utc_now(),
            "enabled": self._config.enabled,
            "host": self._config.host,
            "port": self._config.port,
        }

    def _load_config(self) -> ControlPlaneConfig:
        if not self._config_path.exists():
            return ControlPlaneConfig()
        data = json.loads(self._config_path.read_text(encoding="utf-8"))
        return ControlPlaneConfig(
            enabled=bool(data.get("enabled", False)),
            host=str(data.get("host", "127.0.0.1")),
            port=int(data.get("port", 8081)),
            token=str(data.get("token")) if data.get("token") else None,
        )


def _build_server(config: ControlPlaneConfig, db_path: Path, release_manager=None) -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _auth_ok(self) -> bool:
            if not config.token:
                return True
            header = self.headers.get("Authorization", "")
            return header == f"Bearer {config.token}"

        def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_body_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return {}

        def do_GET(self) -> None:
            if not self._auth_ok():
                self._send_json({"error": "unauthorized"}, status=401)
                return
            path = self.path.split("?")[0]
            if path == "/health":
                self._send_json(_latest_json(db_path, "health_reports"))
                return
            if path == "/governance":
                self._send_json(_latest_row_json(db_path, "governance_reports"))
                return
            if path == "/introspection":
                self._send_json(_latest_json(db_path, "introspection_reports"))
                return
            if path == "/documentation":
                self._send_json(_latest_json(db_path, "documentation_reports"))
                return
            if path == "/release":
                self._send_json(_release_status(db_path, release_manager))
                return
            self._send_json({"error": "not_found"}, status=404)

        def do_POST(self) -> None:
            if not self._auth_ok():
                self._send_json({"error": "unauthorized"}, status=401)
                return
            path = self.path.split("?")[0]
            if path != "/acknowledge":
                self._send_json({"error": "not_found"}, status=404)
                return
            data = self._read_body_json()
            action_type = str(data.get("action_type", "")).strip()
            note = data.get("note")
            if not action_type:
                self._send_json({"error": "action_type_required"}, status=400)
                return
            ok = _record_acknowledgement(db_path, action_type, note)
            self._send_json({"acknowledged": ok})

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = HTTPServer((config.host, config.port), Handler)
    return server


def _latest_json(db_path: Path, table: str) -> Dict[str, Any]:
    if not db_path.exists():
        return {}
    conn = sqlite3.connect(db_path)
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


def _latest_row_json(db_path: Path, table: str) -> Dict[str, Any]:
    if not db_path.exists():
        return {}
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            f"SELECT * FROM {table} ORDER BY id DESC LIMIT 1"
        ).fetchone()
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    if row is None:
        return {}
    return {"id": row[0], "created_at": row[1] if len(row) > 1 else None}


def _release_status(db_path: Path, release_manager=None) -> Dict[str, Any]:
    if release_manager is not None and hasattr(release_manager, "report"):
        try:
            return release_manager.report()
        except Exception:
            pass
    if not db_path.exists():
        return {}
    conn = sqlite3.connect(db_path)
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


def _record_acknowledgement(db_path: Path, action_type: str, note: Optional[str]) -> bool:
    if not db_path.exists():
        return False
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO human_acknowledgements (action_type, note, created_at)
            VALUES (?, ?, ?)
            """,
            (action_type, note, _utc_now()),
        )
        conn.commit()
    except sqlite3.Error:
        return False
    finally:
        conn.close()
    return True


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
