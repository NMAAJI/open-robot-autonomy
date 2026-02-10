from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ModelInfo:
    name: str
    size_mb: int
    compute_cost: int
    task_domain: str
    supports_local: bool
    supports_remote: bool


class ModelRegistry:
    """
    Deterministic model registry with basic auto-selection.
    """

    def __init__(self) -> None:
        self._models: List[ModelInfo] = []

    def register(self, model: ModelInfo) -> None:
        self._models.append(model)

    def select_model(self, task_domain: str, board_profile: Dict[str, object]) -> Optional[ModelInfo]:
        ram_gb = float(board_profile.get("ram_gb", 0))
        supports_local = ram_gb >= 4
        candidates = [m for m in self._models if m.task_domain == task_domain]
        if not candidates:
            return None
        if supports_local:
            local = [m for m in candidates if m.supports_local]
            if local:
                return sorted(local, key=lambda m: (m.compute_cost, m.size_mb, m.name))[0]
        remote = [m for m in candidates if m.supports_remote]
        if remote:
            return sorted(remote, key=lambda m: (m.compute_cost, m.size_mb, m.name))[0]
        return sorted(candidates, key=lambda m: (m.compute_cost, m.size_mb, m.name))[0]
