from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread


SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class FleetSyncConfig:
    enabled: bool = False
    robot_id: str = "robot-unknown"
    output_mode: str = "file"  # file | http | directory
    output_path: str = "fleet/outbound/robot_state.json"
    http_host: str = "127.0.0.1"
    http_port: int = 8090
    aggregator_enabled: bool = False
    peers_dir: str = "fleet/inbound"


class FleetSync:
    """
    Advisory-only fleet synchronization. No inbound commands accepted.
    Can emit local payloads and optionally aggregate peer payloads.
    """

    def __init__(self, db_path: Path, config_path: Path | None = None) -> None:
        self._db_path = db_path
        self._config_path = config_path or Path("fleet/fleet_sync/config.json")
        self._logger = logging.getLogger("open-robot-autonomy.fleet_sync")
        self._config = self._load_config()
        self._server: HTTPServer | None = None
        self._thread: Thread | None = None

    def start(self) -> None:
        if not self._config.enabled:
            self._logger.info("Fleet Sync disabled.")
            return
        if self._config.output_mode == "http":
            self._start_http_server()
        self._logger.info("Fleet Sync started.")

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        if not self._config.enabled:
            return {"generated_at": _utc_now(), "status": "disabled"}
        payload = self._build_payload()
        self._emit_payload(payload)
        if self._config.aggregator_enabled:
            agg = self._aggregate_peers()
            if agg:
                self._store_fleet_report(agg)
                return agg
        return {"generated_at": _utc_now(), "status": "emitted"}

    def _build_payload(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "robot_id": self._config.robot_id,
            "generated_at": _utc_now(),
            "health": self._latest_json("health_reports"),
            "governance": self._latest_row("governance_reports"),
            "ros_advisory": self._latest_json("ros_advisory_reports"),
            "release": self._latest_release(),
        }

    def _emit_payload(self, payload: Dict[str, Any]) -> None:
        if self._config.output_mode == "file":
            path = Path(self._config.output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
        elif self._config.output_mode == "directory":
            out_dir = Path(self._config.output_path)
            out_dir.mkdir(parents=True, exist_ok=True)
            file_path = out_dir / f"{self._config.robot_id}.json"
            file_path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
        elif self._config.output_mode == "http":
            # Served by local HTTP server; no action here.
            return

    def _start_http_server(self) -> None:
        payload_ref = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                payload = payload_ref._build_payload()
                body = json.dumps(payload, sort_keys=True).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:
                return

        self._server = HTTPServer((self._config.http_host, self._config.http_port), Handler)
        self._thread = Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def _aggregate_peers(self) -> Dict[str, Any] | None:
        peers_dir = Path(self._config.peers_dir)
        if not peers_dir.exists():
            return None
        payloads = []
        for path in sorted(peers_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if data.get("schema_version") != SCHEMA_VERSION:
                continue
            payloads.append(data)
        if not payloads:
            return None
        return _aggregate_payloads(payloads)

    def _store_fleet_report(self, report: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO fleet_reports (created_at, report_json)
                VALUES (?, ?)
                """,
                (_utc_now(), json.dumps(report, sort_keys=True)),
            )
            conn.commit()
        finally:
            conn.close()

    def _latest_json(self, table: str) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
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

    def _latest_row(self, table: str) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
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

    def _latest_release(self) -> Dict[str, Any]:
        if not self._db_path.exists():
            return {}
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT release_id, version, snapshot_id, enabled, activated_at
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
        }

    def _load_config(self) -> FleetSyncConfig:
        if not self._config_path.exists():
            return FleetSyncConfig()
        data = json.loads(self._config_path.read_text(encoding="utf-8"))
        return FleetSyncConfig(
            enabled=bool(data.get("enabled", False)),
            robot_id=str(data.get("robot_id", "robot-unknown")),
            output_mode=str(data.get("output_mode", "file")),
            output_path=str(data.get("output_path", "fleet/outbound/robot_state.json")),
            http_host=str(data.get("http_host", "127.0.0.1")),
            http_port=int(data.get("http_port", 8090)),
            aggregator_enabled=bool(data.get("aggregator_enabled", False)),
            peers_dir=str(data.get("peers_dir", "fleet/inbound")),
        )


def _aggregate_payloads(payloads: List[Dict[str, Any]]) -> Dict[str, Any]:
    peer_count = len(payloads)
    regression_flags = []
    stale = []
    for p in payloads:
        health = p.get("health", {})
        gov = p.get("governance", {})
        if not health:
            stale.append(p.get("robot_id"))
        if gov.get("fleet_position") == "outlier":
            regression_flags.append(p.get("robot_id"))
    return {
        "generated_at": _utc_now(),
        "peer_count": peer_count,
        "stale_robots": stale,
        "divergence_warnings": regression_flags,
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
