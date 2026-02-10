from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    rationale: str
    policy_version: str


@dataclass(frozen=True)
class PolicyConfig:
    version: str
    updated_at: str
    allowed_ai_placement: List[str]
    allowed_sensors: List[str]
    allowed_server_usage: List[str]


class PolicyEngine:
    """
    Local, versioned, human-editable advisory policy engine.
    """

    def __init__(self, policy_path: Path | None = None) -> None:
        self._policy_path = policy_path or Path("governance/policy.json")
        self._policy = self._load_or_init()

    def refresh(self) -> None:
        self._policy = self._load_or_init()

    def policy(self) -> PolicyConfig:
        return self._policy

    def evaluate_ai_placement(self, placement_mode: str) -> PolicyDecision:
        allowed = _allowed(placement_mode, self._policy.allowed_ai_placement)
        return PolicyDecision(
            allowed=allowed,
            rationale="placement_allowed" if allowed else "placement_disallowed_by_policy",
            policy_version=self._policy.version,
        )

    def evaluate_sensor(self, sensor_name: str) -> PolicyDecision:
        allowed = _allowed(sensor_name, self._policy.allowed_sensors)
        return PolicyDecision(
            allowed=allowed,
            rationale="sensor_allowed" if allowed else "sensor_disallowed_by_policy",
            policy_version=self._policy.version,
        )

    def evaluate_server_usage(self, usage: str) -> PolicyDecision:
        allowed = _allowed(usage, self._policy.allowed_server_usage)
        return PolicyDecision(
            allowed=allowed,
            rationale="server_usage_allowed" if allowed else "server_usage_disallowed_by_policy",
            policy_version=self._policy.version,
        )

    def _load_or_init(self) -> PolicyConfig:
        if not self._policy_path.exists():
            config = _default_policy()
            self._write_policy(config)
            return config
        try:
            data = json.loads(self._policy_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            config = _default_policy()
            self._write_policy(config)
            return config
        return PolicyConfig(
            version=str(data.get("version", "1.0")),
            updated_at=str(data.get("updated_at", _utc_now())),
            allowed_ai_placement=list(data.get("allowed_ai_placement", ["local", "hybrid", "remote"])),
            allowed_sensors=list(data.get("allowed_sensors", ["imu", "lidar", "camera"])),
            allowed_server_usage=list(data.get("allowed_server_usage", ["local-only"])),
        )

    def _write_policy(self, config: PolicyConfig) -> None:
        payload = {
            "version": config.version,
            "updated_at": config.updated_at,
            "allowed_ai_placement": config.allowed_ai_placement,
            "allowed_sensors": config.allowed_sensors,
            "allowed_server_usage": config.allowed_server_usage,
        }
        self._policy_path.parent.mkdir(parents=True, exist_ok=True)
        self._policy_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _allowed(value: str, allowed_list: List[str]) -> bool:
    if "*" in allowed_list:
        return True
    return value in allowed_list


def _default_policy() -> PolicyConfig:
    return PolicyConfig(
        version="1.0",
        updated_at=_utc_now(),
        allowed_ai_placement=["local", "hybrid", "remote"],
        allowed_sensors=["imu", "lidar", "camera"],
        allowed_server_usage=["local-only"],
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
