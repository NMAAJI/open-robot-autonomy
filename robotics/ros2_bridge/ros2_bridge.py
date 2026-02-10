from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


@dataclass(frozen=True)
class Ros2BridgeConfig:
    enabled: bool = False
    window_seconds: int = 30
    config_path: Path | None = None


class Ros2Bridge:
    """
    ROS 2 observation-only bridge for advisory insights.
    Never publishes, never calls services, never modifies QoS.
    """

    def __init__(self, db_path: Path, config_path: Path | None = None) -> None:
        self._db_path = db_path
        self._config_path = config_path or Path("robotics/ros2_bridge/config.json")
        self._logger = logging.getLogger("open-robot-autonomy.ros2_bridge")
        self._config = self._load_config()
        self._ros = None
        self._node = None
        self._last_seen: Dict[str, float] = {}
        self._counts: Dict[str, int] = {}

    def start(self) -> None:
        if not self._config.enabled:
            self._logger.info("ROS 2 bridge disabled.")
            return
        try:
            import rclpy  # type: ignore
        except ImportError:
            self._logger.info("ROS 2 not available; bridge disabled.")
            return
        self._ros = rclpy
        rclpy.init(args=None)
        self._node = rclpy.create_node("open_robot_autonomy_ros2_bridge")
        self._subscribe("/diagnostics")
        self._subscribe("/tf")
        self._subscribe("/odom")
        self._subscribe("/battery_state")
        self._subscribe("/cmd_vel")
        self._logger.info("ROS 2 bridge started (observation only).")

    def stop(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._node.destroy_node()
        self._ros.shutdown()

    def spin_once(self) -> None:
        if self._ros is None or self._node is None:
            return
        self._ros.spin_once(self._node, timeout_sec=0.1)

    def receive(self, _message: Dict) -> None:
        return None

    def report(self) -> Dict[str, Any]:
        if not self._config.enabled or self._node is None:
            return {
                "generated_at": _utc_now(),
                "status": "disabled",
                "advisory_only": True,
            }

        report = self._build_report()
        self._store_report(report)
        return report

    def _subscribe(self, topic: str) -> None:
        if self._node is None:
            return
        try:
            self._node.create_subscription(
                Any, topic, lambda msg, t=topic: self._on_message(t, msg), 10
            )
        except Exception:
            return

    def _on_message(self, topic: str, _msg: Any) -> None:
        now = _utc_now_epoch()
        self._last_seen[topic] = now
        self._counts[topic] = self._counts.get(topic, 0) + 1

    def _build_report(self) -> Dict[str, Any]:
        now = _utc_now_epoch()
        window = float(self._config.window_seconds)
        freshness = {}
        for topic in sorted(self._last_seen.keys()):
            age = now - self._last_seen[topic]
            freshness[topic] = {
                "age_seconds": round(age, 3),
                "fresh": age <= window,
            }

        nav_stability = "unknown"
        if "/cmd_vel" in freshness:
            nav_stability = "active" if freshness["/cmd_vel"]["fresh"] else "idle"

        localization_conf = "unknown"
        if "/odom" in freshness:
            localization_conf = "fresh" if freshness["/odom"]["fresh"] else "stale"

        power_health = "unknown"
        if "/battery_state" in freshness:
            power_health = "fresh" if freshness["/battery_state"]["fresh"] else "stale"

        sensor_freshness = "partial"
        if freshness:
            sensor_freshness = "fresh" if all(v["fresh"] for v in freshness.values()) else "stale"

        return {
            "generated_at": _utc_now(),
            "advisory_only": True,
            "window_seconds": self._config.window_seconds,
            "navigation_stability": nav_stability,
            "localization_confidence": localization_conf,
            "sensor_freshness": sensor_freshness,
            "power_health": power_health,
            "topics": freshness,
        }

    def _store_report(self, report: Dict[str, Any]) -> None:
        if not self._db_path.exists():
            return
        conn = sqlite3.connect(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO ros_advisory_reports (created_at, report_json)
                VALUES (?, ?)
                """,
                (_utc_now(), json.dumps(report, sort_keys=True)),
            )
            conn.commit()
        finally:
            conn.close()

    def _load_config(self) -> Ros2BridgeConfig:
        if not self._config_path.exists():
            return Ros2BridgeConfig()
        data = json.loads(self._config_path.read_text(encoding="utf-8"))
        return Ros2BridgeConfig(
            enabled=bool(data.get("enabled", False)),
            window_seconds=int(data.get("window_seconds", 30)),
            config_path=self._config_path,
        )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _utc_now_epoch() -> float:
    return datetime.now(timezone.utc).timestamp()
