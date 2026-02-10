from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


@dataclass(frozen=True)
class SystemConfig:
    hardware_profile: Dict[str, Any]
    safety_limits: Dict[str, Any]


class Coordinator:
    """
    Aggregates AI module reports and provides a unified system state.
    No hardware, no ROS, no cloud logic.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._modules: Dict[str, Any] = {}
        self._config = SystemConfig(hardware_profile={}, safety_limits={})
        self._logger = logging.getLogger("open-robot-autonomy.coordinator")

    def start(self) -> None:
        self._load_config()
        self._logger.info("Coordinator initialized with %d modules.", len(self._modules))

    def register_module(self, name: str, module: Any) -> None:
        if name in self._modules:
            raise ValueError(f"Module '{name}' already registered.")
        self._modules[name] = module
        if hasattr(module, "start"):
            module.start()
        self._logger.info("Registered module: %s", name)

    def route_message(self, target: str, message: Dict[str, Any]) -> bool:
        module = self._modules.get(target)
        if module is None or not hasattr(module, "receive"):
            self._logger.warning("Cannot route message to '%s'.", target)
            return False
        module.receive(message)
        return True

    def aggregate_reports(self) -> Dict[str, Any]:
        reports: Dict[str, Any] = {}
        for name in sorted(self._modules.keys()):
            module = self._modules[name]
            if hasattr(module, "report"):
                reports[name] = module.report()
        return {
            "generated_at": self._utc_now(),
            "config": {
                "hardware_profile": self._config.hardware_profile,
                "safety_limits": self._config.safety_limits,
            },
            "reports": reports,
        }

    def dump_report(self) -> Dict[str, Any]:
        report = self.aggregate_reports()
        summary = self._format_summary(report)
        self._logger.info("Coordinator Report Summary:\n%s", summary)
        self._persist_report(summary, report)
        return report

    def _load_config(self) -> None:
        if not self._db_path.exists():
            self._logger.warning("Database not found at %s.", self._db_path)
            return
        conn = sqlite3.connect(self._db_path)
        try:
            self._config = SystemConfig(
                hardware_profile=self._load_latest_hardware_profile(conn),
                safety_limits=self._load_latest_safety_limits(conn),
            )
        finally:
            conn.close()

    def _load_latest_hardware_profile(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        row = conn.execute(
            """
            SELECT robot_type, motor_count, motor_type, motor_driver,
                   battery_voltage, battery_current, sensors_present,
                   emergency_stop_available, offline_capable, created_at
            FROM hardware_profile
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return {}
        return {
            "robot_type": row[0],
            "motor_count": row[1],
            "motor_type": row[2],
            "motor_driver": row[3],
            "battery_voltage": row[4],
            "battery_current": row[5],
            "sensors_present": row[6],
            "emergency_stop_available": bool(row[7]),
            "offline_capable": bool(row[8]),
            "created_at": row[9],
        }

    def _load_latest_safety_limits(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        row = conn.execute(
            """
            SELECT max_joint_velocity, max_joint_effort, max_temperature_c, max_voltage_v, created_at
            FROM safety_limits
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return {}
        return {
            "max_joint_velocity": row[0],
            "max_joint_effort": row[1],
            "max_temperature_c": row[2],
            "max_voltage_v": row[3],
            "created_at": row[4],
        }

    def _format_summary(self, report: Dict[str, Any]) -> str:
        lines = []
        lines.append(f"Generated: {report['generated_at']}")
        hardware = report["config"]["hardware_profile"]
        if hardware:
            lines.append("Hardware Profile:")
            lines.append(f"- Robot type: {hardware.get('robot_type')}")
            lines.append(f"- Motor count: {hardware.get('motor_count')}")
            lines.append(f"- Motor type: {hardware.get('motor_type')}")
            lines.append(f"- Motor driver: {hardware.get('motor_driver')}")
            lines.append(f"- Battery: {hardware.get('battery_voltage')} V / {hardware.get('battery_current')} A")
            lines.append(f"- Sensors: {hardware.get('sensors_present')}")
            lines.append(f"- Emergency stop: {hardware.get('emergency_stop_available')}")
            lines.append(f"- Offline capable: {hardware.get('offline_capable')}")
        else:
            lines.append("Hardware Profile: not configured")

        lines.append("Module Reports:")
        for name in sorted(report["reports"].keys()):
            module_report = report["reports"][name]
            keys = ", ".join(sorted(module_report.keys()))
            lines.append(f"- {name}: keys=[{keys}]")
        return "\n".join(lines)

    def _persist_report(self, summary: str, report: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            self._logger.warning("Database not found; coordinator report not persisted.")
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO coordinator_reports (summary, report_json, sync_status, synced_at, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    summary,
                    json.dumps(report, sort_keys=True),
                    "pending",
                    None,
                    self._utc_now(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")
