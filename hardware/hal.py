from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from system.board_profiler import BoardProfiler, BoardProfile
from ai.placement_engine import PlacementEngine, PlacementDecision
from ai.model_registry import ModelRegistry, ModelInfo
from hardware.sensor_registry import SensorRegistry


@dataclass(frozen=True)
class DashboardPlan:
    mode: str  # local | remote
    rationale: str


class HAL:
    """
    HAL++ unified interface. Advisory-only, no direct hardware access.
    """

    def __init__(self) -> None:
        self._board_profiler = BoardProfiler()
        self._sensor_registry = SensorRegistry()
        self._placement_engine = PlacementEngine()
        self._model_registry = ModelRegistry()

    def board_profile(self) -> BoardProfile:
        return self._board_profiler.detect()

    def wiring_plan(self, sensor_name: str) -> Dict[str, object]:
        profile = self.board_profile()
        return self._sensor_registry.wiring_plan(sensor_name, profile.board_name)

    def sensor_node_advice(self, sensor_name: str) -> Dict[str, object]:
        return self._sensor_registry.auto_ros2_node(sensor_name)

    def register_model(self, model: ModelInfo) -> None:
        self._model_registry.register(model)

    def select_model(self, task_domain: str) -> Optional[ModelInfo]:
        profile = self.board_profile()
        return self._model_registry.select_model(task_domain, profile.capabilities)

    def placement_advice(
        self, latency_ms: int, error_rate: float, power_budget_w: float
    ) -> PlacementDecision:
        profile = self.board_profile()
        return self._placement_engine.decide(profile.capabilities, latency_ms, error_rate, power_budget_w)

    def dashboard_plan(self) -> DashboardPlan:
        profile = self.board_profile()
        ram = float(profile.capabilities.get("ram_gb", 0))
        if profile.board_class == "EDGE" and ram < 4:
            return DashboardPlan(mode="remote", rationale="low_memory_edge_device")
        return DashboardPlan(mode="local", rationale="sufficient_resources")
