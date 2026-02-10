from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


@dataclass(frozen=True)
class ServiceCheck:
    name: str
    config_path: Path
    enabled_field: str
    critical: bool


@dataclass(frozen=True)
class ComponentIssue:
    component: str
    severity: str
    detail: str
    detected_at: str
    restart_attempted: bool
    restart_result: Optional[str]


@dataclass(frozen=True)
class SupervisorReport:
    generated_at: str
    services: List[Dict[str, Any]]
    sensors: List[Dict[str, Any]]
    ai_inference: Dict[str, Any]
    issues: List[ComponentIssue]
    advisory_actions: List[Dict[str, Any]]


class SelfHealingSupervisor:
    """
    Advisory supervisor. Produces restart plans and escalation signals without
    autonomous control or hardware writes.
    """

    def __init__(
        self,
        health_dir: Path | None = None,
        report_path: Path | None = None,
        restart_handlers: Dict[str, Callable[[], bool]] | None = None,
    ) -> None:
        self._health_dir = health_dir or Path("system/health")
        self._report_path = report_path or Path("system/supervisor_report.json")
        self._restart_handlers = restart_handlers or {}
        self._service_checks = [
            ServiceCheck(
                name="control_plane",
                config_path=Path("control_plane/config.json"),
                enabled_field="enabled",
                critical=True,
            ),
            ServiceCheck(
                name="ros2_bridge",
                config_path=Path("robotics/ros2_bridge/config.json"),
                enabled_field="enabled",
                critical=True,
            ),
            ServiceCheck(
                name="fleet_sync",
                config_path=Path("fleet/fleet_sync/config.json"),
                enabled_field="enabled",
                critical=False,
            ),
            ServiceCheck(
                name="operator_dashboard",
                config_path=Path("ui/operator_dashboard/config.json"),
                enabled_field="enabled",
                critical=False,
            ),
        ]

    def run_once(self) -> SupervisorReport:
        services, issues, actions = self._check_services()
        sensors, sensor_issues = self._check_sensors()
        issues.extend(sensor_issues)
        ai_status, ai_issues = self._check_ai_inference()
        issues.extend(ai_issues)

        report = SupervisorReport(
            generated_at=_utc_now(),
            services=services,
            sensors=sensors,
            ai_inference=ai_status,
            issues=issues,
            advisory_actions=actions,
        )
        self._persist_report(report)
        return report

    def _check_services(self) -> tuple[List[Dict[str, Any]], List[ComponentIssue], List[Dict[str, Any]]]:
        statuses: List[Dict[str, Any]] = []
        issues: List[ComponentIssue] = []
        actions: List[Dict[str, Any]] = []

        for check in self._service_checks:
            enabled = _load_enabled(check.config_path, check.enabled_field)
            health = _load_health_signal(self._health_dir / f"{check.name}.json")
            status = {
                "name": check.name,
                "enabled": enabled,
                "critical": check.critical,
                "health": health or {"status": "unknown", "detail": "no_health_signal"},
            }
            statuses.append(status)

            if not enabled:
                continue
            if health is None:
                issues.append(
                    ComponentIssue(
                        component=check.name,
                        severity="warning",
                        detail="missing_health_signal",
                        detected_at=_utc_now(),
                        restart_attempted=False,
                        restart_result=None,
                    )
                )
                continue
            if health.get("status") != "ok":
                restart_attempted = False
                restart_result = None
                if not check.critical and check.name in self._restart_handlers:
                    restart_attempted = True
                    ok = self._restart_handlers[check.name]()
                    restart_result = "success" if ok else "failed"
                    actions.append(
                        {
                            "action": "restart",
                            "component": check.name,
                            "result": restart_result,
                            "requested_at": _utc_now(),
                        }
                    )
                issues.append(
                    ComponentIssue(
                        component=check.name,
                        severity="critical" if check.critical else "warning",
                        detail=str(health.get("detail", "unhealthy")),
                        detected_at=_utc_now(),
                        restart_attempted=restart_attempted,
                        restart_result=restart_result,
                    )
                )
        return statuses, issues, actions

    def _check_sensors(self) -> tuple[List[Dict[str, Any]], List[ComponentIssue]]:
        sensors_dir = Path("system/sensors")
        sensors: List[Dict[str, Any]] = []
        issues: List[ComponentIssue] = []
        if not sensors_dir.exists():
            return sensors, issues
        for path in sorted(sensors_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
            status = {
                "name": data.get("name", path.stem),
                "configured": bool(data),
                "health": data.get("health", "unknown"),
            }
            sensors.append(status)
            if status["health"] not in {"ok", "unknown"}:
                issues.append(
                    ComponentIssue(
                        component=f"sensor:{status['name']}",
                        severity="warning",
                        detail=str(status["health"]),
                        detected_at=_utc_now(),
                        restart_attempted=False,
                        restart_result=None,
                    )
                )
        return sensors, issues

    def _check_ai_inference(self) -> tuple[Dict[str, Any], List[ComponentIssue]]:
        status_path = self._health_dir / "ai_inference.json"
        health = _load_health_signal(status_path) or {"status": "unknown", "detail": "no_health_signal"}
        issues: List[ComponentIssue] = []
        if health.get("status") not in {"ok", "unknown"}:
            issues.append(
                ComponentIssue(
                    component="ai_inference",
                    severity="warning",
                    detail=str(health.get("detail", "unhealthy")),
                    detected_at=_utc_now(),
                    restart_attempted=False,
                    restart_result=None,
                )
            )
        return health, issues

    def _persist_report(self, report: SupervisorReport) -> None:
        payload = {
            "generated_at": report.generated_at,
            "services": report.services,
            "sensors": report.sensors,
            "ai_inference": report.ai_inference,
            "issues": [issue.__dict__ for issue in report.issues],
            "advisory_actions": report.advisory_actions,
        }
        self._report_path.parent.mkdir(parents=True, exist_ok=True)
        self._report_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _load_enabled(config_path: Path, enabled_field: str) -> bool:
    if not config_path.exists():
        return False
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return bool(data.get(enabled_field, False))


def _load_health_signal(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return {
        "status": data.get("status", "unknown"),
        "detail": data.get("detail", ""),
        "last_seen": data.get("last_seen"),
    }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
