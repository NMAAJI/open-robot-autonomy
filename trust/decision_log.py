from __future__ import annotations

import json
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class DecisionEntry:
    decision_id: str
    timestamp: str
    component: str
    inputs: Dict[str, Any]
    rules: List[str]
    outputs: Dict[str, Any]
    notes: Optional[str] = None


class DecisionLogger:
    """
    Deterministic, human-readable advisory decision log.
    Zero side effects beyond local log emission.
    """

    def __init__(self, log_path: Path | None = None) -> None:
        self._log_path = log_path or Path("trust/decision_log.txt")

    def record(
        self,
        component: str,
        inputs: Dict[str, Any],
        rules: List[str],
        outputs: Dict[str, Any],
        timestamp: str | None = None,
        notes: str | None = None,
    ) -> DecisionEntry:
        ts = timestamp or _utc_now()
        payload = {
            "timestamp": ts,
            "component": component,
            "inputs": inputs,
            "rules": rules,
            "outputs": outputs,
            "notes": notes,
        }
        decision_id = _deterministic_id(payload)
        entry = DecisionEntry(
            decision_id=decision_id,
            timestamp=ts,
            component=component,
            inputs=inputs,
            rules=rules,
            outputs=outputs,
            notes=notes,
        )
        self._append_entry(entry)
        return entry

    def _append_entry(self, entry: DecisionEntry) -> None:
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            f"Decision {entry.decision_id}",
            f"Timestamp: {entry.timestamp}",
            f"Component: {entry.component}",
            "Inputs:",
            _pretty_json(entry.inputs),
            "Rules:",
            _pretty_json(entry.rules),
            "Outputs:",
            _pretty_json(entry.outputs),
        ]
        if entry.notes:
            lines.append(f"Notes: {entry.notes}")
        lines.append("-" * 48)
        with self._log_path.open("a", encoding="utf-8") as handle:
            handle.write("\n".join(lines))
            handle.write("\n")


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True)


def _deterministic_id(payload: Dict[str, Any]) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(blob).hexdigest()
    return digest[:12]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
