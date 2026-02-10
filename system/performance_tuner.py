from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from ai.placement_engine import PlacementDecision, PlacementEngine
from system.board_profiler import BoardProfiler


@dataclass(frozen=True)
class PerformancePlan:
    cpu_governor: str
    ai_placement: PlacementDecision
    model_size: str
    gui_mode: str
    rationale: Dict[str, Any]


class PerformanceTuner:
    """
    Deterministic, advisory performance tuning. No hardware writes.
    """

    def __init__(self, plan_path: Path | None = None, board_profiler: BoardProfiler | None = None) -> None:
        self._plan_path = plan_path or Path("system/performance_plan.json")
        self._board_profiler = board_profiler or BoardProfiler()
        self._placement_engine = PlacementEngine()

    def recommend(self) -> PerformancePlan:
        profile = self._board_profiler.detect()
        cpu = str(profile.capabilities.get("cpu", "unknown"))
        ram_gb = float(profile.capabilities.get("ram_gb", 0))
        power_profile = str(profile.capabilities.get("power_profile", "unknown"))

        cpu_governor = _cpu_governor(profile.board_name, profile.board_class)
        model_size = _model_size(ram_gb)
        gui_mode = _gui_mode(profile.board_class, ram_gb)

        power_budget = {"low": 5.0, "medium": 10.0, "high": 25.0}.get(power_profile, 10.0)
        placement = self._placement_engine.decide(
            profile.capabilities,
            latency_ms=75,
            error_rate=0.02,
            power_budget_w=power_budget,
        )

        return PerformancePlan(
            cpu_governor=cpu_governor,
            ai_placement=placement,
            model_size=model_size,
            gui_mode=gui_mode,
            rationale={
                "board_class": profile.board_class,
                "board_name": profile.board_name,
                "cpu": cpu,
                "ram_gb": ram_gb,
                "power_profile": power_profile,
            },
        )

    def persist(self, plan: PerformancePlan) -> None:
        payload = {
            "generated_at": _utc_now(),
            "cpu_governor": plan.cpu_governor,
            "ai_placement": {
                "mode": plan.ai_placement.mode,
                "rationale": plan.ai_placement.rationale,
                "constraints": plan.ai_placement.constraints,
            },
            "model_size": plan.model_size,
            "gui_mode": plan.gui_mode,
            "rationale": plan.rationale,
            "managed_by": "performance_tuner",
        }
        self._plan_path.parent.mkdir(parents=True, exist_ok=True)
        self._plan_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def load(self) -> Dict[str, Any] | None:
        if not self._plan_path.exists():
            return None
        try:
            return json.loads(self._plan_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None


def _cpu_governor(board_name: str, board_class: str) -> str:
    if board_name == "Raspberry Pi":
        return "powersave"
    if board_name == "NVIDIA Jetson":
        return "ondemand"
    if board_class == "SERVER":
        return "performance"
    return "ondemand"


def _model_size(ram_gb: float) -> str:
    if ram_gb < 4:
        return "small"
    if ram_gb < 8:
        return "medium"
    return "large"


def _gui_mode(board_class: str, ram_gb: float) -> str:
    if board_class == "EDGE" and ram_gb < 4:
        return "offload"
    return "local"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
