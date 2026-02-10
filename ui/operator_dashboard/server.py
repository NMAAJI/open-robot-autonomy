from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


@dataclass(frozen=True)
class DashboardConfig:
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 8095
    db_path: str = "database/local.db"
    control_plane_url: str = "http://127.0.0.1:8081"
    control_plane_token: str | None = None
    use_control_plane: bool = True


class OperatorDashboard:
    """
    Local-only, advisory dashboard server. Read-only by default.
    Acknowledgements are sent via the Control Plane API only.
    """

    def __init__(self, config_path: Path | None = None) -> None:
        self._config_path = config_path or Path("ui/operator_dashboard/config.json")
        self._config = self._load_config()
        self._logger = logging.getLogger("open-robot-autonomy.operator_dashboard")
        self._server: HTTPServer | None = None

    def start(self) -> None:
        if not self._config.enabled:
            self._logger.info("Operator Dashboard disabled.")
            return
        self._server = _build_server(self._config)
        self._logger.info(
            "Operator Dashboard running on http://%s:%d",
            self._config.host,
            self._config.port,
        )
        self._server.serve_forever()

    def _load_config(self) -> DashboardConfig:
        if not self._config_path.exists():
            return DashboardConfig()
        data = json.loads(self._config_path.read_text(encoding="utf-8"))
        return DashboardConfig(
            enabled=bool(data.get("enabled", False)),
            host=str(data.get("host", "127.0.0.1")),
            port=int(data.get("port", 8095)),
            db_path=str(data.get("db_path", "database/local.db")),
            control_plane_url=str(data.get("control_plane_url", "http://127.0.0.1:8081")),
            control_plane_token=str(data.get("control_plane_token"))
            if data.get("control_plane_token")
            else None,
            use_control_plane=bool(data.get("use_control_plane", True)),
        )


def _build_server(config: DashboardConfig) -> HTTPServer:
    static_root = Path("ui/operator_dashboard")
    db_path = Path(config.db_path)

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, content_type: str) -> None:
            if not path.exists():
                self.send_response(404)
                self.end_headers()
                return
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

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
            path = self.path.split("?")[0]
            if path == "/":
                return self._send_file(static_root / "index.html", "text/html; charset=utf-8")
            if path == "/app.js":
                return self._send_file(static_root / "app.js", "application/javascript; charset=utf-8")
            if path == "/styles.css":
                return self._send_file(static_root / "styles.css", "text/css; charset=utf-8")
            if path == "/api/overview":
                return self._send_json(_overview(config, db_path))
            if path == "/api/robot":
                return self._send_json(_robot_view(config, db_path))
            if path == "/api/fleet":
                return self._send_json(_fleet_view(config, db_path))
            if path == "/api/governance":
                return self._send_json(_governance_view(config, db_path))
            if path == "/api/documentation":
                return self._send_json(_documentation_view(config, db_path))
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            path = self.path.split("?")[0]
            if path != "/api/acknowledge":
                self.send_response(404)
                self.end_headers()
                return
            payload = self._read_body_json()
            action_type = str(payload.get("action_type", "")).strip()
            note = payload.get("note")
            if not action_type:
                return self._send_json({"error": "action_type_required"}, status=400)
            ok = _post_acknowledgement(config, action_type, note)
            if not ok:
                return self._send_json({"error": "control_plane_unavailable"}, status=503)
            return self._send_json({"acknowledged": True})

        def log_message(self, format: str, *args: Any) -> None:
            return

    return HTTPServer((config.host, config.port), Handler)


def _overview(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    intro = _get_introspection(config, db_path)
    release = _get_release(config, db_path)
    health = _get_health(config, db_path)
    advisory = {
        "policy_suggestions": _count_rows(db_path, "policy_suggestions"),
        "navigation_advisories": _count_rows(db_path, "navigation_advisories"),
        "regression_reports": _count_rows(db_path, "regression_reports"),
    }
    return {
        "system_overview": intro.get("modules", []),
        "release": release,
        "health": health,
        "advisory_summary": advisory,
        "labels": ["Advisory", "No Autonomy"],
    }


def _robot_view(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    ros = _latest_json(db_path, "ros_advisory_reports")
    return {
        "ros_advisory": ros,
        "power_health": ros.get("power_health") if ros else None,
        "localization_confidence": ros.get("localization_confidence") if ros else None,
        "navigation_stability": ros.get("navigation_stability") if ros else None,
        "recent_warnings": _latest_policy_warnings(db_path),
    }


def _fleet_view(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    fleet = _latest_json(db_path, "fleet_reports")
    return {
        "fleet_health": fleet,
        "divergence": fleet.get("divergence_warnings") if fleet else [],
        "stale_robots": fleet.get("stale_robots") if fleet else [],
    }


def _governance_view(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    gov = _latest_governance(db_path)
    acknowledgements = _latest_acknowledgements(db_path, limit=10)
    release_history = _latest_release_history(db_path, limit=5)
    return {
        "governance": gov,
        "acknowledgements": acknowledgements,
        "release_history": release_history,
    }


def _documentation_view(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    return _latest_json(db_path, "documentation_reports")


def _post_acknowledgement(config: DashboardConfig, action_type: str, note: Optional[str]) -> bool:
    if not config.use_control_plane:
        return False
    url = f"{config.control_plane_url}/acknowledge"
    body = json.dumps({"action_type": action_type, "note": note}).encode("utf-8")
    try:
        req = Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        if config.control_plane_token:
            req.add_header("Authorization", f"Bearer {config.control_plane_token}")
        with urlopen(req, timeout=2.0) as resp:
            return resp.status == 200
    except (URLError, HTTPError):
        return False


def _get_health(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    return _latest_json(db_path, "health_reports") if not config.use_control_plane else _cp_get(
        config, "/health"
    ) or _latest_json(db_path, "health_reports")


def _get_introspection(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    return _latest_json(db_path, "introspection_reports") if not config.use_control_plane else _cp_get(
        config, "/introspection"
    ) or _latest_json(db_path, "introspection_reports")


def _get_release(config: DashboardConfig, db_path: Path) -> Dict[str, Any]:
    return _latest_release(db_path) if not config.use_control_plane else _cp_get(
        config, "/release"
    ) or _latest_release(db_path)


def _cp_get(config: DashboardConfig, path: str) -> Dict[str, Any]:
    try:
        req = Request(f"{config.control_plane_url}{path}", method="GET")
        if config.control_plane_token:
            req.add_header("Authorization", f"Bearer {config.control_plane_token}")
        with urlopen(req, timeout=2.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (URLError, HTTPError, json.JSONDecodeError):
        return {}


def _latest_policy_warnings(db_path: Path) -> List[str]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT policy_name, description
            FROM policy_suggestions
            ORDER BY id DESC
            LIMIT 5
            """
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    return [f"{r[0]}: {r[1]}" for r in rows]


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


def _latest_governance(db_path: Path) -> Dict[str, Any]:
    if not db_path.exists():
        return {}
    conn = sqlite3.connect(db_path)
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


def _latest_acknowledgements(db_path: Path, limit: int) -> List[Dict[str, Any]]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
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


def _latest_release(db_path: Path) -> Dict[str, Any]:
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


def _latest_release_history(db_path: Path, limit: int) -> List[Dict[str, Any]]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT release_id, version, snapshot_id, enabled, activated_at
            FROM release_status
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    return [
        {
            "release_id": r[0],
            "version": r[1],
            "snapshot_id": r[2],
            "enabled": bool(r[3]),
            "activated_at": r[4],
        }
        for r in rows
    ]


def _count_rows(db_path: Path, table: str) -> int:
    if not db_path.exists():
        return 0
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(f"SELECT COUNT(1) FROM {table}").fetchone()
    except sqlite3.Error:
        return 0
    finally:
        conn.close()
    return int(row[0]) if row else 0


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
