from __future__ import annotations

import json
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class DecisionRationale:
    decision_id: str
    decision_type: str
    component: str
    reasoning: str
    rules_applied: List[str]
    alternatives_rejected: List[str]
    outputs: Dict[str, Any]


class RationaleEngine:
    """
    Human-readable, deterministic rationale recording.
    """

    def __init__(self, log_path: Path | None = None) -> None:
        self._log_path = log_path or Path("decision/rationale_log.jsonl")

    def record(
        self,
        decision_type: str,
        component: str,
        reasoning: str,
        rules_applied: List[str],
        alternatives_rejected: List[str],
        outputs: Dict[str, Any],
    ) -> DecisionRationale:
        payload = {
            "decision_type": decision_type,
            "component": component,
            "reasoning": reasoning,
            "rules_applied": rules_applied,
            "alternatives_rejected": alternatives_rejected,
            "outputs": outputs,
        }
        decision_id = _deterministic_id(payload)
        rationale = DecisionRationale(
            decision_id=decision_id,
            decision_type=decision_type,
            component=component,
            reasoning=reasoning,
            rules_applied=rules_applied,
            alternatives_rejected=alternatives_rejected,
            outputs=outputs,
        )
        self._append(rationale)
        return rationale

    def get(self, decision_id: str) -> Optional[DecisionRationale]:
        if not self._log_path.exists():
            return None
        for line in self._log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if data.get("decision_id") == decision_id:
                return DecisionRationale(
                    decision_id=data.get("decision_id", ""),
                    decision_type=data.get("decision_type", ""),
                    component=data.get("component", ""),
                    reasoning=data.get("reasoning", ""),
                    rules_applied=list(data.get("rules_applied", [])),
                    alternatives_rejected=list(data.get("alternatives_rejected", [])),
                    outputs=dict(data.get("outputs", {})),
                )
        return None

    def _append(self, rationale: DecisionRationale) -> None:
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "decision_id": rationale.decision_id,
            "decision_type": rationale.decision_type,
            "component": rationale.component,
            "reasoning": rationale.reasoning,
            "rules_applied": rationale.rules_applied,
            "alternatives_rejected": rationale.alternatives_rejected,
            "outputs": rationale.outputs,
        }
        with self._log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True))
            handle.write("\n")


def _deterministic_id(payload: Dict[str, Any]) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:12]
