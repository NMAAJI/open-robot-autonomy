from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class PlacementDecision:
    mode: str  # local | remote | hybrid
    rationale: str
    constraints: Dict[str, object]


class PlacementEngine:
    """
    Deterministic advisory placement engine.
    """

    def decide(
        self,
        board_profile: Dict[str, object],
        latency_ms: int,
        error_rate: float,
        power_budget_w: float,
    ) -> PlacementDecision:
        cpu = str(board_profile.get("cpu", "unknown"))
        ram_gb = float(board_profile.get("ram_gb", 0))
        power = str(board_profile.get("power_profile", "unknown"))

        if latency_ms <= 50 and power_budget_w <= 5.0:
            return PlacementDecision(
                mode="local",
                rationale="low_latency_low_power",
                constraints={"latency_ms": latency_ms, "power_budget_w": power_budget_w},
            )

        if error_rate > 0.1 or ram_gb < 4:
            return PlacementDecision(
                mode="remote",
                rationale="resource_or_error_constraints",
                constraints={"error_rate": error_rate, "ram_gb": ram_gb},
            )

        if power in {"low", "unknown"} and cpu in {"arm", "unknown"}:
            return PlacementDecision(
                mode="hybrid",
                rationale="conserve_power_fallback_remote",
                constraints={"power_profile": power, "cpu": cpu},
            )

        return PlacementDecision(
            mode="local",
            rationale="sufficient_resources",
            constraints={"ram_gb": ram_gb, "cpu": cpu},
        )
