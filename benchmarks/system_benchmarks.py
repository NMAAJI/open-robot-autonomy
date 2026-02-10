from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

from ai.placement_engine import PlacementEngine
from hardware.hal import HAL
from hardware.sensor_registry import SensorRegistry
from system.board_profiler import BoardProfiler


@dataclass(frozen=True)
class BenchmarkResult:
    name: str
    duration_ms: float
    detail: Dict[str, Any]


class SystemBenchmarks:
    """
    Board-aware, advisory benchmarking suite.
    """

    def __init__(
        self,
        results_path: Path | None = None,
        summary_path: Path | None = None,
        iterations: int = 5,
    ) -> None:
        self._results_path = results_path or Path("benchmarks/benchmark_results.json")
        self._summary_path = summary_path or Path("benchmarks/benchmark_summary.md")
        self._iterations = max(1, int(iterations))

    def run(self) -> List[BenchmarkResult]:
        profiler = BoardProfiler()
        sensor_registry = SensorRegistry()
        placement_engine = PlacementEngine()
        hal = HAL()

        board_profile = profiler.detect()
        results = [
            self._time("boot_time", lambda: _boot_sequence(profiler, hal)),
            self._time(
                "sensor_auto_config",
                lambda: _sensor_auto_config(sensor_registry, board_profile.board_name),
            ),
            self._time(
                "ai_placement_switch",
                lambda: _placement_switch(placement_engine, board_profile.capabilities),
            ),
            self._time(
                "dashboard_offload_impact",
                lambda: _dashboard_offload_impact(hal),
            ),
        ]
        self._write_results(results, board_profile)
        self._write_summary(results, board_profile)
        return results

    def _time(self, name: str, fn) -> BenchmarkResult:
        durations = []
        detail = {}
        for _ in range(self._iterations):
            start = time.perf_counter()
            detail = fn()
            end = time.perf_counter()
            durations.append((end - start) * 1000.0)
        avg_ms = sum(durations) / len(durations)
        return BenchmarkResult(name=name, duration_ms=round(avg_ms, 3), detail=detail)

    def _write_results(self, results: List[BenchmarkResult], board_profile) -> None:
        payload = {
            "board_profile": {
                "board_class": board_profile.board_class,
                "board_name": board_profile.board_name,
                "capabilities": board_profile.capabilities,
            },
            "iterations": self._iterations,
            "results": [
                {"name": r.name, "duration_ms": r.duration_ms, "detail": r.detail} for r in results
            ],
        }
        self._results_path.parent.mkdir(parents=True, exist_ok=True)
        self._results_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def _write_summary(self, results: List[BenchmarkResult], board_profile) -> None:
        lines = [
            "# System Benchmark Summary",
            "",
            f"- Board: {board_profile.board_name}",
            f"- Class: {board_profile.board_class}",
            f"- Iterations: {self._iterations}",
            "",
            "| Benchmark | Avg Duration (ms) | Detail |",
            "| --- | --- | --- |",
        ]
        for r in results:
            lines.append(f"| {r.name} | {r.duration_ms:.3f} | {r.detail.get('note', '')} |")
        self._summary_path.parent.mkdir(parents=True, exist_ok=True)
        self._summary_path.write_text("\n".join(lines), encoding="utf-8")


def _boot_sequence(profiler: BoardProfiler, hal: HAL) -> Dict[str, Any]:
    profile = profiler.detect()
    dashboard_plan = hal.dashboard_plan()
    return {
        "note": "advisory_boot_sequence",
        "dashboard_mode": dashboard_plan.mode,
        "board_name": profile.board_name,
    }


def _sensor_auto_config(registry: SensorRegistry, board_name: str) -> Dict[str, Any]:
    sensors = ["imu", "lidar", "camera"]
    plans = [registry.wiring_plan(sensor, board_name) for sensor in sensors]
    return {"note": "auto_config_plan", "sensors": sensors, "status": plans[0].get("status")}


def _placement_switch(engine: PlacementEngine, capabilities: Dict[str, Any]) -> Dict[str, Any]:
    local = engine.decide(capabilities, latency_ms=40, error_rate=0.01, power_budget_w=5.0)
    remote = engine.decide(capabilities, latency_ms=200, error_rate=0.2, power_budget_w=2.0)
    return {"note": "placement_switch", "local_mode": local.mode, "remote_mode": remote.mode}


def _dashboard_offload_impact(hal: HAL) -> Dict[str, Any]:
    plan = hal.dashboard_plan()
    impact = "minimal" if plan.mode == "local" else "offloaded"
    return {"note": "dashboard_offload", "mode": plan.mode, "impact": impact}
